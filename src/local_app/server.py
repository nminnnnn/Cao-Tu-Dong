"""Run with python scripts/serve_egoprop.py. No additional web dependencies."""
from __future__ import annotations

import argparse
from http.cookies import CookieError
from http.cookies import SimpleCookie
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
from urllib.parse import parse_qs, urlsplit
import zipfile
import io

from .cvat import CvatClient, origin_url
from .service import ReviewService

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web" / "dist"


def dataset_catalog(root: Path) -> dict:
    path = root / "configs" / "datasets.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8-sig"))


def browse_scene(root: Path, folder: str, field: str) -> dict:
    extensions = {"manifest": ".json", "mapping": ".csv", "data-root": None}
    if field not in extensions or not isinstance(folder, str):
        raise ValueError("Yêu cầu chọn đường dẫn không hợp lệ")
    directory = (root / folder).resolve()
    if not directory.is_relative_to(root) or not directory.is_dir():
        raise ValueError("Chọn thư mục bên trong scene-root")
    entries = []
    for entry in directory.iterdir():
        if entry.name.startswith(".") or entry.is_symlink() or (getattr(entry, "is_junction", lambda: False)() or not entry.resolve().is_relative_to(root)):
            continue
        is_dir = entry.is_dir()
        if is_dir or (extensions[field] and entry.suffix.lower() == extensions[field] and entry.is_file()):
            entries.append(dict(name=entry.name, directory=is_dir))
    entries.sort(key=lambda e: (not e["directory"], e["name"].casefold()))
    return dict(folder=directory.relative_to(root).as_posix(), entries=entries)


