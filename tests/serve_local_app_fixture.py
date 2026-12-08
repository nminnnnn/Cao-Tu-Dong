"""Browser QA only: fake CVAT, real binary scans and real local application."""
from pathlib import Path
import sys
from http.server import ThreadingHTTPServer
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from test_local_app import setup_scene
from local_app.server import make_handler

if __name__ == "__main__":
    folder = ROOT / "results" / "egoprop-ui-fixture" / uuid.uuid4().hex[:8]
    folder.mkdir(parents=True, exist_ok=True)
    _, service, _ = setup_scene.__wrapped__(folder)()
    server = ThreadingHTTPServer(("127.0.0.1", 8011), make_handler(service, 8011))
    print("QA fixture only: http://127.0.0.1:8011 | task 7 / job 63", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
