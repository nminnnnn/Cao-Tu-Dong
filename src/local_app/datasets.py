"""Normalize a single uploaded scene and match its scans to a CVAT job."""
from __future__ import annotations

import csv
from collections import defaultdict
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from typing import BinaryIO
from zipfile import BadZipFile, ZipFile, ZIP_STORED, ZIP_DEFLATED

import numpy as np

from propagation.geometry import Pose, lidar_to_global
from .scene import read_points

UPLOAD_LIMIT = 512 * 1024**2
EXPANDED_LIMIT = 1024**3
OWNER_LIMIT = 4 * 1024**3
IMPORT_SLOT = BoundedSemaphore(1)
COLUMNS = "frame_id pointcloud_path timestamp_us tx_m ty_m tz_m qw qx qy qz".split()
MODES = {"csv", "openscene", "nuscenes", "samples"}


def relative_name(value: str) -> str:
    if not isinstance(value, str) or "\\" in value or len(value) > 512:
        raise ValueError(f"Đường dẫn ZIP không hợp lệ: {value!r}")
    for part in value.split("/"):
        if (not part or part in {".", ".."} or part.endswith((".", " "))
                or re.search(r'[<>:"|?*\x00-\x1f]', part) or PureWindowsPath(part).is_reserved()):
            raise ValueError(f"Đường dẫn ZIP không hợp lệ: {value!r}")
    return value


