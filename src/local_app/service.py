"""Review sessions and verified, conflict-aware single-track updates."""
from __future__ import annotations

import copy
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import time
from pathlib import Path
from threading import RLock, Thread
import uuid

import numpy as np

from evaluation.cuboid import Cuboid
from evaluation.geometry import bev_corners
from propagation.confidence import (BoxSignals, ConfidenceConfig, PointIndex, assess_signals,
                                    fit_template, keyframe_context, motion_disagreement)
from propagation.methods import propagate_tracks

from .cvat import CvatClient, find_track, same_track
from .scene import Scene, global_to_shape, read_points, shape_to_global


class ReviewService:
    def __init__(self, client: CvatClient, scene_root: Path, state_dir: Path,
                 allow_write: bool = False) -> None:
        self.client, self.scene_root, self.state_dir = client, scene_root.resolve(), state_dir
        self.allow_write = allow_write
        self.import_root = self.scene_root
        state_dir.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.sessions: dict[str, dict] = {}
        self.scenes: dict[str, Scene] = {}
        self.runs: dict[str, dict] = {}
        for path in state_dir.glob("*.json"):
            session = json.loads(path.read_text(encoding="utf-8"))
            if session["origin"] == self.client.origin:
                self.sessions[session["id"]] = session

    def dataset_root(self, manifest):
        return self.import_root if manifest.startswith("imports/") else self.scene_root

    def save(self, session: dict) -> None:
        path = self.state_dir / f"{session['id']}.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(session, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        # Windows indexers may briefly hold an otherwise valid destination file.
        for attempt in range(5):
            try:
                temp.replace(path)
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in {5, 32} or attempt == 4:
                    raise
                time.sleep(.025 * (attempt + 1))

    def task_jobs(self, task: int) -> list:
        info = self.client.request(f"/api/tasks/{task}")
        if info.get("dimension") != "3d":
            raise ValueError("Chỉ hỗ trợ task CVAT 3D")
        jobs = []
        page = 1
        while True:
            batch = self.client.request(f"/api/jobs?task_id={task}&page_size=100&page={page}&sort=id")
            for job in batch["results"]:
                if job["task_id"] == task:
                    jobs.append({key: job[key] for key in ("id", "start_frame", "stop_frame")})
            if not batch.get("next") or not batch["results"]:
                return jobs
            page += 1

    def open_job(self, task: int, job_id: int) -> dict:
        job = self.client.request(f"/api/jobs/{job_id}")
        if job["task_id"] != task or job.get("dimension") not in {None, "3d"}:
            raise ValueError("Task/job không khớp hoặc job không phải 3D")
        task_data = self.client.request(f"/api/tasks/{task}")
        if task_data.get("dimension") != "3d":
            raise ValueError("Chỉ hỗ trợ task 3D")
        annotations = self.client.annotations(job_id)
        labels = self.client.request(f"/api/labels?task_id={task}&page_size=100")
        names = {r["id"]: r["name"] for r in labels.get("results", [])}
        tracks = []
        for track in annotations.get("tracks", []):
            shapes = track.get("shapes", [])
            if shapes and all(s["type"] == "cuboid" for s in shapes):
                first = next((s for s in shapes if not s.get("outside")), shapes[0])
                tracks.append(dict(id=track["id"], label=names.get(track["label_id"], str(track["label_id"])),
                                   first_frame=first["frame"], box=first["points"], shapes=len(shapes)))
        return dict(task=task, job=job_id, name=task_data.get("name", f"Job {job_id}"),
                    tracks=tracks, allow_write=self.allow_write, origin=self.client.origin)

    def link(self, data: dict) -> dict:
        task, job_id, track_id = int(data["task"]), int(data["job"]), int(data["track"])
        info = self.open_job(task, job_id)
        choices = {t["id"]: t for t in info["tracks"]}
        if track_id not in choices:
            raise ValueError("Chọn một track cuboid đang tồn tại")
        job = self.client.request(f"/api/jobs/{job_id}")
        meta = self.client.request(f"/api/tasks/{task}/data/meta")
        scene = Scene.load(self.dataset_root(data["manifest"]), data["manifest"], data["mapping"], data["data_root"], job, meta)
        snapshot = find_track(self.client.annotations(job_id), track_id)
        if any(s.get("outside") for s in snapshot["shapes"]):
            raise ValueError("MVP chỉ hỗ trợ track liên tục; hãy chọn một track không có shape outside")
        mapped = {m["cvat_frame"]: f for m, f in zip(scene.mapping, scene.frames)}
        manual = {}
        for shape in snapshot["shapes"]:
            if shape["frame"] in mapped:
                frame = mapped[shape["frame"]]
                manual[frame.frame_id] = asdict(shape_to_global(shape, frame, snapshot, choices[track_id]["label"]))
        if len(manual) < 2:
            raise ValueError("Cần ít nhất hai cuboid thủ công thuộc scene đã liên kết")
        identity = {k: str(data[k]) for k in ("task", "job", "track", "manifest", "mapping", "data_root")}
        session_id = hashlib.sha256(json.dumps([self.client.origin, identity], sort_keys=True).encode()).hexdigest()[:24]
        identity["mapping_path"] = identity.pop("mapping")
        with self.lock:
            previous = self.sessions.get(session_id)
            if previous:
                # Never reclassify our own explicit prediction shapes as human keyframes.
                session = previous
                if scene.mapping != session["mapping"]:
                    raise ValueError("Mapping đã thay đổi; dùng scene/mapping mới để mở phiên mới")
                if scene.fingerprint() != session["scene_fingerprint"]:
                    raise ValueError("Scene đã thay đổi; dùng đường dẫn scene mới để mở phiên mới")
            else:
                session = dict(id=session_id, origin=self.client.origin, **identity,
                               name=scene.name, mapping=scene.mapping, snapshot=snapshot,
                               manual=manual, selected=list(manual), predictions={}, confidence={},
                               revision=None, applied=None, pending=None, frame_id=scene.frames[0].frame_id,
                               protected=[], read_at=None, frame_link_verified=False, frame_parameter="frame")
                session["scene_fingerprint"] = scene.fingerprint()
                self.sessions[session_id] = session
            self.scenes[session_id] = scene
            self.save(session)
            return self.summary(session)

    def session(self, session_id: str) -> dict:
        if session_id not in self.sessions:
            raise ValueError("Không tìm thấy phiên review")
        return self.sessions[session_id]

    def scene(self, session: dict) -> Scene:
        if session["id"] not in self.scenes:
            job = self.client.request(f"/api/jobs/{session['job']}")
            meta = self.client.request(f"/api/tasks/{session['task']}/data/meta")
            scene = Scene.load(self.dataset_root(session["manifest"]), session["manifest"], session["mapping_path"], session["data_root"], job, meta)
            if scene.mapping != session["mapping"] or scene.fingerprint() != session["scene_fingerprint"]:
                raise ValueError("Mapping không còn khớp phiên đã lưu; hãy liên kết scene lại")
            self.scenes[session["id"]] = scene
        return self.scenes[session["id"]]

    def revalidate(self, session: dict) -> Scene:
        job = self.client.request(f"/api/jobs/{session['job']}")
        if job["task_id"] != int(session["task"]):
            raise ValueError("Job không còn thuộc task đã liên kết")
        meta = self.client.request(f"/api/tasks/{session['task']}/data/meta")
        scene = Scene.load(self.dataset_root(session["manifest"]), session["manifest"], session["mapping_path"], session["data_root"], job, meta)
        if scene.fingerprint() != session["scene_fingerprint"]:
            raise ValueError("Scene/PCD/pose đã thay đổi; liên kết scene mới trước khi sinh hoặc ghi")
        self.scenes[session["id"]] = scene
        return scene

    def summary(self, session: dict) -> dict:
        return {k: copy.deepcopy(session[k]) for k in (
            "id", "origin", "task", "job", "track", "name", "mapping", "selected", "revision",
            "applied", "frame_id", "confidence", "protected", "read_at", "frame_link_verified",
            "manifest", "mapping_path", "data_root")
        } | dict(review_ids=list(session.get("review_ids", [])), decisions=dict(session.get("decisions", {})),
                 generated=session.get("generated", False), review_version=session.get("review_version", 0),
                 saved_review=session.get("saved_review"), pending_write=bool(session.get("pending")),
                 write_acknowledged=bool(session.get("write_acknowledged")), edited_ids=list(session.get("bev_edits", {})), keyframes=list(session["manual"]), predictions=len(session["predictions"]), proposal_ids=list(session["predictions"]),
                 allow_write=self.allow_write, run=copy.deepcopy(self.runs.get(session["id"])))

    def generate(self, session_id: str, selected: list[str]) -> dict:
        with self.lock:
            session = self.session(session_id)
            if session.get("pending"):
                raise ValueError("Lần ghi trước chưa xác minh; áp dụng lại để đối chiếu trước khi sinh box")
            if self.runs.get(session_id, {}).get("status") == "running":
                raise ValueError("Đang sinh box cho phiên này")
            if len(set(selected)) != len(selected) or len(selected) < 2 or not set(selected) <= session["manual"].keys():
                raise ValueError("Xác nhận ít nhất hai keyframe thủ công khác nhau")
            scene = self.revalidate(session)
            session.update(generated=False, saved_review=None)
            self.save(session)
            frozen = copy.deepcopy(session)
            run = dict(status="running", done=0, total=len(scene.frames), error=None)
            self.runs[session_id] = run

        def work() -> None:
            try:
                keys = sorted([Cuboid.from_dict(frozen["manual"][f]) for f in selected], key=lambda b: b.timestamp)
                result = propagate_tracks({frozen["track"]: keys}, scene.frames, "C")
                # Preserve the original human geometry, including per-keyframe dimensions.
                result.update({(frozen["track"], f): Cuboid.from_dict(box) for f, box in frozen["manual"].items()})
                confidences = {}
                indexes = {}
                cfg = ConfidenceConfig.load()

                def index(frame_id: str) -> PointIndex:
                    if frame_id not in indexes:
                        frame = scene.context(frame_id)
                        indexes[frame_id] = PointIndex(read_points(frame.lidar_path), frame.global_from_lidar)
                    return indexes[frame_id]

                for i, frame in enumerate(scene.frames):
                    box = result.get((frozen["track"], frame.frame_id))
                    if box and frame.frame_id not in frozen["manual"]:
                        context = keyframe_context(keys, box.timestamp)
                        near = context.nearest_keyframe
                        current, reference = index(frame.frame_id), index(near.frame_id)
                        fit = fit_template(reference.local_xy(near, cfg.fit.template_margin_m, cfg.fit.ground_clearance_m),
                                           current.local_xy(box, cfg.fit.search_margin_m, cfg.fit.ground_clearance_m), cfg.fit)
                        distance, angle = motion_disagreement(keys, box)
                        signals = BoxSignals(current.count(box), reference.count(near), context.nearest_keyframe_s,
                                             context.speed_mps, context.yaw_rate_deg_s,
                                             None if fit is None else fit.shift_m,
                                             None if fit is None else fit.dyaw_deg, distance, angle)
                        level, reasons = assess_signals(box.category, signals, cfg)
                        confidences[frame.frame_id] = dict(level=level, reasons=reasons, signals=asdict(signals))
                    run["done"] = i + 1
                with self.lock:
                    live = self.session(session_id)
                    if live["manual"] != frozen["manual"] or live["snapshot"] != frozen["snapshot"]:
                        raise ValueError("Annotation thay đổi khi đang sinh; giữ kết quả trước, vui lòng sinh lại")
                    live.update(selected=selected, predictions={f: asdict(b) for (_, f), b in result.items()
                                if f not in live["manual"]}, confidence=confidences,
                                revision=uuid.uuid4().hex, applied=None, pending=None)
                    live.update(generated=True, review_ids=list(live["predictions"]), decisions={},
                                review_version=0, saved_review=None)
                    self.save(live)
                    run["status"] = "complete"
            except Exception as exc:
                run.update(status="failed", error=str(exc))

        Thread(target=work, daemon=True).start()
        return run.copy()

    def edit_box(self, session_id: str, frame_id: str, points: list, revision: str | None) -> dict:
        with self.lock:
            session = self.session(session_id)
            if session.get("pending") or self.runs.get(session_id, {}).get("status") == "running":
                raise ValueError("Chờ thao tác đang chạy hoàn tất trước khi sửa box")
            if revision != session["revision"]:
                raise ValueError("Phiên đã thay đổi; tải lại frame trước khi lưu")
            if (not isinstance(points, list) or len(points) != 9
                    or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in points)
                    or not np.isfinite(points).all()):
                raise ValueError("Nhập đủ 9 thông số box")
            scene = self.revalidate(session)
            mapping = next((m for m in scene.mapping if m["frame_id"] == frame_id), None)
            if mapping is None:
                raise ValueError("Frame không thuộc phiên")
            raw = session["manual"].get(frame_id) or session["predictions"].get(frame_id)
            if not raw:
                raise ValueError("Frame chưa có box để chỉnh")
            template = next((s for s in session["snapshot"]["shapes"] if s["frame"] == mapping["cvat_frame"]),
                            session["snapshot"]["shapes"][0])
            shape = copy.deepcopy(template)
            shape.update(frame=mapping["cvat_frame"], outside=False,
                         points=points + template["points"][9:])
            shape.pop("id", None)
            box = shape_to_global(shape, scene.context(frame_id), session["snapshot"], raw["category"])
            session = copy.deepcopy(session)
            session.setdefault("bev_edits", {})[frame_id] = shape
            session["manual"][frame_id] = asdict(box)
            session["predictions"].pop(frame_id, None)
            if frame_id in session.get("review_ids", []) and frame_id not in session["selected"]:
                session.setdefault("decisions", {}).pop(frame_id, None)
            else:
                session.update(generated=False, decisions={}, review_ids=[])
            session["saved_review"] = None
            if frame_id not in session["protected"]:
                session["protected"].append(frame_id)
            session.update(revision=uuid.uuid4().hex, applied=None)
            self.save(session)
            self.sessions[session_id] = session
            return self.summary(session)

    def frame(self, session_id: str, frame_id: str) -> dict:
        with self.lock:
            session = self.session(session_id)
            scene = self.scene(session)
            if frame_id not in {f.frame_id for f in scene.frames}:
                raise ValueError("Frame không thuộc phiên")
            context = scene.context(frame_id)
            cloud = read_points(context.lidar_path)
            # Deterministic visual decimation only; scoring uses full scans.
            points = cloud[::max(1, (len(cloud) + 39999) // 40000)]
            manual = session["manual"].get(frame_id)
            predicted = session["predictions"].get(frame_id)
            raw_box = manual or predicted
            footprint = None
            if raw_box:
                box = Cuboid.from_dict(raw_box)
                corners = np.column_stack((bev_corners(box), np.full(4, box.center_z), np.ones(4)))
                footprint = (corners @ np.linalg.inv(context.global_from_lidar).T)[:, :2].tolist()
            local_shape = None
            if raw_box:
                local_shape = session.get("bev_edits", {}).get(frame_id)
                if local_shape is None and manual:
                    local_shape = next((s for s in session["snapshot"]["shapes"] if s["frame"] ==
                                        next(m["cvat_frame"] for m in scene.mapping if m["frame_id"] == frame_id)), None)
                if local_shape is None:
                    local_shape = global_to_shape(Cuboid.from_dict(raw_box), context, 0, session["snapshot"]["shapes"][0])
            session["frame_id"] = frame_id
            self.save(session)
            return dict(frame=next(m for m in scene.mapping if m["frame_id"] == frame_id),
                        points=points.round(3).tolist(), point_count=len(cloud), footprint=footprint,
                        editable_points=local_shape["points"][:9] if local_shape else None,
                        box=raw_box, source="manual" if manual else "prediction" if predicted else "unlabeled",
                        confidence=session["confidence"].get(frame_id))

    def select_keyframes(self, session_id: str, revision: str, selected: list) -> dict:
        with self.lock:
            session = copy.deepcopy(self.session(session_id))
            if (session["revision"] != revision or session.get("pending")
                    or self.runs.get(session_id, {}).get("status") == "running"):
                raise ValueError("Không thể đổi keyframe lúc này; tải lại phiên")
            if not isinstance(selected, list) or len(set(selected)) != len(selected) or not set(selected) <= session["manual"].keys():
                raise ValueError("Keyframe không thuộc track đang chọn")
            if set(selected) != set(session["selected"]):
                session.update(selected=selected, generated=False, decisions={}, review_ids=[], saved_review=None,
                               applied=None, revision=uuid.uuid4().hex)
                self.save(session)
                self.sessions[session_id] = session
            return self.summary(session)

    def review(self, session_id: str, revision: str, version: int, *, frame_id=None, decision=None, save=False) -> dict:
        with self.lock:
            current = self.session(session_id)
            if (not current.get("generated") or not revision or current["revision"] != revision
                    or current.get("review_version", 0) != version or current.get("pending")
                    or self.runs.get(session_id, {}).get("status") == "running"):
                raise ValueError("Phiên xét duyệt đã thay đổi; tải lại trước khi tiếp tục")
            session = copy.deepcopy(current)
            decisions = session["decisions"]
            if save:
                if any(decisions.get(fid) != "ok" for fid in session["review_ids"]):
                    raise ValueError("Cần duyệt tất cả đề xuất trước khi lưu kết quả")
                session["saved_review"] = uuid.uuid4().hex
            else:
                if frame_id not in session["review_ids"] or decision not in ("ok", "fix", "pending"):
                    raise ValueError("Frame hoặc quyết định xét duyệt không hợp lệ")
                if decision == "pending":
                    decisions.pop(frame_id, None)
                else:
                    decisions[frame_id] = decision
                session["saved_review"] = None
            session["review_version"] += 1
            self.save(session)
            self.sessions[session_id] = session
            return self.summary(session)

    def finish_export(self, session_id: str, revision: str, version: int, confirmed: bool) -> dict:
        with self.lock:
            session = self.session(session_id)
            if (not confirmed or not self.allow_write or revision != session["revision"]
                    or version != session.get("review_version", 0)
                    or not (session.get("generated") or session.get("pending"))):
                raise ValueError("Kiểm tra quyền ghi, kết quả sinh và phiên hiện tại trước khi xuất")
            if self.runs.get(session_id, {}).get("status") == "running":
                raise ValueError("Chờ sinh box hoàn tất trước khi xuất")
            return self.apply(session_id, revision, True, session.get("saved_review"), finish_track=True)

    def apply(self, session_id: str, revision: str, confirmed: bool, saved_review: str = "", *, finish_track: bool = False) -> dict:
        with self.lock:
            session = self.session(session_id)
            if not self.allow_write:
                raise ValueError("Dịch vụ đang chỉ đọc. Khởi động với --allow-write sau khi thử job 3D")
            if not confirmed or not revision or revision != session["revision"]:
                raise ValueError("Cần xác nhận đúng phiên prediction đang xem")
            if self.runs.get(session_id, {}).get("status") == "running":
                raise ValueError("Chờ sinh box hoàn tất trước khi áp dụng")
            scene = self.revalidate(session)
            annotations = self.client.annotations(int(session["job"]))
            current = find_track(annotations, int(session["track"]))
            pending = session.get("pending")
            if pending and same_track(current, pending):
                session.update(snapshot=current, applied=revision, pending=None,
                               generated_frames=list(session["predictions"]))
                self.save(session)
                return self.summary(session)
            if pending:
                if same_track(current, session["snapshot"]) and not session.get("write_acknowledged"):
                    session["pending"] = None
                    self.save(session)
                    raise ValueError("Đã đối chiếu: CVAT vẫn giữ track trước lần ghi. Kiểm tra rồi xác nhận lại.")
                raise ValueError("Chưa xác minh được lần ghi trước. Đối chiếu track trong CVAT; không ghi lặp.")
            if not finish_track and (not session.get("generated") or not session.get("saved_review")
                    or saved_review != session["saved_review"]
                    or any(session["decisions"].get(fid) != "ok" for fid in session["review_ids"])):
                raise ValueError("Lưu kết quả xét duyệt của phiên hiện tại trước khi áp dụng")
            if not same_track(current, session["snapshot"]):
                before = {s["frame"]: s for s in session["snapshot"]["shapes"]}
                after = {s["frame"]: s for s in current["shapes"]}
                changed = [str(f) for f in sorted(before.keys() | after.keys()) if before.get(f) != after.get(f)]
                raise ValueError("Track thay đổi ở frame " + ", ".join(changed) + "; tải lại trước khi áp dụng")
            if session["applied"] == revision:
                return self.summary(session)
            target = copy.deepcopy(current)
            shapes = {s["frame"]: s for s in target["shapes"]}
            if len(shapes) != len(target["shapes"]):
                raise ValueError("Track có shape trùng frame")
            manual_frames = {m["frame_id"] for m in scene.mapping if m["cvat_frame"] in shapes}
            # Only shapes recorded as our previous predictions can be replaced.
            replaceable = set(session.get("generated_frames", []))
            for mapping, context in zip(scene.mapping, scene.frames):
                frame_id, number = mapping["frame_id"], mapping["cvat_frame"]
                if frame_id not in session["predictions"] or frame_id in session["manual"]:
                    continue
                if frame_id in manual_frames and frame_id not in replaceable:
                    continue
                template = max((s for s in current["shapes"] if s["frame"] <= number),
                               key=lambda s: s["frame"], default=current["shapes"][0])
                shapes[number] = global_to_shape(Cuboid.from_dict(session["predictions"][frame_id]), context, number, template)
            for edited in session.get("bev_edits", {}).values():
                shapes[edited["frame"]] = copy.deepcopy(edited)
            target["shapes"] = sorted(shapes.values(), key=lambda s: s["frame"])
            if same_track(current, target):
                session.update(snapshot=current, applied=revision, generated_frames=list(session["predictions"]))
                self.save(session)
                return self.summary(session)
            session["write_acknowledged"] = False
            session["pending"] = target
            self.save(session)  # Recover after timeout or process restart by reading CVAT first.
            self.client.update_track(int(session["job"]), target, annotations["version"])
            session["write_acknowledged"] = True
            self.save(session)
            readback = find_track(self.client.annotations(int(session["job"])), int(session["track"]))
            if not same_track(readback, target):
                raise ValueError("Đọc lại CVAT chưa khớp payload; giữ trạng thái chưa xác minh, không ghi lặp")
            session.update(snapshot=readback, applied=revision, pending=None,
                           generated_frames=list(session["predictions"]))
            self.save(session)
            return self.summary(session)

    def reload(self, session_id: str, frame_id: str) -> dict:
        with self.lock:
            session = copy.deepcopy(self.session(session_id))
            scene = self.scene(session)
            if frame_id not in {m["frame_id"] for m in scene.mapping}:
                raise ValueError("Frame không thuộc phiên")
            if self.runs.get(session_id, {}).get("status") == "running":
                raise ValueError("Chờ sinh box xong trước khi tải lại")
            if session.get("pending"):
                raise ValueError("Lần ghi trước chưa xác minh; bấm Áp dụng lại để đối chiếu trước")
            current = find_track(self.client.annotations(int(session["job"])), int(session["track"]))
            if any(s.get("outside") for s in current["shapes"]):
                raise ValueError("Track có outside; hãy chọn lại một đoạn liên tục")
            old = {s["frame"]: s for s in session["snapshot"]["shapes"]}
            now = {s["frame"]: s for s in current["shapes"]}
            changed = [m for m in scene.mapping if old.get(m["cvat_frame"]) != now.get(m["cvat_frame"])]
            for mapping in changed:
                fid, number = mapping["frame_id"], mapping["cvat_frame"]
                shape = now.get(number)
                session.get("bev_edits", {}).pop(fid, None)
                session["predictions"].pop(fid, None)
                session["confidence"].pop(fid, None)
                if shape is None:
                    raise ValueError(f"Shape frame {number} đã bị xóa; mở lại scene để kiểm tra phạm vi")
                box = shape_to_global(shape, scene.context(fid), current, next(iter(session["manual"].values()))["category"])
                session["manual"][fid] = asdict(box)
                if fid not in session["protected"]:
                    session["protected"].append(fid)
            if changed:
                # Geometry-dependent confidence is stale until the user explicitly regenerates.
                session.update(revision=None, applied=None, confidence={}, generated=False, saved_review=None, decisions={}, review_ids=[])
            session.update(snapshot=current, read_at=datetime.now(timezone.utc).isoformat(), frame_id=frame_id)
            self.sessions[session_id] = session
            self.save(session)
            return self.summary(session) | dict(changed=[m["frame_id"] for m in changed])

    def verify_link(self, session_id: str, link: str, frame_id: str) -> dict:
        from urllib.parse import parse_qs, urlsplit
        with self.lock:
            session = self.session(session_id)
            url = urlsplit(link)
            query = parse_qs(url.query)
            mapping = next((m for m in session["mapping"] if m["frame_id"] == frame_id), None)
            if (not mapping or f"{url.scheme}://{url.netloc}" != self.client.origin
                    or url.path.rstrip("/") != f"/tasks/{session['task']}/jobs/{session['job']}"
                    or query.get("frame") != [str(mapping["cvat_frame"]) ]):
                raise ValueError("Copy frame link phải khớp máy chủ, task/job và frame BEV đang xem")
            session["frame_link_verified"] = True
            self.save(session)
            return self.summary(session)

    def frame_link(self, session_id: str, frame_id: str) -> dict:
        session = self.session(session_id)
        if session["applied"] != session["revision"] or not session["applied"]:
            raise ValueError("Áp dụng và xác minh prediction trước khi mở frame để sửa")
        if not session["frame_link_verified"]:
            raise ValueError("Đối chiếu Copy frame link của CVAT trước khi dùng nút mở frame")
        mapping = next(m for m in session["mapping"] if m["frame_id"] == frame_id)
        return dict(url=f"{self.client.origin}/tasks/{session['task']}/jobs/{session['job']}?frame={mapping['cvat_frame']}",
                    file=mapping["file"])
