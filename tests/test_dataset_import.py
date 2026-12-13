"""Dataset imports through the same HTTP handlers used by the shared workspace."""
import csv
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
from threading import Thread
import time
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
import pytest

from local_app.cvat import CvatClient
from local_app.datasets import COLUMNS, bind_dataset, import_scene
from local_app.server import make_handler
from test_local_app import setup_scene


def archive(service, mode="csv", bad_quaternion=False):
    buf, poses = io.BytesIO(), io.StringIO(newline="")
    writer = csv.writer(poses)
    writer.writerow(COLUMNS)
    records, samples, sample_data, egos = [], [], [], []
    q = 2**-.5
    matrix = [[0,-1,0,10],[1,0,0,2],[0,0,1,0],[0,0,0,1]]
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        for i, path in enumerate(sorted((service.scene_root / "scans").glob("*.pcd"))):
            fid = f"sample-{i}"
            filename = "scans/" + path.name
            t = i * 100000
            if mode == "nuscenes":
                filename = "samples/LIDAR_TOP/" + path.name + ".bin"
                z.writestr(filename, np.ones((5,5),dtype="<f4").tobytes())
                sample_data.append(dict(filename=filename, is_key_frame=True, sample_token=fid, timestamp=t,
                                        calibrated_sensor_token="cal", ego_pose_token=fid))
                samples.append(dict(token=fid, scene_token="scene"))
                egos.append(dict(token=fid, translation=[10,2,0], rotation=[q,0,0,q]))
            else:
                z.write(path, filename)
                writer.writerow([fid, filename, t, 10, 2, 0, 0 if bad_quaternion else q, 0, 0, q])
                records.append(dict(token=fid,timestamp=t,lidar_path=filename,points_frame="ego",ego2global=matrix))
        if mode == "csv":
            z.writestr("poses.csv", poses.getvalue())
        elif mode == "openscene":
            z.writestr("openscene.json", json.dumps(records))
        else:
            for name, rows in dict(sample=samples, sample_data=sample_data, ego_pose=egos,
                                   calibrated_sensor=[dict(token="cal",sensor_token="sensor",translation=[0,0,0],rotation=[1,0,0,0])],
                                   sensor=[dict(token="sensor",channel="LIDAR_TOP")]).items():
                z.writestr("v1.0-mini/" + name + ".json", json.dumps(rows))
    return buf.getvalue()


@pytest.mark.parametrize("mode", ["csv", "openscene", "nuscenes"])
def test_import_validates_pose_and_matches_offset_job(setup_scene, mode):
    cvat, svc, _ = setup_scene(start=25, step=2)
    data = archive(svc, mode)
    def upload():
        return import_scene(svc.scene_root, io.BytesIO(data), len(data), mode, "my scene", cvat.job, cvat.meta)
    a = upload()
    assert a == upload() and a["matched"] == 41
    paths, mapping = bind_dataset(svc.scene_root, a["id"], cvat.job, cvat.meta)
    assert [r["cvat_frame"] for r in mapping] == list(range(25,66))
    rows = json.loads((svc.scene_root / paths["manifest"]).read_text())
    np.testing.assert_allclose(np.array(rows[0]["global_from_lidar"]) @ [1,0,0,1], [10,3,0,1], atol=1e-8)
    assert svc.link(dict(task=7, job=63, track=19, **paths))["mapping"][0]["source_frame"] == 60


def test_bad_import_is_atomic(setup_scene):
    cvat, svc, _ = setup_scene()
    data = archive(svc, bad_quaternion=True)
    with pytest.raises(ValueError, match="quaternion"):
        import_scene(svc.scene_root, io.BytesIO(data), len(data), "csv", "error", cvat.job, cvat.meta)
    assert list((svc.scene_root / "imports").iterdir()) == []
    data = archive(svc)
    cvat.meta["frames"][9]["name"] = "unmatched.pcd"
    with pytest.raises(ValueError, match="Frame 9"):
        import_scene(svc.scene_root, io.BytesIO(data), len(data), "csv", "error", cvat.job, cvat.meta)
    assert list((svc.scene_root / "imports").iterdir()) == []


