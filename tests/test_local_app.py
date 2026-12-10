"""Loopback workflow tests with real PCDs/computation and a deterministic CVAT double."""
from __future__ import annotations

import copy
import csv
import http.client
import json
from pathlib import Path
from threading import Thread
import time
from http.server import ThreadingHTTPServer

import numpy as np
import pytest

from local_app.cvat import find_track, origin_url, same_track
from local_app.scene import Scene, global_to_shape, shape_to_global
from local_app.server import make_handler
from local_app.service import ReviewService


class FakeCvat:
    origin = "http://localhost:8080"
    token = "test-memory-only-token"

    def __init__(self, count=41, start=0, step=1):
        self.writes = 0
        self.timeout_after_write = False
        self.job = dict(id=63, task_id=7, dimension="3d", start_frame=start, stop_frame=start + count - 1)
        self.meta = dict(start_frame=10 if step > 1 else 0, frame_filter=f"step={step}", deleted_frames=[],
                         frames=[dict(name=f"previous/{i:06d}.pcd") for i in range(start)]
                         + [dict(name=f"pointcloud/{i:06d}.pcd") for i in range(count)])
        self.data = dict(version=1, tags=[], shapes=[], tracks=[
            dict(id=19, label_id=2, group=0, source="manual", frame=start, attributes=[], shapes=[
                dict(id=i + 100, type="cuboid", frame=start + i, outside=False, occluded=i == 16,
                     z_order=0, rotation=0, attributes=[dict(spec_id=4, value="keep")],
                     points=[i * .05, 0, 1, 0, 0, .05, 4 + i / 100, 2, 2])
                for i in [0, 8, 16, 24, 32, 40] if i < count]),
            dict(id=20, label_id=2, group=0, source="manual", frame=start, attributes=[], shapes=[
                dict(id=999, type="cuboid", frame=start, outside=False, occluded=False, z_order=0,
                     rotation=0, attributes=[], points=[20, 20, 1, 0, 0, 0, 4, 2, 2])])])

    def request(self, path, method="GET", data=None):
        if path == "/api/jobs?task_id=7&page_size=100&page=1&sort=id":
            return dict(results=[copy.deepcopy(self.job)], next=None)
        if path == "/api/jobs/63":
            return copy.deepcopy(self.job)
        if path == "/api/tasks/7":
            return dict(id=7, dimension="3d", name="moving-vehicle")
        if path == "/api/tasks/7/data/meta":
            return copy.deepcopy(self.meta)
        if path.startswith("/api/labels?"):
            return dict(results=[dict(id=2, name="car")])
        if path == "/api/users/self":
            return dict(username="reviewer")
        raise AssertionError(path)

    def annotations(self, job):
        assert job == 63
        return copy.deepcopy(self.data)

    def update_track(self, job, track, version):
        assert version == self.data["version"]
        self.writes += 1
        self.data["tracks"] = [copy.deepcopy(track) if t["id"] == track["id"] else t for t in self.data["tracks"]]
        self.data["version"] += 1
        if self.timeout_after_write:
            self.timeout_after_write = False
            raise ValueError("Simulated lost response")


