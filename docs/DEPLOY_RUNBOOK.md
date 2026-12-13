# EgoProp 3D — Runbook triển khai

Tài liệu này mô tả cách triển khai, vận hành và khắc phục sự cố cho EgoProp 3D và CVAT trên một máy chủ AWS Ubuntu. Không ghi mật khẩu, khóa SSH hay nội dung `/etc/egoprop/egoprop.env` vào tài liệu này.

Ký hiệu trong tài liệu:
- `<SERVER>`: địa chỉ IP công khai của máy chủ.
- `<KEY>`: đường dẫn tới file khóa SSH trên máy quản trị.

## 1. Kiến trúc tổng quan

```text
Internet
  │ HTTPS (443)
  ▼
Caddy (systemd, reverse proxy, TLS tự động)
  ├── egoprop.online        → 127.0.0.1:8000  (egoprop.service, Python)
  ├── www.egoprop.online    → redirect sang egoprop.online
  └── cvat.egoprop.online   → 127.0.0.1:8080  (Traefik trong Docker → cvat_server)

egoprop.service
  ├── repo:        /home/ubuntu/egoprop
  ├── venv:        /home/ubuntu/egoprop/.venv
  ├── env file:    /etc/egoprop/egoprop.env (quyền hạn chế, chỉ root đọc)
  ├── state dir:   /srv/egoprop/state  (dataset, bản nháp; nằm ngoài repo)
  └── scene root:  EGOPROP_SCENE_ROOT

CVAT
  ├── thư mục:     /opt/cvat (docker compose)
  ├── container:   cvat_server, cvat_ui, cvat_db, cvat_redis_*, cvat_worker_*, traefik, cvat_opa, ...
  └── supervisord worker ở /opt/cvat/supervisord/*.conf (chạy dưới user ubuntu)
```

Tiến trình EgoProp phải là **duy nhất** (xem mục 6): trạng thái phiên và dataset được quản lý trong bộ nhớ và thư mục state.

## 2. Biến môi trường (`/etc/egoprop/egoprop.env`)

Chỉ liệt kê tên biến. Giá trị được giữ trên server.

| Biến | Ý nghĩa | Giá trị hiện tại (không bí mật) |
|---|---|---|
| `EGOPROP_PORT` | Cổng lắng nghe của backend | `8000` |
| `EGOPROP_CVAT_ORIGIN` | Địa chỉ CVAT backend gọi tới | `https://cvat.egoprop.online` |
| `EGOPROP_PUBLIC_ORIGIN` | URL công khai của EgoProp | `https://egoprop.online` |
| `EGOPROP_STATE_DIR` | Thư mục trạng thái bền vững | `/srv/egoprop/state` |
| `EGOPROP_SCENE_ROOT` | Thư mục gốc chứa scan/LiDAR | (xem file env) |

Kiểm tra tên biến mà không in giá trị:

```sh
sudo cut -d= -f1 /etc/egoprop/egoprop.env
```

## 3. Unit systemd `egoprop.service`

Lệnh khởi động thực tế (`ExecStart`):

```text
/home/ubuntu/egoprop/.venv/bin/python -u scripts/serve_egoprop.py \
  --port ${EGOPROP_PORT} --cvat ${EGOPROP_CVAT_ORIGIN} \
  --public-origin ${EGOPROP_PUBLIC_ORIGIN} --state-dir ${EGOPROP_STATE_DIR} \
  --scene-root ${EGOPROP_SCENE_ROOT} --allow-write
```

Đặc điểm:
- `User=ubuntu`, `WorkingDirectory=/home/ubuntu/egoprop`.
- `Restart=always`, `RestartSec=3`.
- `ProtectSystem=strict`, `ReadWritePaths=/srv/egoprop/state`, `NoNewPrivileges=true`, `PrivateTmp=true`.
- `--allow-write`: người dùng sau khi xác nhận có thể ghi annotation vào CVAT thật.

Lệnh vận hành:

```sh
sudo systemctl status egoprop.service
sudo systemctl restart egoprop.service
sudo systemctl stop egoprop.service
sudo systemctl start egoprop.service
sudo journalctl -u egoprop.service -n 100 --no-pager
sudo journalctl -u egoprop.service -f
```

Dòng khởi động thành công có dạng:

```text
EgoProp: http://127.0.0.1:8000 | CVAT: https://cvat.egoprop.online | write: True
```

## 4. Caddy (reverse proxy, TLS)

File cấu hình: `/etc/caddy/Caddyfile`. Nội dung tối thiểu đã dùng trên máy:

```caddyfile
egoprop.online {
    encode zstd gzip
    request_body {
        max_size 512MiB
    }
    reverse_proxy 127.0.0.1:8000
}

www.egoprop.online {
    redir https://egoprop.online{uri} permanent
}

cvat.egoprop.online {
    request_body {
        max_size 2GiB
    }
    reverse_proxy 127.0.0.1:8080
}
```

Lệnh vận hành:

```sh
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
sudo systemctl status caddy
```

Luôn chạy `caddy validate` trước khi `reload`.

## 5. CVAT

Vị trí: `/opt/cvat`. Stack chạy bằng Docker Compose. Các file compose có sẵn: `docker-compose.yml`, `.override.yml`, `.https.yml`, `.dev.yml`, `.external_db.yml`, `.ci.yml`.

Kiểm tra container:

```sh
sudo docker ps --format '{{.Names}}\t{{.Status}}'
```

Kiểm tra CVAT sống:

```sh
curl -s -o /dev/null -w '%{http_code}\n' https://cvat.egoprop.online/api/server/about   # kỳ vọng 200
```

Quản lý tài khoản (chạy trong container `cvat_server`, không ghi mật khẩu vào log hay tài liệu):

```sh
sudo docker exec -it cvat_server python3 manage.py shell
# trong shell: liệt kê user
#   from django.contrib.auth import get_user_model; print(list(get_user_model().objects.values_list("username","is_superuser")))
```

Kiểm tra đăng nhập qua API (không in token):

```sh
curl -s -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' \
  -d '{"username":"<USER>","password":"<PASS>"}' https://cvat.egoprop.online/api/auth/login
```

Kỳ vọng: `200` khi đúng, `400` khi sai.

Đặt lại mật khẩu một tài khoản: dùng `set_password` trong `manage.py shell`, sau đó lưu. Không đổi mật khẩu của tài khoản đang dùng mà chưa có xác nhận của chủ tài khoản.

## 6. Cập nhật phiên bản (deploy mới)

Trước khi deploy:
1. Chạy test ở local: `.venv/bin/python -m pytest -q`.
2. Đảm bảo thay đổi đã nằm trên `origin` (branch/PR đã được duyệt).
3. Thông báo cho nhóm về thời điểm restart.

Trên server:

```sh
cd /home/ubuntu/egoprop
git status --short                 # ghi nhận các thay đổi chưa commit trước khi pull
git fetch origin
git checkout <tag-hoặc-commit-đã-duyệt>
.venv/bin/python -m pip install -r requirements.txt   # chỉ khi requirements.txt thay đổi
sudo systemctl restart egoprop.service
sudo journalctl -u egoprop.service -n 20 --no-pager   # xác nhận dòng khởi động
curl -s -o /dev/null -w '%{http_code}\n' https://egoprop.online/healthz   # kỳ vọng 200
```

Quy tắc:
- **Chỉ một tiến trình backend** chạy với `--state-dir` đó. Không khởi động thêm instance thứ hai (ví dụ `serve_egoprop.py` chạy tay) trên cùng state.
- Trước khi `git checkout`, phải xử lý các thay đổi chưa commit trên server (xem mục 9).

## 7. Kiểm tra sức khỏe (health check)

| Kiểm tra | Lệnh | Kỳ vọng |
|---|---|---|
| EgoProp qua domain | `curl -s -o /dev/null -w '%{http_code}\n' https://egoprop.online/healthz` | 200 |
| CVAT qua domain | `curl -s -o /dev/null -w '%{http_code}\n' https://cvat.egoprop.online/api/server/about` | 200 |
| Service | `systemctl is-active egoprop.service` | `active` |
| Caddy | `systemctl is-active caddy` | `active` |
| Container CVAT | `sudo docker ps` | các container `Up` |

Lưu ý: `http://127.0.0.1:8000/healthz` trả về 403 "Host không hợp lệ" khi gọi bằng localhost. Đây là hành vi kiểm tra host của EgoProp, không phải lỗi. Dùng domain công khai để kiểm tra.

## 8. Dữ liệu và sao lưu

- Trạng thái bền vững: `/srv/egoprop/state` (dataset đã tải, bản nháp). Không nằm trong repo.
- Dữ liệu CVAT nằm trong các volume Docker của `/opt/cvat`.
- Giới hạn tải lên: ZIP tối đa 512 MiB (Caddy và backend); sau giải nén tối đa 1 GiB và 12.000 mục; mỗi scan 64 MiB; kho dataset 4 GiB mỗi tài khoản.
- Sao lưu (chưa có lịch tự động trong tài liệu này — cần bổ sung):

```sh
sudo systemctl stop egoprop.service
sudo tar -czf /backup/egoprop-state-$(date +%F).tar.gz -C /srv/egoprop state
sudo systemctl start egoprop.service
```

Khôi phục: dừng service, giải nén vào `/srv/egoprop`, khởi động lại service và kiểm tra health check.

## 9. Trạng thái repo trên server cần xử lý

Tại thời điểm viết tài liệu, repo `/home/ubuntu/egoprop` có các thay đổi **chưa commit**, không nên ghi đè khi deploy:

```text
 M handoffs/T16.md
 M handoffs/T17.md
?? CLAUDE.md
?? handoffs/T16/
?? ket-qua-so-sanh.md
?? scripts/serve_egoport.py
```