def test_shared_catalog_generate_apply_isolated(setup_scene, monkeypatch):
    cvat, svc, scene = setup_scene()
    catalog = {"demo": {k: scene[k] for k in ("manifest", "mapping", "data_root")}}
    (svc.scene_root / "configs").mkdir()
    (svc.scene_root / "configs/datasets.json").write_text(json.dumps(catalog))
    def request(client, path, method="GET", data=None):
        if path == "/api/auth/login":
            return dict(key=data["username"])
        if path == "/api/users/self":
            return dict(id={"a":1, "b":2}[client.token], username=client.token)
        return cvat.request(path, method, data)

    monkeypatch.setattr(CvatClient, "request", request)
    monkeypatch.setattr(CvatClient, "annotations", lambda self, job: cvat.annotations(job))
    monkeypatch.setattr(CvatClient, "update_track", lambda self, *args: cvat.update_track(*args))
    server = ThreadingHTTPServer(("127.0.0.1",0), lambda *args: None)
    port = server.server_port
    server.RequestHandlerClass = make_handler(svc, port, shared=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    def call(path, data=None, auth=None):
        headers = dict(auth or {})
        if data is not None:
            headers["Origin"] = f"http://127.0.0.1:{port}"
            headers["Content-Type"] = "application/zip" if isinstance(data, bytes) else "application/json"
            data = data if isinstance(data, bytes) else json.dumps(data)
        conn = HTTPConnection("127.0.0.1", port)
        try:
            conn.request("POST" if data is not None else "GET", path, data, headers)
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read()), resp.getheader("Set-Cookie")
        finally:
            conn.close()
    def login(user):
        token = call("/api/status")[1]["csrf"]
        code, _, cookie = call("/api/connect", dict(username=user,password="test"), {"X-EgoProp-CSRF":token})
        assert code == 200
        headers = {"Cookie":cookie.split(";")[0]}
        headers["X-EgoProp-CSRF"] = call("/api/status",auth=headers)[1]["csrf"]
        return headers
    try:
        a, b = login("a"), login("b")
        code, item, _ = call("/api/import-dataset?task=7&job=63&mode=csv", archive(svc), a)
        assert code == 200 and item["matched"] == 41
        payload = dict(task=7, job=63, track=19, dataset_id=item["id"])
        assert call("/api/link", payload, a)[0] == 200
        assert not call("/api/status", auth=b)[1]["imports"]
        assert call("/api/link", payload, b)[0] == 400
        assert call("/api/status", auth=b)[1]["datasets"] == {}
        assert call("/api/link", scene, a)[0] == 400
        assert call("/api/link", dict(task=7, job=63, track=19, dataset_name="demo"), a)[0] == 400
        data = payload
        code, draft, _ = call("/api/link", data, a)
        assert code == 200
        sid = draft["id"]
        assert call("/api/session?session="+sid,auth=b)[0] == 400
        assert call("/api/generate",dict(session=sid,keyframes=draft["selected"]),a)[0] == 200
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            draft = call("/api/session?session="+sid,auth=a)[1]
            if draft["run"]["status"] != "running":
                break
            time.sleep(.05)
        assert draft["predictions"] == 35
        payload = dict(session=sid,revision=draft["revision"],version=draft["review_version"],confirmed=True)
        assert call("/api/finish-export", payload, a)[0] == 200 and cvat.writes == 1
        assert call("/api/logout",{},a)[0] == 200
        assert call("/api/session?session="+sid,auth=a)[0] == 401
        a = login("a")
        assert call("/api/session?session="+sid,auth=a)[1]["applied"] == draft["revision"]
        switch = dict(username="a", password="test", task=7, job=63)
        assert call("/api/connect", switch | {"origin":"https://unconfigured.invalid"}, a)[0] == 400
        assert call("/api/status", auth=a)[1]["authenticated"]
        code, _, cookie = call("/api/connect", switch | {"origin":"http://localhost:9090"}, a)
        assert code == 200
        switched = call("/api/status", auth={"Cookie":cookie.split(";")[0]})[1]
        assert switched["cvat_origin"] == "http://localhost:9090" and switched["datasets"] == {} and switched["sessions"] == []
        assert not call("/api/status", auth=a)[1]["authenticated"]
        assert call("/api/status", auth=b)[1]["cvat_origin"] == cvat.origin
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
