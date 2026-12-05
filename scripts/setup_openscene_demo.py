"""Download and verify the four shared OpenScene Mini demo clips."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import pickle
import shutil
import subprocess
import tarfile

import numpy as np
from PIL import Image


BASE = "https://huggingface.co/datasets/OpenDriveLab/OpenScene/resolve/main/openscene-v1.1"
LOG = "2021.06.28.16.29.11_veh-38_01415_01821"
RELEASE = PurePosixPath("openscene-v1.1")
METADATA = RELEASE / "meta_datas/mini" / f"{LOG}.pkl"
SENSORS = RELEASE / "sensor_blobs/mini"
CHANNELS = {"CAM_F0", "CAM_B0", "CAM_L0", "CAM_L1", "CAM_L2", "CAM_R0", "CAM_R1", "CAM_R2"}
CLIPS = (
    ("ego-stationary", 0, 40, "c9d09ed9289659c3"),
    ("ego-turn", 200, 240, "284e02c314dc5d3b"),
    ("moving-vehicle", 240, 280, "d5338ab6d5255f2a"),
    ("near-stationary-vehicle", 440, 480, "b3ac1610e15b54fa"),
)
ARCHIVES = {
    "metadata": (
        "openscene_metadata_mini.tgz", "openscene_metadata_mini.tgz", 534344190,
        "c2e08867e062ba916eccd56df191e728d42fb94de854c28f2226eed14cecd8be",
    ),
    "camera": (
        "camera_0.tgz", "openscene_sensor_mini_camera/openscene_sensor_mini_camera_0.tgz", 3504835272,
        "b49823d5faa909023707833f67ea4c36f0ef20a46135f4a9c5a79eaf18c768ba",
    ),
    "lidar": (
        "lidar_0.tgz", "openscene_sensor_mini_lidar/openscene_sensor_mini_lidar_0.tgz", 2487971099,
        "67d128c49cc7f4b59d8bf44ef3683b9f04cbfa0b0509d256a0eaeddb9d4da7db",
    ),
}


def get_archive(root: Path, kind: str, extract_only: bool) -> Path:
    filename, remote, expected_size, expected_hash = ARCHIVES[kind]
    path = root / filename
    size = path.stat().st_size if path.exists() else 0
    if size != expected_size:
        if extract_only or size > expected_size:
            raise ValueError(f"Unexpected archive size for {path}: {size}/{expected_size}")
        subprocess.run(
            ["curl.exe", "--fail", "--location", "--retry", "3", "--continue-at", "-",
             "--output", str(path), f"{BASE}/{remote}"],
            check=True,
        )
    if path.stat().st_size != expected_size:
        raise ValueError(f"Incomplete download: {path}")
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != expected_hash:
            raise ValueError(f"SHA-256 mismatch: {path}")
    return path


def extract_files(archive: Path, root: Path, expected: set[PurePosixPath]) -> None:
    missing = set(expected)
    with tarfile.open(archive, "r|gz") as bundle:
        for member in bundle:
            name = PurePosixPath(member.name)
            if name not in missing or not member.isfile():
                continue
            destination = root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            partial = destination.with_suffix(destination.suffix + ".part")
            with bundle.extractfile(member) as source, partial.open("wb") as output:
                shutil.copyfileobj(source, output)
            partial.replace(destination)
            missing.remove(name)
            if not missing:
                return
    raise ValueError(f"{archive.name} is missing {len(missing)} required files")


def sensor_path(relative: str) -> PurePosixPath:
    name = PurePosixPath(relative)
    if len(name.parts) != 3 or name.parts[0] != LOG or ".." in name.parts or "\\" in relative:
        raise ValueError(f"Unexpected sensor path: {relative}")
    return SENSORS / name


def verify_pcd(path: Path) -> None:
    with path.open("rb") as cloud:
        fields = {}
        for line in cloud:
            key, *values = line.split()
            fields[key] = values
            if key == b"DATA":
                break
        if fields.get(b"DATA") != [b"binary"] or fields[b"FIELDS"][:3] != [b"x", b"y", b"z"]:
            raise ValueError(f"Unexpected PCD layout: {path}")
        stride = sum(int(size) * int(count)
                     for size, count in zip(fields[b"SIZE"], fields[b"COUNT"], strict=True))
        points = int(fields[b"POINTS"][0])
        if points <= 0 or path.stat().st_size - cloud.tell() != points * stride:
            raise ValueError(f"Incomplete PCD payload: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/openscene"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--extract-only", action="store_true")
    mode.add_argument("--verify-existing", action="store_true",
                      help="Use sensor files already extracted under the data root")
    args = parser.parse_args()
    root = args.root
    root.mkdir(parents=True, exist_ok=True)
    extract_files(get_archive(root, "metadata", args.extract_only), root, {METADATA})
    # Only deserialize metadata after checking the official archive digest.
    with (root / METADATA).open("rb") as file:
        frames = pickle.load(file)

    cameras, lidar, clips = set(), set(), []
    for name, start, end, track in CLIPS:
        items = []
        for index in range(start, end + 1):
            frame = frames[index]
            if set(frame["cams"]) != CHANNELS or track not in frame["anns"]["track_tokens"]:
                raise ValueError(f"Missing camera or target track at frame {index}")
            np.testing.assert_allclose(frame["ego2global"] @ frame["lidar2ego"],
                                       frame["lidar2global"], rtol=0, atol=1e-8)
            for channel, camera in frame["cams"].items():
                for field, shape in (("cam_intrinsic", (3, 3)),
                                     ("sensor2lidar_rotation", (3, 3)),
                                     ("sensor2lidar_translation", (3,))):
                    values = np.asarray(camera[field])
                    if values.shape != shape or not np.isfinite(values).all():
                        raise ValueError(f"Invalid {field} for {channel} at frame {index}")
            images = {channel: sensor_path(camera["data_path"])
                      for channel, camera in frame["cams"].items()}
            cloud = sensor_path(frame["lidar_path"])
            cameras.update(images.values())
            lidar.add(cloud)
            items.append({"index": index, "frame_id": frame["token"],
                          "timestamp_us": int(frame["timestamp"]),
                          "cameras": {key: str(path) for key, path in images.items()},
                          "lidar": str(cloud)})
        if any(not 0 < b["timestamp_us"] - a["timestamp_us"] <= 550000
               for a, b in zip(items, items[1:])):
            raise ValueError(f"Unexpected frame gap in {name}")
        clips.append({"name": name, "track_token": track, "frames": items})

    if not args.verify_existing:
        for kind, paths in (("camera", cameras), ("lidar", lidar)):
            print(f"Extracting {len(paths)} {kind} files", flush=True)
            extract_files(get_archive(root, kind, args.extract_only), root, paths)
    for path in cameras:
        with Image.open(root / path) as image:
            image.load()
    for path in lidar:
        verify_pcd(root / path)

    output = root / "demo_clips.json"
    output.write_text(json.dumps({"dataset": "OpenScene v1.1 Mini", "log": LOG,
                                  "metadata": str(METADATA), "clips": clips}, indent=2),
                      encoding="utf-8")
    print(f"Verified {len(clips)} clips, {len(cameras)} unique camera images, "
          f"{len(lidar)} unique LiDAR files. Manifest: {output}")


if __name__ == "__main__":
    main()