Commit trên server hiện là `f5c664d`, trong khi `origin/main` ở `6ddba3a`. Trước khi deploy, cần quyết định: đưa các thay đổi này vào commit, hay sao lưu rồi bỏ đi. Không `git reset --hard` khi chưa sao lưu.

Lưu ý: `scripts/serve_egoport.py` (có chữ "port") khác với `scripts/serve_egoprop.py` đang được systemd gọi. Xác nhận trước khi dùng file nào.

## 10. Sự cố thường gặp

| Triệu chứng | Nguyên nhân có thể | Xử lý |
|---|---|---|
| `egoprop.service` không lên | Thiếu biến env, cổng 8000 đang bị chiếm | `journalctl -u egoprop.service -n 100`; kiểm tra `ss -ltnp \| grep 8000` |
| Trang trả 502 | Backend chết hoặc chưa lên | Kiểm tra service, sau đó `reload caddy` nếu cần |
| Đăng nhập EgoProp thất bại | CVAT không tới được hoặc sai tài khoản | Kiểm tra mục 5 và `EGOPROP_CVAT_ORIGIN` |
| CVAT trả 404/502 | Container chưa `Up` | `sudo docker ps`; `sudo docker compose -f /opt/cvat/docker-compose.yml logs --tail=100 cvat_server` |
| Upload bị từ chối | Vượt giới hạn kích thước | Xem giới hạn ở mục 8 |
| Box không ghi được vào CVAT | Thiếu `--allow-write` hoặc quyền tài khoản | Kiểm tra unit file và quyền trên job CVAT |

## 11. Rollback

1. Ghi lại commit hiện tại: `git -C /home/ubuntu/egoprop rev-parse HEAD`.
2. `git checkout <commit-trước-đó>`.
3. `sudo systemctl restart egoprop.service`.
4. Kiểm tra health check (mục 7).

Dữ liệu trong `/srv/egoprop/state` không thay đổi khi rollback code.

## 12. Các việc còn mở

- Chưa có lịch sao lưu tự động cho `/srv/egoprop/state` và volume CVAT.
- Chưa nghiệm thu HTTPS từ Internet với tài khoản người test bên ngoài (xem `docs/EGOPROP_DEPLOY_CHECKLIST.md` mục 6).
- Tài khoản demo CVAT (`teamlead`, `reviewer1`–`3`, `annotator1`–`5`) dùng chung mật khẩu. Nên đổi hoặc tắt sau khi demo.
- Cần quyết định xử lý các thay đổi chưa commit trên server (mục 9).

## 13. CI/CD (GitHub Actions)

File workflow:
- `.github/workflows/ci.yml`: chạy `pytest -q` trên mọi nhánh (trừ push trực tiếp vào `main`) và trên mọi pull request.
- `.github/workflows/cd.yml`: chạy khi có push vào `main` (tức khi merge PR vào `main`). Gồm job `test` rồi job `deploy`. Job `deploy` dùng GitHub environment `production`.

Secret cần khai báo trong repo hoặc environment `production`:
- `DEPLOY_HOST`: IP hoặc tên máy chủ.
- `DEPLOY_USER`: user SSH (hiện là `ubuntu`).
- `DEPLOY_SSH_KEY`: nội dung khóa SSH riêng tư dùng để deploy. Không ghi khóa vào repo.

Luồng deploy trên máy chủ:
1. Dừng nếu repo `/home/ubuntu/egoprop` có thay đổi chưa commit (xem mục 9).
2. `git fetch origin main`, checkout đúng commit `github.sha` ở chế độ detach.
3. Cài lại `requirements.txt` chỉ khi file này thay đổi so với commit trước.
4. `sudo systemctl restart egoprop.service`, kiểm tra `is-active`.
5. Gọi `https://egoprop.online/healthz`. Nếu không trả 200, tự rollback về commit trước và restart service, sau đó job báo lỗi.

Lưu ý vận hành:
- Job deploy chạy trên GitHub-hosted runner và SSH vào VPS. Đây là cấu hình tạm. Khi repo chuyển sang tài khoản có runner riêng, nên đưa runner lên VPS (self-hosted) và bỏ bước SSH.
- Repo trên server hiện đang có thay đổi chưa commit, nên job deploy sẽ dừng ngay ở bước kiểm tra cho đến khi xử lý xong mục 9.
- Lệnh `sudo systemctl restart` cần user `ubuntu` có quyền sudo không hỏi mật khẩu cho đúng unit này. Kiểm tra trước khi bật CD.
- Environment `production` nên bật "Required reviewers" nếu muốn duyệt thủ công trước khi deploy.
- Test chạy trên CI cần dependency từ `requirements.txt`. Một số test có thể phụ thuộc dữ liệu cục bộ trong `data/` hoặc `results/` (đang được gitignore); cần kiểm tra khi CI lần đầu chạy.
- Chưa chạy được pytest local trong phiên này (venv `.venv` không có pip/pytest), nên workflow CI chưa được kiểm chứng trên máy.