@pytest.fixture
def setup_scene(tmp_path):
    def create(start=0, step=1):
        client = FakeCvat(start=start, step=step)
        scans = tmp_path / "scans"
        scans.mkdir(exist_ok=True)
        raw = []
        rng = np.random.default_rng(8)
        xyz = rng.uniform([-1.7, -.8, .2], [1.7, .8, 1.8], size=(60, 3))
        for i in range(41):
            path = scans / f"{i:06d}.pcd"
            points = xyz + [i * .05, 0, 0]
            header = "VERSION .7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\nWIDTH 60\nHEIGHT 1\nPOINTS 60\nDATA binary\n"
            path.write_bytes(header.encode("ascii") + points.astype("<f4").tobytes())
            raw.append(dict(frame_id=f"sample-{i}", timestamp_us=i * 100000,
                            global_from_lidar=np.eye(4).tolist(), lidar_path=f"{i:06d}.pcd"))
        (tmp_path / "manifest.json").write_text(json.dumps(raw))
        with (tmp_path / "frames.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["cvat_frame", "sample", "file", "sample_token"])
            writer.writeheader()
            writer.writerows(dict(cvat_frame=start + i, sample=i, file=f"pointcloud/{i:06d}.pcd", sample_token=f"sample-{i}") for i in range(41))
        service = ReviewService(client, tmp_path, tmp_path / "state", allow_write=True)
        data = dict(task=7, job=63, track=19, manifest="manifest.json", mapping="frames.csv", data_root="scans")
        return client, service, data
    return create


def generate(service, session):
    service.generate(session["id"], session["selected"])
    deadline = time.monotonic() + 30
    while service.runs[session["id"]]["status"] == "running" and time.monotonic() < deadline:
        time.sleep(.02)
    assert service.runs[session["id"]]["status"] == "complete", service.runs
    return service.summary(service.session(session["id"]))


def save_review(service, session):
    for fid in session["review_ids"]:
        session = service.review(session["id"], session["revision"], session["review_version"], frame_id=fid, decision="ok")
    return service.review(session["id"], session["revision"], session["review_version"], save=True)


def test_review_snapshot_required_and_invalidated(setup_scene):
    client, service, data = setup_scene()
    session = generate(service, service.link(data))
    sid, rev = session["id"], session["revision"]
    with pytest.raises(ValueError):
        service.review(sid, rev, 0, save=True)
    with pytest.raises(ValueError):
        service.apply(sid, rev, True)
    saved = save_review(service, session)
    fid = saved["review_ids"][0]
    edited = service.edit_box(sid, fid, service.frame(sid, fid)["editable_points"], rev)
    assert not edited["saved_review"] and fid not in edited["decisions"]
    assert len(edited["decisions"]) == len(saved["review_ids"]) - 1
    assert edited["confidence"][fid] == saved["confidence"][fid]
    with pytest.raises(ValueError):
        service.apply(sid, edited["revision"], True, saved["saved_review"])
    assert client.writes == 0


def test_review_version_and_keyframe_invalidation(setup_scene):
    client, service, data = setup_scene()
    session = generate(service, service.link(data))
    saved = save_review(service, session)
    sid, revision = saved["id"], saved["revision"]
    with pytest.raises(ValueError, match="đã thay đổi"):
        service.review(sid, revision, 0, frame_id=saved["review_ids"][0], decision="fix")
    reset = service.select_keyframes(sid, revision, saved["selected"][:-1])
    assert not reset["generated"] and not reset["saved_review"]
    with pytest.raises(ValueError):
        service.apply(sid, revision, True, saved["saved_review"])
    assert client.writes == 0


def test_zero_proposals_can_verify_without_patching(setup_scene):
    client, service, data = setup_scene()
    track = client.data["tracks"][0]
    base = track["shapes"][0]
    track["shapes"] = [dict(copy.deepcopy(base), frame=i, id=100+i) for i in range(41)]
    session = generate(service, service.link(data))
    assert session["review_ids"] == [] and session["generated"]
    saved = save_review(service, session)
    result = service.apply(saved["id"], saved["revision"], True, saved["saved_review"])
    assert result["applied"] == saved["revision"] and client.writes == 0


def test_round_trip_41_frames_apply_reload_and_restart(setup_scene):
    client, service, data = setup_scene()
    other = copy.deepcopy(client.data["tracks"][1])
    manual = copy.deepcopy(client.data["tracks"][0]["shapes"])
    session = service.link(data)
    assert len(session["keyframes"]) == 6
    before = service.frame(session["id"], "sample-21")
    assert before["source"] == "unlabeled" and before["point_count"] == 60
    session = generate(service, session)
    assert session["predictions"] == 35
    assert len(session["confidence"]) == 35
    assert all("motion_disagreement_m" in row["signals"] for row in session["confidence"].values())
    predicted = service.frame(session["id"], "sample-21")
    assert predicted["footprint"] is not None
    session = save_review(service, session)
    session = service.apply(session["id"], session["revision"], True, session["saved_review"])
    assert session["applied"] == session["revision"]
    assert len(client.data["tracks"][0]["shapes"]) == 41
    assert client.data["tracks"][1] == other
    shapes = {s["frame"]: s for s in client.data["tracks"][0]["shapes"]}
    assert all(shapes[s["frame"]] == s for s in manual)
    service.apply(session["id"], session["revision"], True, session["saved_review"])
    assert client.writes == 1
    service.verify_link(session["id"], "http://localhost:8080/tasks/7/jobs/63?frame=21", "sample-21")
    assert service.frame_link(session["id"], "sample-21")["file"] == "pointcloud/000021.pcd"
    shapes[21]["points"][0] += .8
    updated = service.reload(session["id"], "sample-21")
    assert updated["changed"] == ["sample-21"]
    assert "sample-21" in updated["protected"]
    assert "sample-21" not in updated["selected"]  # user explicitly opts into using edits as anchors
    corrected = service.frame(session["id"], "sample-21")
    assert corrected["box"]["center_x"] == pytest.approx(predicted["box"]["center_x"] + .8)
    assert updated["revision"] is None
    # A new run protects corrections even when they are not selected as anchors.
    updated = generate(service, updated)
    updated = save_review(service, updated)
    service.apply(updated["id"], updated["revision"], True, updated["saved_review"])
    assert find_track(client.data, 19)["shapes"][21]["points"][0] == pytest.approx(corrected["box"]["center_x"])
    restarted = ReviewService(client, service.scene_root, service.state_dir, allow_write=True)
    resumed = restarted.link(data)
    assert len(resumed["keyframes"]) == 7  # predictions never become human keyframes
    assert resumed["frame_id"] == "sample-21"
    assert client.token not in next(service.state_dir.glob("*.json")).read_text()


def test_offset_subsampling_and_mapping_validation(setup_scene):
    client, service, data = setup_scene(start=100, step=2)
    session = service.link(data)
    assert session["mapping"][21]["cvat_frame"] == 121
    assert session["mapping"][21]["source_frame"] == 252
    service.verify_link(session["id"], "http://localhost:8080/tasks/7/jobs/63?frame=121", "sample-21")
    with pytest.raises(ValueError, match="Copy frame"):
        service.verify_link(session["id"], "http://localhost:8080/tasks/7/jobs/63?frame=21", "sample-21")
    csv_path = service.scene_root / "frames.csv"
    content = csv_path.read_text()
    csv_path.write_text(content.replace("pointcloud/000021.pcd", "wrong.pcd"))
    with pytest.raises(ValueError, match="121.*wrong.pcd"):
        service.link(data)


def test_conflict_and_lost_response_do_not_duplicate_tracks(setup_scene):
    client, service, data = setup_scene()
    session = generate(service, service.link(data))
    session = save_review(service, session)
    client.data["tracks"][0]["shapes"][1]["points"][0] += 1
    with pytest.raises(ValueError, match="Track thay đổi"):
        service.apply(session["id"], session["revision"], True, session["saved_review"])
    assert client.writes == 0
    service.reload(session["id"], "sample-8")
    session = generate(service, service.summary(service.session(session["id"])))
    session = save_review(service, session)
    client.timeout_after_write = True
    with pytest.raises(ValueError, match="lost response"):
        service.apply(session["id"], session["revision"], True, session["saved_review"])
    restarted = ReviewService(client, service.scene_root, service.state_dir, allow_write=True)
    recovered = restarted.apply(session["id"], session["revision"], True, session["saved_review"])
    assert recovered["applied"] == recovered["revision"]
    assert client.writes == 1 and len(client.data["tracks"]) == 2
    assert len(restarted.session(session["id"])["generated_frames"]) == 35


def test_fail_closed_on_bad_data_and_outside(setup_scene):
    client, service, data = setup_scene()
    with pytest.raises(ValueError, match="scene-root"):
        service.link(data | {"manifest": "../escape.json"})
    client.data["tracks"][0]["shapes"][2]["outside"] = True
    with pytest.raises(ValueError, match="outside"):
        service.link(data)
    client.data["tracks"][0]["shapes"][2]["outside"] = False
    (service.scene_root / "scans/000021.pcd").unlink()
    with pytest.raises(FileNotFoundError, match="000021.pcd"):
        service.link(data)


def test_geometry_yaw_transform_round_trip_and_dimensions(setup_scene):
    client, service, data = setup_scene()
    session = service.link(data)
    context = service.scene(service.session(session["id"])).frames[0]
    angle = np.pi / 2
    pose = np.array([[0., -1, 0, 10], [1., 0, 0, -3], [0, 0, 1, 0], [0, 0, 0, 1]])
    from propagation.methods import FrameContext
    rotated = FrameContext(context.frame_id, context.timestamp, pose, context.lidar_path)
    shape = copy.deepcopy(client.data["tracks"][0]["shapes"][0])
    shape["points"] = [2., 4, 1, 0, 0, .3, 4.2, 1.8, 1.7]
    box = shape_to_global(shape, rotated, client.data["tracks"][0], "car")
    assert box.center_x == pytest.approx(6) and box.center_y == pytest.approx(-1)
    assert box.yaw == pytest.approx(.3 + angle)
    restored = global_to_shape(box, rotated, 0, shape)
    assert restored["points"] == pytest.approx(shape["points"])


def test_write_requires_revision_and_confirmation(setup_scene):
    client, service, data = setup_scene()
    session = generate(service, service.link(data))
    for revision, confirmed in [(session["revision"], False), ("old-revision", True)]:
        with pytest.raises(ValueError, match="xác nhận"):
            service.apply(session["id"], revision, confirmed)
    service.allow_write = False
    with pytest.raises(ValueError, match="chỉ đọc"):
        service.apply(session["id"], session["revision"], True, session["saved_review"])
    assert client.writes == 0


def test_loopback_http_csrf_host_static_and_zip(setup_scene):
    _, service, _ = setup_scene()
    server = ThreadingHTTPServer(("127.0.0.1", 0), lambda *args: None)
    port = server.server_port
    server.RequestHandlerClass = make_handler(service, port)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    conn = http.client.HTTPConnection("127.0.0.1", port)
    def request(method, path, data=None, headers=None):
        conn.request(method, path, body=data, headers=headers or {})
        response = conn.getresponse()
        return response.status, response.read(), response.headers
    try:
        code, body, headers = request("GET", "/")
        assert code == 200 and b"EgoProp" in body
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        code, _, headers = request("GET", "/open?task=7&job=63")
        assert code == 303 and headers["Location"] == "/login?task=7&job=63"
        assert request("GET", "/login")[0] == 200
        assert request("GET", "/extension.zip")[1][:2] == b"PK"
        assert request("GET", "/../logic-web-exten")[0] == 404
        code, body, _ = request("GET", "/api/status")
        assert code == 200 and service.client.token.encode() not in body
        csrf = json.loads(body)["csrf"]
        body = json.dumps(dict(task=7, job=63))
        assert request("POST", "/api/job", body, {"Content-Type": "application/json"})[0] == 403
        assert request("POST", "/api/job", body, {"Content-Type": "application/json", "Origin": "https://evil.test", "X-EgoProp-CSRF": csrf})[0] == 403
        assert request("POST", "/api/job", body, {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}", "X-EgoProp-CSRF": csrf})[0] == 401
        assert request("GET", "/api/status", headers={"Host": "evil.test"})[0] == 403
    finally:
        conn.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_origin_and_readback_identity():
    assert origin_url("HTTP://LOCALHOST:80/") == "http://localhost"
    assert origin_url("http://[::1]:8000", loopback=True) == "http://[::1]:8000"
    for value in ["https://user:secret@example.com", "file:///tmp", "http://localhost:8000/path"]:
        with pytest.raises(ValueError):
            origin_url(value)
    with pytest.raises(ValueError):
        origin_url("http://example.com", loopback=True)
    track = FakeCvat().data["tracks"][0]
    assert same_track(track, copy.deepcopy(track))
    changed = copy.deepcopy(track)
    changed["shapes"][0]["points"][0] += .1
    assert not same_track(track, changed)


def test_deleted_frame_and_changed_pose_block_write(setup_scene):
    client, service, data = setup_scene()
    session = generate(service, service.link(data))
    session = save_review(service, session)
    client.meta["deleted_frames"] = [21]
    with pytest.raises(ValueError, match="21.*đã bị xóa"):
        service.apply(session["id"], session["revision"], True, session["saved_review"])
    client.meta["deleted_frames"] = []
    manifest = service.scene_root / "manifest.json"
    raw = json.loads(manifest.read_text())
    raw[21]["global_from_lidar"][0][3] = 1
    manifest.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="Scene/PCD/pose"):
        service.apply(session["id"], session["revision"], True, session["saved_review"])
    assert client.writes == 0


def test_generation_failure_keeps_previous_prediction(setup_scene, monkeypatch):
    _, service, data = setup_scene()
    session = generate(service, service.link(data))
    previous = copy.deepcopy(service.session(session["id"])["predictions"])
    def fail(*args, **kwargs):
        raise ValueError("interrupted")
    monkeypatch.setattr("local_app.service.propagate_tracks", fail)
    service.generate(session["id"], session["selected"])
    deadline = time.monotonic() + 3
    while service.runs[session["id"]]["status"] == "running" and time.monotonic() < deadline:
        time.sleep(.01)
    assert service.runs[session["id"]]["status"] == "failed"
    assert service.session(session["id"])["predictions"] == previous
    assert service.session(session["id"])["revision"] == session["revision"]


def test_cvat_transport_canonical_paths_and_no_credential_redirect():
    from http.server import BaseHTTPRequestHandler
    from local_app.cvat import CvatClient
    captured = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_GET(self):
            captured.append((self.path, self.headers.get("Authorization")))
            if "application/vnd.cvat+json" not in self.headers.get("Accept", ""):
                self.send_response(406)
                self.end_headers()
            elif self.path.split("?")[0].endswith("/"):
                self.send_response(404)
                self.end_headers()
            elif "redirect" in self.path:
                self.send_response(302)
                self.send_header("Location", "/credential-target/")
                self.end_headers()
            else:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"tracks": []}')
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = CvatClient(f"http://127.0.0.1:{server.server_port}", "memory-secret")
        client.request("/api/jobs/63/annotations?action=update")
        assert captured[-1] == ("/api/jobs/63/annotations?action=update", "Bearer memory-secret")
        client.request("/api/users/self")
        assert captured[-1][0] == "/api/users/self"
        client.request("/api/users/self/")
        assert captured[-1][0] == "/api/users/self"
        client.auth_scheme = "Token"
        client.annotations(63)
        assert captured[-1][1] == "Token memory-secret"
        with pytest.raises(ValueError, match="redirect"):
            client.request("/api/redirect")
        assert not any(path.startswith("/credential-target") for path, _ in captured)
        with pytest.raises(ValueError):
            client.request("http://evil.test/api/foo")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