def unpack(archive: Path, target: Path, samples: bool = False) -> None:
    with ZipFile(archive) as z:
        entries = z.infolist()
        expanded = sum(item.file_size for item in entries)
        if expanded > shutil.disk_usage(target).free:
            raise ValueError("Máy chủ thiếu dung lượng trống để giải nén dataset")
        if len(entries) > 12000 or expanded > EXPANDED_LIMIT:
            raise ValueError("ZIP vượt giới hạn 12.000 mục hoặc 1 GiB sau giải nén")
        seen = set()
        for item in entries:
            name = relative_name(item.filename.removesuffix("/"))
            kind = stat.S_IFMT(item.external_attr >> 16)
            if name.casefold() in seen or kind not in {0, stat.S_IFREG, stat.S_IFDIR}:
                raise ValueError(f"Mục ZIP trùng hoặc không phải tệp thông thường: {name}")
            seen.add(name.casefold())
            if item.is_dir():
                continue
            dest = target / name
            suffix = dest.suffix.lower()
            allowed = {".pcd", ".bin", ".json", ".csv"}
            if samples:
                if dest.name not in {"samples.jsonl", "calibration.json"} and not (
                        suffix == ".pcd" and "/lidar/motion_compensated/" in "/" + name):
                    continue
                allowed = {".jsonl", ".json", ".pcd"}
            limit = 64 * 1024**2 if suffix in {".pcd", ".bin"} else 32 * 1024**2
            if (item.flag_bits & 1 or item.compress_type not in {ZIP_STORED, ZIP_DEFLATED}
                    or suffix not in allowed or item.file_size > limit):
                raise ValueError(f"Loại, kích thước hoặc phương thức nén không hỗ trợ: {name}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out, 1024**2)


def pose(translation: list, rotation: list) -> Pose:
    t, q = np.asarray(translation, dtype=float), np.asarray(rotation, dtype=float)
    if (t.shape != (3,) or q.shape != (4,) or not np.isfinite(t).all()
            or not np.isfinite(q).all() or abs(np.linalg.norm(q) - 1) > 1e-4):
        raise ValueError("Cần vị trí hữu hạn và quaternion w,x,y,z có norm cách 1 tối đa 0,0001")
    return Pose(tuple(t), tuple(q))


def csv_frames(folder: Path):
    with (folder / "poses.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        if sorted(rows.fieldnames or []) != sorted(COLUMNS):
            raise ValueError("poses.csv: kiểm tra tên cột theo tệp mẫu")
        for row in rows:
            try:
                if None in row or any(row[k] is None for k in COLUMNS):
                    raise ValueError("Sai số cột")
                transform = pose([row[k] for k in COLUMNS[3:6]], [row[k] for k in COLUMNS[6:]])
                yield row["frame_id"], row["timestamp_us"], row["pointcloud_path"], transform.matrix()
            except (ValueError, TypeError) as exc:
                raise ValueError(f"poses.csv dòng {rows.line_num}: {exc}") from exc


def json_table(path: Path) -> list:
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"{path.name}: cần danh sách bản ghi")
    return rows


def nuscenes_frames(folder: Path):
    def table(name):
        paths = list(folder.glob(f"v1.0-mini/{name}.json"))
        if len(paths) != 1:
            raise ValueError(f"Cần đúng một v1.0-mini/{name}.json")
        return json_table(paths[0])

    def index(name):
        rows = table(name)
        values = {r["token"]: r for r in rows}
        if len(values) != len(rows):
            raise ValueError(f"{name}.json: trùng token")
        return values

    samples, egos = index("sample"), index("ego_pose")
    calibrations, sensors = index("calibrated_sensor"), index("sensor")
    scenes = set()
    frames = []
    for row in table("sample_data"):
        name = relative_name(row["filename"])
        if not row["is_key_frame"] or not (folder / name).is_file():
            continue
        calibration = calibrations[row["calibrated_sensor_token"]]
        if sensors[calibration["sensor_token"]]["channel"] != "LIDAR_TOP":
            continue
        ego = egos[row["ego_pose_token"]]
        sample = row["sample_token"]
        scenes.add(samples[sample]["scene_token"])
        transform = lidar_to_global(pose(ego["translation"], ego["rotation"]),
                                    pose(calibration["translation"], calibration["rotation"]))
        frames.append((sample, row["timestamp"], name, transform))
    if len(scenes) != 1:
        raise ValueError("Chọn scan LIDAR_TOP keyframe của đúng một scene nuScenes")
    return sorted(frames, key=lambda row: row[1])


def openscene_frames(folder: Path):
    for row in json_table(folder / "openscene.json"):
        coordinate = row["points_frame"]
        if coordinate not in {"ego", "lidar"}:
            raise ValueError("openscene.json: points_frame cần là ego hoặc lidar")
        yield row["token"], row["timestamp"], row["lidar_path"], row[coordinate + "2global"]


def manifest(folder: Path, mode: str) -> list:
    readers = {"csv": csv_frames, "openscene": openscene_frames, "nuscenes": nuscenes_frames}
    frames, ids, paths = [], set(), set()
    for i, (fid, timestamp, filename, matrix) in enumerate(readers[mode](folder), 1):
        try:
            filename = relative_name(filename)
            if not isinstance(fid, str) or not fid.strip() or fid in ids or filename.casefold() in paths:
                raise ValueError("ID scan hoặc đường dẫn trùng/rỗng")
            if not re.fullmatch(r"[0-9]{1,18}", str(timestamp)):
                raise ValueError("timestamp_us cần là số nguyên microgiây")
            stamp = int(timestamp)
            if frames and stamp <= frames[-1]["timestamp_us"]:
                raise ValueError("timestamp_us phải tăng dần")
            matrix = np.asarray(matrix, dtype=float)
            if (matrix.shape != (4, 4) or not np.isfinite(matrix).all()
                    or not np.allclose(matrix[3], [0, 0, 0, 1], rtol=0, atol=1e-6)
                    or not np.allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3), atol=1e-5)
                    or abs(np.linalg.det(matrix[:3, :3]) - 1) > 1e-5):
                raise ValueError("Pose cần là phép biến đổi cứng 4×4")
            suffix = ".bin" if mode == "nuscenes" else ".pcd"
            if not filename.lower().endswith(suffix):
                raise ValueError(f"Cần scan {suffix}")
            if not (folder / filename).is_file():
                raise ValueError("Không thấy scan trong ZIP")
            read_points(folder / filename)
        except (ValueError, TypeError, OSError, KeyError, IndexError) as exc:
            raise ValueError(f"Bản ghi {i}, scan {fid!r} ({filename}): {exc}") from exc
        paths.add(filename.casefold())
        ids.add(fid)
        frames.append(dict(frame_id=fid, timestamp_us=stamp, lidar_path=filename, global_from_lidar=matrix.tolist()))
    scans = {p.relative_to(folder).as_posix().casefold() for p in folder.rglob("*") if p.suffix.lower() in {".bin", ".pcd"}}
    if not frames or scans != paths:
        raise ValueError("Mỗi scan trong ZIP phải có đúng một bản ghi pose")
    return frames