def make_handler(service: ReviewService, port: int):
    csrf = secrets.token_urlsafe(32)
    active_session = ("", 0.0)
    session_cookie_name = f"egoprop_session_{port}"
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {"http://" + host for host in hosts}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            # Request URLs may contain local job identifiers; do not log them.
            return

        def send(self, status: int, data: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if getattr(self, "credential_cookie", None):
                self.send_header("Set-Cookie", self.credential_cookie)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(data)

        def json(self, data: dict, status: int = 200) -> None:
            self.send(status, json.dumps(data, ensure_ascii=False, allow_nan=False).encode(), "application/json; charset=utf-8")

        def signed_in(self) -> bool:
            try:
                # Inspect this session cookie independently of unrelated local-app cookies.
                values = []
                for entry in self.headers.get("Cookie", "").split(";"):
                    name, separator, value = entry.strip().partition("=")
                    if separator and name == session_cookie_name:
                        values.append(value)

                session_id, expires = active_session
                return bool(session_id and time.time() < expires and
                            any(secrets.compare_digest(value, session_id) for value in values))
            except (CookieError, TypeError):
                return False

        def valid_host(self) -> bool:
            if self.headers.get("Host") not in hosts:
                self.json({"error": "Host không hợp lệ"}, 403)
                return False
            return True

        def do_GET(self) -> None:
            if not self.valid_host():
                return
            url = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if url.path == "/api/status":
                    if not self.signed_in():
                        self.json(dict(authenticated=False, workspace_api=3, csrf=csrf, cvat_origin=service.client.origin))
                        return
                    self.json(dict(version="0.1.0", workspace_api=3, cvat_origin=service.client.origin,
                                   authenticated=bool(service.client.token), allow_write=service.allow_write,
                                   auth_scheme=getattr(service.client, "auth_scheme", "Bearer"),
                                   scene_root=str(service.scene_root), datasets=dataset_catalog(service.scene_root), csrf=csrf,
                                   sessions=[service.summary(s) for s in service.sessions.values()]))
                elif url.path.startswith("/api/") and not self.signed_in():
                    self.json({"error": "Cần đăng nhập CVAT"}, 401)
                elif url.path == "/api/frame":
                    self.json(service.frame(query["session"], query["frame_id"]))
                elif url.path == "/api/session":
                    self.json(service.summary(service.session(query["session"])))
                elif url.path == "/api/frame-link":
                    self.json(service.frame_link(query["session"], query["frame_id"]))
                elif url.path == "/extension.zip":
                    buffer = io.BytesIO()
                    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                        for path in (ROOT / "extension").glob("*"):
                            if path.is_file():
                                archive.write(path, path.name)
                    self.send(200, buffer.getvalue(), "application/zip")
                else:
                    path = WEB / ("index.html" if url.path == "/" else "review.html" if url.path == "/open" else url.path.lstrip("/"))
                    if path.resolve() == (WEB / "review.html").resolve() and not (query.get("task") and query.get("job")):
                        path = WEB / "task.html"
                    if path.resolve() in {(WEB / name).resolve() for name in ("review.html", "task.html")} and not self.signed_in():
                        self.send_response(303)
                        self.send_header("Location", "/login" + ("?" + url.query if url.query else ""))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        return
                    if url.path == "/login":
                        path = WEB / "login.html"
                    if not path.resolve().is_relative_to(WEB.resolve()) or not path.is_file():
                        self.json({"error": "Không tìm thấy trang"}, 404)
                        return
                    content_type = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                                    ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}.get(path.suffix, "application/octet-stream")
                    self.send(200, path.read_bytes(), content_type)
            except (ValueError, KeyError, StopIteration, OSError) as exc:
                self.json({"error": str(exc) or "Không tìm thấy frame"}, 400)

        def do_POST(self) -> None:
            nonlocal active_session
            if not self.valid_host():
                return
            if (self.headers.get("Origin") not in origins
                    or not secrets.compare_digest(self.headers.get("X-EgoProp-CSRF", ""), csrf)):
                self.json({"error": "Yêu cầu phải xuất phát từ trang EgoProp local"}, 403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Cần payload JSON tối đa 64 KiB")
                data = json.loads(self.rfile.read(length))
                path = urlsplit(self.path).path
                if path == "/api/connect":
                    username = data.get("username")
                    password = data.get("password")
                    if not isinstance(username, str) or not username.strip() or not isinstance(password, str) or not password:
                        raise ValueError("Nhập tên đăng nhập và mật khẩu CVAT")
                    origin = service.client.origin
                    if urlsplit(origin).scheme != "https" and urlsplit(origin).hostname not in {"localhost", "127.0.0.1", "::1"}:
                        raise ValueError("Cần địa chỉ CVAT HTTPS khi đăng nhập từ máy chủ bên ngoài")
                    login = CvatClient(origin).request("/api/auth/login", "POST",
                                                       {"username": username.strip(), "password": password})
                    token = login.get("key") if isinstance(login, dict) else None
                    if not isinstance(token, str) or not token:
                        raise ValueError("CVAT chưa cấp phiên đăng nhập. Kiểm tra phương thức xác thực của máy chủ.")
                    candidate = CvatClient(origin, token, "Token")
                    user = candidate.request("/api/users/self")
                    session_id = secrets.token_urlsafe(32)
                    with service.lock:
                        service.client.token = token
                        service.client.auth_scheme = candidate.auth_scheme
                        active_session = (session_id, time.time() + 86400)
                    self.credential_cookie = f"{session_cookie_name}={session_id}; Max-Age=86400; Path=/; HttpOnly; SameSite=Strict"
                    self.json(dict(connected=True, username=user.get("username", "CVAT")))
                elif not self.signed_in():
                    self.json({"error": "Cần đăng nhập CVAT"}, 401)
                elif path == "/api/logout":
                    with service.lock:
                        if any(run.get("status") == "running" for run in service.runs.values()):
                            raise ValueError("Chờ sinh box hoàn tất trước khi đăng xuất")
                        active_session = ("", 0.0)
                        service.client.token = ""
                    self.credential_cookie = f"{session_cookie_name}=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"
                    self.json({"logged_out": True})
                elif path == "/api/browse":
                    self.json(browse_scene(service.scene_root, data.get("folder", "."), data.get("field", "")))
                elif path == "/api/task-jobs":
                    self.json({"jobs": service.task_jobs(int(data["task"]))})
                elif path == "/api/job":
                    self.json(service.open_job(int(data["task"]), int(data["job"])))
                elif path == "/api/link":
                    self.json(service.link(data))
                elif path == "/api/edit-box":
                    self.json(service.edit_box(data["session"], data["frame_id"], data["points"], data.get("revision")))
                elif path == "/api/keyframes":
                    self.json(service.select_keyframes(data["session"], data.get("revision"), data["keyframes"]))
                elif path == "/api/generate":
                    self.json(service.generate(data["session"], data["keyframes"]))
                elif path in {"/api/review-decision", "/api/save-review"}:
                    self.json(service.review(data["session"], data["revision"], data["version"],
                                             frame_id=data.get("frame_id"), decision=data.get("decision"),
                                             save=path == "/api/save-review"))
                elif path == "/api/finish-export":
                    self.json(service.finish_export(data["session"], data["revision"], data["version"], data.get("confirmed") is True))
                elif path == "/api/apply":
                    self.json(service.apply(data["session"], data["revision"], data.get("confirmed") is True, data.get("saved_review", "")))
                elif path == "/api/reload":
                    self.json(service.reload(data["session"], data["frame_id"]))
                elif path == "/api/verify-link":
                    self.json(service.verify_link(data["session"], data["link"], data["frame_id"]))
                else:
                    self.json({"error": "Không tìm thấy API"}, 404)
            except (ValueError, KeyError, TypeError, OSError, StopIteration) as exc:
                self.json({"error": str(exc) or "Dữ liệu yêu cầu không hợp lệ"}, 400)

    return Handler


class WorkspaceServer(ThreadingHTTPServer):
    def server_bind(self):
        if os.name == "nt":
            self.allow_reuse_address = False
            self.allow_reuse_port = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main() -> None:
    parser = argparse.ArgumentParser(description="EgoProp local website and BEV review")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--cvat", default="http://localhost:8080")
    parser.add_argument("--auth-scheme", choices=["Bearer", "Token"], default="Bearer")
    parser.add_argument("--scene-root", type=Path, default=ROOT)
    parser.add_argument("--state-dir", type=Path, default=ROOT / "results" / "egoprop-local")
    parser.add_argument("--allow-write", action="store_true", help="Enable confirmed single-track CVAT PATCH")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port phải nằm trong 1..65535")
    service = ReviewService(CvatClient(origin_url(args.cvat), os.environ.get("EGOPROP_CVAT_TOKEN", ""), args.auth_scheme),
                            args.scene_root, args.state_dir, args.allow_write)
    try:
        server = WorkspaceServer(("127.0.0.1", args.port), make_handler(service, args.port))
    except OSError as exc:
        parser.exit(1, f"Không mở được cổng {args.port}. Kiểm tra dịch vụ đang chạy. {exc}\n")
    print(f"EgoProp: http://127.0.0.1:{args.port} | CVAT: {service.client.origin} | write: {args.allow_write}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
