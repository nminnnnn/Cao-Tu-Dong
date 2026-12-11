"""Browser QA only: fake CVAT, real binary scans and real local application."""
from pathlib import Path
import os
import sys
from http.server import ThreadingHTTPServer
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from test_local_app import setup_scene
from local_app.server import make_handler

from local_app.cvat import CvatClient


def fixture_request(self, path, method="GET", data=None):
    if path == "/api/auth/login" and data == {"username": "tester", "password": "fixture-password"}:
        return {"key": "fixture-session"}
    if path == "/api/users/self" and self.token == "fixture-session":
        return {"username": "tester"}
    raise ValueError("Invalid fixture credentials")


if __name__ == "__main__":
    CvatClient.request = fixture_request
    folder = ROOT / "test-data" / "egoprop-ui-fixture" / uuid.uuid4().hex[:8]
    folder.mkdir(parents=True, exist_ok=True)
    _, service, _ = setup_scene.__wrapped__(folder)()
    (folder / "configs").mkdir()
    (folder / "configs/datasets.json").write_text(
        '{"fixture":{"manifest":"manifest.json","mapping":"frames.csv","data_root":"scans"}}', encoding="utf-8")
    port = int(os.environ.get("EGOPROP_TEST_PORT", "8011"))
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(service, port))
    print(f"QA fixture only: http://127.0.0.1:{port} | task 7 / job 63", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
