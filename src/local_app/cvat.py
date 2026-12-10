"""Small CVAT REST adapter. Credentials stay in process memory."""
from __future__ import annotations

import copy
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import numpy as np


def origin_url(value: str, *, loopback: bool = False) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.path not in {"", "/"}
            or parsed.query or parsed.fragment):
        raise ValueError("Cần địa chỉ gốc HTTP(S), không chứa đường dẫn hoặc mật khẩu")
    if loopback and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("EgoProp phải dùng địa chỉ loopback")
    hostname = parsed.hostname.lower()
    host = f"[{hostname}]" if ":" in hostname else hostname.encode("idna").decode()
    port = parsed.port
    suffix = f":{port}" if port and (parsed.scheme, port) not in {("http", 80), ("https", 443)} else ""
    return f"{parsed.scheme}://{host}{suffix}"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("CVAT trả redirect; kiểm tra địa chỉ cấu hình")


class CvatClient:
    def __init__(self, origin: str, token: str = "", auth_scheme: str = "Bearer") -> None:
        self.origin = origin_url(origin)
        if token and any(not 33 <= ord(char) <= 126 for char in token):
            raise ValueError("Token phải là chuỗi ASCII không chứa khoảng trắng hoặc ký tự điều khiển")
        self.token = token
        if auth_scheme not in {"Token", "Bearer"}:
            raise ValueError("Kiểu xác thực phải là Bearer hoặc Token")
        self.auth_scheme = auth_scheme

    def request(self, path: str, method: str = "GET", data: dict | None = None):
        parsed = urlsplit(path)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith("/api/"):
            raise ValueError("Chỉ cho phép endpoint API của CVAT đã cấu hình")
        # CVAT uses slashless API routes. Keep query parameters for annotation updates.
        path = urlunsplit(("", "", parsed.path.rstrip("/"), parsed.query, ""))
        headers = {"Accept": "application/vnd.cvat+json, application/json, */*;q=0.8"}
        if self.token:
            headers["Authorization"] = f"{self.auth_scheme} {self.token}"
        body = None if data is None else json.dumps(data, allow_nan=False).encode()
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.origin + path, data=body, headers=headers, method=method)
        try:
            with build_opener(NoRedirect).open(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as exc:
            # Never echo remote bodies: they can contain account details or tokens.
            if parsed.path == "/api/auth/login" and exc.code in {400, 401, 403}:
                raise ValueError("CVAT từ chối đăng nhập. Kiểm tra tên đăng nhập, mật khẩu và trạng thái tài khoản.") from None
            if exc.code == 404:
                raise ValueError(f"CVAT HTTP 404 tại {parsed.path}: kiểm tra địa chỉ CVAT, endpoint và ID job") from None
            raise ValueError(f"CVAT HTTP {exc.code}: kiểm tra token, quyền và phiên bản API") from None
        except (URLError, TimeoutError, OSError):
            raise ValueError("Không kết nối được CVAT; kiểm tra dịch vụ và cổng cấu hình") from None

    def annotations(self, job: int) -> dict:
        return self.request(f"/api/jobs/{job}/annotations")

    def update_track(self, job: int, track: dict, version: int) -> None:
        # PATCH scoped to one existing track; never replace the job annotations.
        self.request(f"/api/jobs/{job}/annotations?action=update", "PATCH",
                     {"version": version, "tags": [], "shapes": [], "tracks": [track]})


def find_track(annotations: dict, track_id: int) -> dict:
    matches = [t for t in annotations.get("tracks", []) if t["id"] == track_id]
    if len(matches) != 1:
        raise ValueError("Track đã bị xóa hoặc đổi ID; hãy mở và chọn lại track")
    return copy.deepcopy(matches[0])


def same_track(left: dict, right: dict) -> bool:
    """Compare geometry, identity and all state/attributes, tolerating float round trips."""
    a, b = copy.deepcopy(left), copy.deepcopy(right)
    sa = sorted(a.pop("shapes", []), key=lambda s: s["frame"])
    sb = sorted(b.pop("shapes", []), key=lambda s: s["frame"])
    if a != b or len(sa) != len(sb):
        return False
    for x, y in zip(sa, sb):
        # Server-generated shape IDs are not part of the update payload identity.
        x.pop("id", None)
        y.pop("id", None)
        px, py = x.pop("points", []), y.pop("points", [])
        if (x != y or len(px) != len(py)
                or not np.allclose(px, py, atol=1e-5, rtol=0)):
            return False
    return True