def prepare_samples(files: Path, destination: Path, label: str, digest: str) -> list:
    metadata = list(files.rglob("samples.jsonl"))
    if len(metadata) != 1:
        raise ValueError("ZIP cần samples.jsonl của đúng một scene")
    source = metadata[0].parent
    calibration = json.loads((source / "calibration.json").read_text(encoding="utf-8-sig"))
    if calibration.get("format_version") != "v1.2.1":
        raise ValueError("Phiên bản calibration chưa hỗ trợ; cần v1.2.1")
    groups = defaultdict(list)
    count = 0
    with metadata[0].open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            count += 1
            row = json.loads(line)
            for sensor, value in row["lidar"]["motion_compensated"].items():
                name = relative_name(value)
                if not (source / name).is_file():
                    continue
                if not name.startswith(f"lidar/motion_compensated/{sensor}/") or not name.endswith(".pcd"):
                    raise ValueError(f"Đường dẫn scan không khớp cảm biến: {name}")
                groups[sensor].append((row, name))
    if not groups:
        raise ValueError("Không có scan motion_compensated khớp samples.jsonl")

    def xyzw_pose(position, rotation):
        if len(rotation) != 4:
            raise ValueError("Quaternion xyzw cần bốn giá trị")
        return pose(position, [rotation[3], *rotation[:3]])

    summaries = []
    for sensor, records in sorted(groups.items()):
        key = hashlib.sha256(sensor.encode()).hexdigest()
        variant = destination / key
        variant.mkdir(parents=True)
        transform = calibration["sensors"]["lidar/" + sensor]["transform_base_link_from_sensor"]
        extrinsic = xyzw_pose(transform["translation_xyz"], transform["rotation_xyzw"])
        frames, previous, used = [], -1, set()
        for row, name in sorted(records, key=lambda entry: entry[0]["timestamp_ns"]):
            ns = row["timestamp_ns"]
            if type(ns) is not int or ns // 1000 <= previous or name in used:
                raise ValueError(f"Timestamp hoặc scan trùng/sai tại {name}")
            previous = ns // 1000
            used.add(name)
            ego = row["ego_pose"]
            try:
                matrix = lidar_to_global(xyzw_pose(ego["position"], ego["orientation_xyzw"]), extrinsic)
                read_points(source / name)
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"Scan {name}: {exc}") from exc
            dest = variant / "files" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            (source / name).rename(dest)
            frames.append(dict(frame_id=str(ns), timestamp_us=previous, lidar_path=name,
                               export_name=f"{digest[:12]}-{key[:8]}-{len(frames):06d}.pcd",
                               global_from_lidar=matrix.tolist()))
        summary = dict(name=label[:120] or "Scene", mode="samples", sensor=sensor,
                       frames=len(frames), samples=count, first_us=frames[0]["timestamp_us"],
                       last_us=frames[-1]["timestamp_us"])
        (variant / "dataset.json").write_text(json.dumps(summary), encoding="utf-8")
        (variant / "manifest.json").write_text(json.dumps(frames, allow_nan=False), encoding="utf-8")
        summaries.append(summary)
    if list(files.rglob("*.pcd")):
        raise ValueError("Có scan motion_compensated thiếu bản ghi trong samples.jsonl")
    return summaries


def frame_mapping(frames: list, job: dict, meta: dict) -> list:
    first, last = job["start_frame"], job["stop_frame"]
    numbers = range(first, last + 1)
    if (job.get("type", "annotation") != "annotation" or not 0 <= first <= last < len(meta["frames"])
            or (job.get("included_frames") is not None and set(job["included_frames"]) != set(numbers))
            or set(numbers).intersection(meta.get("deleted_frames", []))):
        raise ValueError("Cần job 3D annotation liên tục với đủ metadata trong đoạn frame")
    exact, basenames = {}, defaultdict(list)
    for frame in frames:
        name = frame["lidar_path"].removesuffix(".bin") if frame["lidar_path"].endswith(".pcd.bin") else frame["lidar_path"]
        if name in exact:
            raise ValueError(f"Trùng đường dẫn scan sau chuẩn hóa: {name}")
        exact[name] = frame
        basenames[Path(name).name].append(frame)
        if "export_name" in frame:
            basenames[frame["export_name"]].append(frame)
    result, used = [], set()
    previous = -1
    for number in numbers:
        name = meta["frames"][number]["name"].replace("\\", "/")
        choices = [exact[name]] if name in exact else basenames[Path(name).name]
        if len(choices) != 1:
            raise ValueError(f"Frame {number} ({name}): tìm thấy {len(choices)} scan. Kiểm tra tên và thư mục.")
        row = choices[0]
        if row["frame_id"] in used or row["timestamp_us"] <= previous:
            raise ValueError(f"Frame {number} ({name}): scan trùng hoặc sai thứ tự thời gian")
        used.add(row["frame_id"])
        previous = row["timestamp_us"]
        result.append(dict(cvat_frame=number, sample=len(result), file=name, frame_id=row["frame_id"]))
    return result


def dataset_folder(root: Path, dataset_id: str) -> Path:
    if not isinstance(dataset_id, str) or not re.fullmatch(r"[0-9a-f]{64}(?:/[0-9a-f]{64})?", dataset_id):
        raise ValueError("ID dataset không hợp lệ")
    return root / "imports" / dataset_id