@pytest.mark.parametrize("tail", [[], [0, 0, 0, 0, 0, 0, 0], [1, 2, 3, 4, 5, 6, 7]])
def test_cvat_cuboid_geometry_and_extra_values(tail):
    from propagation.methods import FrameContext
    frame = FrameContext("sample-0", 0.0, np.eye(4), Path("unused.pcd"))
    shape = dict(type="cuboid", frame=0, points=[2, 3, 1, 0, 0, .2, 4, 2, 2] + tail)
    box = shape_to_global(shape, frame, {"id": 19}, "car")
    result = global_to_shape(box, frame, 0, shape)
    assert np.allclose(result["points"], shape["points"])


@pytest.mark.parametrize("points", [[0] * 8, [0] * 10, [0] * 15, [0] * 17,
                                    [0] * 15 + [float("nan")]])
def test_cvat_rejects_invalid_cuboid_layout(points):
    from propagation.methods import FrameContext
    frame = FrameContext("sample-0", 0.0, np.eye(4), Path("unused.pcd"))
    with pytest.raises(ValueError, match="9"):
        shape_to_global(dict(type="cuboid", frame=0, points=points), frame, {"id": 19}, "car")


def test_login_session_expires(setup_scene, monkeypatch):
    import time
    from http.cookies import SimpleCookie
    from local_app.cvat import CvatClient
    _, service, _ = setup_scene()
    calls = []
    def verify(client, path, method="GET", data=None):
        if path == "/api/auth/login":
            assert method == "POST" and data == {"username":"tester", "password":"fixture-password"}
            return {"key":"cookie-test-secret"}
        assert path == "/api/users/self"
        calls.append(client.token)
        return {"username": "tester"}
    monkeypatch.setattr(CvatClient, "request", verify)
    server = ThreadingHTTPServer(("127.0.0.1", 0), lambda *args: None)
    port = server.server_port
    server.RequestHandlerClass = make_handler(service, port)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    conn = http.client.HTTPConnection("127.0.0.1", port)
    def request(method, path, data=None, headers=None):
        conn.request(method, path, body=data, headers=headers or {})
        response = conn.getresponse()
        return response.status, json.loads(response.read()), response.headers
    try:
        _, status, _ = request("GET", "/api/status")
        code, _, headers = request("POST", "/api/connect",
            json.dumps({"username":"tester", "password":"fixture-password"}),
            {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}",
             "X-EgoProp-CSRF": status["csrf"]})
        assert code == 200
        cookie = SimpleCookie(headers["Set-Cookie"])[f"egoprop_session_{port}"]
        assert cookie["httponly"] and cookie["samesite"] == "Strict"
        assert cookie["max-age"] == "86400" and cookie["path"] == "/"
        assert "cookie-test-secret" not in headers["Set-Cookie"]
        auth = {"Cookie": f"egoprop_session_{port}=" + cookie.value}
        assert request("GET", "/api/status", headers=auth)[1]["authenticated"]
        assert not request("GET", "/api/status")[1]["authenticated"]
        future = time.time() + 86401
        monkeypatch.setattr(time, "time", lambda: future)
        assert not request("GET", "/api/status", headers=auth)[1]["authenticated"]
    finally:
        conn.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_bev_edit_manual_prediction_apply_and_restore(setup_scene):
    client, service, data = setup_scene()
    session = generate(service, service.link(data))
    other = copy.deepcopy(client.data["tracks"][1])
    original = copy.deepcopy(client.data["tracks"][0]["shapes"][0])
    for fid in ["sample-0", "sample-21"]:
        if not session["generated"]: session = generate(service, session)
        points = service.frame(session["id"], fid)["editable_points"]
        points[0] += 1.5
        points[5] += .15
        points[6] += .5
        before = session["revision"]
        session = service.edit_box(session["id"], fid, points, before)
        assert session["revision"] != before
        assert np.allclose(service.frame(session["id"], fid)["editable_points"], points)
        with pytest.raises(ValueError, match="thay đổi"):
            service.edit_box(session["id"], fid, points, before)
    restored = ReviewService(client, service.scene_root, service.state_dir, allow_write=True)
    assert np.allclose(restored.frame(session["id"], "sample-21")["editable_points"], points)
    session = save_review(restored, session)
    result = restored.apply(session["id"], session["revision"], True, session["saved_review"])
    assert result["applied"] == session["revision"]
    shapes = {s["frame"]: s for s in client.data["tracks"][0]["shapes"]}
    assert np.allclose(shapes[21]["points"], points)
    assert shapes[0]["points"][0] == original["points"][0] + 1.5
    assert shapes[0]["attributes"] == original["attributes"]
    assert client.data["tracks"][1] == other
    writes = client.writes
    restored.apply(session["id"], session["revision"], True, session["saved_review"])
    assert client.writes == writes


def test_bev_edit_validation_and_remote_conflict(setup_scene):
    client, service, data = setup_scene()
    session = service.link(data)
    points = service.frame(session["id"], "sample-0")["editable_points"]
    for bad in [points[:8], points[:6]+[-1,2,2], [float("nan")]+points[1:]]:
        with pytest.raises(ValueError):
            service.edit_box(session["id"], "sample-0", bad, session["revision"])
    session = service.edit_box(session["id"], "sample-0", points, session["revision"])
    session = save_review(service, generate(service, session))
    client.data["tracks"][0]["shapes"][0]["points"][0] += 2
    with pytest.raises(ValueError, match="Track"):
        service.apply(session["id"], session["revision"], True, session["saved_review"])
    assert client.writes == 0