def imported_catalog(root: Path) -> dict:
    imports = root / "imports"
    catalog = {}
    for pattern in ("[0-9a-f]*/dataset.json", "[0-9a-f]*/*/dataset.json"):
        for path in imports.glob(pattern):
            key = path.parent.relative_to(imports).as_posix()
            dataset_folder(root, key)
            catalog[key] = json.loads(path.read_text(encoding="utf-8"))
    return catalog


def write_scan_zip(root: Path, dataset_id: str, output: BinaryIO) -> None:
    directory = dataset_folder(root, dataset_id)
    rows = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if not rows or any("export_name" not in row for row in rows):
        raise ValueError("Chọn scene nhập từ samples.jsonl để tải gói CVAT")
    with ZipFile(output, "w", ZIP_STORED) as archive:
        for row in rows:
            archive.write(directory / "files" / row["lidar_path"], row["export_name"])


def bind_dataset(root: Path, dataset_id: str, job: dict, meta: dict) -> tuple[dict, list]:
    from uuid import uuid4

    directory = dataset_folder(root, dataset_id)
    frames = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    rows = frame_mapping(frames, job, meta)
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:24]
    mapping = directory / f"job-{job['id']}-{digest}.csv"
    if not mapping.exists():
        temp = directory / (uuid4().hex + ".tmp")
        try:
            with temp.open("x", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            temp.replace(mapping)
        finally:
            temp.unlink(missing_ok=True)
    base = directory.relative_to(root)
    return dict(manifest=(base / "manifest.json").as_posix(), mapping=(base / mapping.name).as_posix(),
                data_root=(base / "files").as_posix()), rows


def import_scene(root: Path, stream: BinaryIO, length: int, mode: str, label: str, job: dict | None = None, meta: dict | None = None) -> dict:
    if mode not in MODES or not 0 < length <= UPLOAD_LIMIT:
        raise ValueError("Chọn định dạng hợp lệ và ZIP tối đa 512 MiB")
    if not IMPORT_SLOT.acquire(blocking=False):
        raise ValueError("Đang nhập một dataset. Vui lòng thử lại sau.")
    try:
        imports = root / "imports"
        imports.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=imports, prefix=".upload-") as stage:
            temp = Path(stage)
            archive = temp / "upload.zip"
            digest = hashlib.sha256(mode.encode())
            with archive.open("wb") as out:
                remaining = length
                while remaining:
                    chunk = stream.read(min(1024**2, remaining))
                    if not chunk:
                        raise ValueError("Upload bị gián đoạn")
                    out.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
            identifier = digest.hexdigest()
            dest = dataset_folder(root, identifier)
            if mode == "samples":
                if not dest.exists():
                    files = temp / "source"
                    files.mkdir()
                    unpack(archive, files, samples=True)
                    publication = temp / "dataset"
                    prepare_samples(files, publication, label, identifier)
                    archive.unlink()
                    if sum(p.stat().st_size for p in imports.rglob("*") if p.is_file()) > OWNER_LIMIT:
                        raise ValueError("Vượt dung lượng lưu trữ dataset 4 GiB")
                    publication.rename(dest)
                return dict(variants=[dict(id=identifier + "/" + path.parent.name,
                                           **json.loads(path.read_text(encoding="utf-8")))
                                      for path in sorted(dest.glob("*/dataset.json"))])
            if job is None or meta is None:
                raise ValueError("Định dạng này cần chọn job trước khi tải")
            if not dest.exists():
                files = temp / "dataset" / "files"
                files.mkdir(parents=True)
                unpack(archive, files)
                frames = manifest(files, mode)
                frame_mapping(frames, job, meta)
                summary = dict(name=label[:120] or mode, frames=len(frames), mode=mode)
                (files.parent / "manifest.json").write_text(json.dumps(frames, allow_nan=False), encoding="utf-8")
                (files.parent / "dataset.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
                archive.unlink()
                if sum(p.stat().st_size for p in imports.rglob("*") if p.is_file()) > OWNER_LIMIT:
                    raise ValueError("Vượt dung lượng lưu trữ dataset 4 GiB")
                files.parent.rename(dest)
            _, rows = bind_dataset(root, identifier, job, meta)
            return dict(id=identifier, matched=len(rows), preview=[rows[i] for i in sorted({0, len(rows)//2, len(rows)-1})],
                        **json.loads((dest / "dataset.json").read_text(encoding="utf-8")))
    except (BadZipFile, EOFError, UnicodeError) as exc:
        raise ValueError("Không đọc được ZIP hoặc metadata UTF-8") from exc
    finally:
        IMPORT_SLOT.release()
