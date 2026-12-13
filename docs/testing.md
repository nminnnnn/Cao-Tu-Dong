# Tài liệu kiểm thử EgoProp 3D

Tài liệu này mô tả **cách kiểm thử** của dự án: phạm vi, tầng kiểm thử, lệnh chạy, kết quả quan sát gần nhất và phần còn thiếu. Mục tiêu là để người khác tái lập đúng kết quả kiểm thử, và để phân biệt rõ cái nào **đã kiểm chứng** với cái nào mới là **giả định**.

Mọi kết quả trong repo phải kèm nhãn **measured** / **assumed** / **projected** (quy tắc trong [RULES.md](../RULES.md)).

## 1. Tầng kiểm thử

```mermaid
flowchart TD
    L4["Tầng 4 · Nghiệm thu thủ công<br/>demo, CVAT thật, user test"]
    L3["Tầng 3 · Kiểm thử trình duyệt<br/>Edge headless, Playwright"]
    L2["Tầng 2 · Kiểm thử tích hợp Python<br/>CLI → BEV → CVAT, import dataset"]
    L1["Tầng 1 · Kiểm thử đơn vị<br/>hình học, nội suy, chấm điểm"]
    L4 --> L3 --> L2 --> L1
```

| Tầng | Công cụ | Chạy ở đâu | Phát hiện lỗi gì |
|---|---|---|---|
| 1 — Đơn vị | pytest | `tests/` | Sai transform, yaw wrap, sai công thức chấm điểm |
| 2 — Tích hợp | pytest + fixture | `tests/` | Sai hợp đồng file, CLI hỏng, dữ liệu tải lên bị từ chối |
| 3 — Trình duyệt | Node test + Playwright/Edge | `tests/browser-smoke.cjs` | Giao diện vỡ, tràn ngang, không đăng nhập được |
| 4 — Nghiệm thu | Con người | CVAT thật, demo offline | Quy trình thật có dùng được không |

Tầng 1–3 chạy tự động. Tầng 4 **không tự động hóa được** và mỗi mục dưới đây đều ghi rõ đã làm hay chưa.

## 2. Lệnh chạy

### Toàn bộ kiểm thử Python

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Kết quả quan sát gần nhất: **153 test đạt** (Python 3.12, Windows). `pytest.ini` giới hạn thu thập trong `tests/` để không quét thư mục dataset lớn.

### Hồi quy nhanh phần lõi

```powershell
.\.venv\Scripts\python.exe -m pytest `
  tests/test_local_app.py `
  tests/test_propagation_methods.py `
  tests/test_propagation_geometry.py `
  tests/test_template_fit.py `
  tests/test_confidence.py `
  -q -p no:cacheprovider --basetemp=results/egoprop-regression-unique
```

Chọn `--basetemp` **mới, riêng cho test**: pytest có thể xóa nội dung thư mục đó ở lần chạy sau.

### Kiểm thử extension và điều hướng

```powershell
node --test tests/job-link.test.cjs tests/extension.test.cjs
```

### Kiểm thử trình duyệt

```powershell
npm install --prefix results/egoprop-browser playwright --no-audit --no-fund
.\.venv\Scripts\python.exe tests/serve_local_app_fixture.py
# Terminal khác; cần Edge có sẵn:
node tests/browser-smoke.cjs
```

Fixture dùng port 8011, tạo thư mục scene/state mới mỗi lần chạy, dùng **CVAT giả lập** và PCD tổng hợp — không kết nối hay ghi lên CVAT của người dùng. Ảnh kiểm tra ghi ở `results/egoprop-browser`. Dừng fixture bằng Ctrl+C.

### Kiểm thử hợp đồng số liệu người dùng

```powershell
.\.venv\Scripts\python.exe scripts\validate_human_results.py `
  --manual results\manual_baseline.csv `
  --user-test results\user_test.csv
```

Validator chỉ kiểm tra schema, trạng thái, giá trị số không âm và sự hiện diện của cặp manual/tool. Nó **không** tính trung bình hay tuyên bố hiệu quả.

Tính saving cho cặp đã đo:

```powershell
.\.venv\Scripts\python.exe scripts\summarize_human_results.py `
  --user-test results\user_test.csv `
  --out results\t16-summary.json
```

Script chỉ lấy các dòng `record_status=measured`, ghép theo participant/task/scene/object/repetition, loại cặp thiếu hoặc trùng, và báo riêng mean pairwise percentage với ratio-of-means.

## 3. Ma trận test theo thành phần

| Test file | Phủ cái gì |
|---|---|
| `tests/evaluation/test_geometry_and_cuboid.py` | Biến đổi thuận/nghịch, góc box, đơn vị |
| `tests/evaluation/test_scoring.py` | Công thức chấm điểm, ngưỡng strict/loose, IoU 3D |
| `tests/evaluation/test_devkit_iou.py` | Đối chiếu IoU với `nuscenes-devkit` |
| `tests/test_propagation_geometry.py` | Ego đi thẳng, ego quay 90°, vật đứng yên trong global |
| `tests/test_propagation_methods.py` | A / baseline / B / C, yaw wrap ±180°, keyframe, giữ ID và dimensions |
| `tests/test_template_fit.py` | Khớp mẫu LiDAR, bước dịch, giới hạn ±3 m |
| `tests/test_confidence.py` | T15 v2: `point_misfit`, `motion_mismatch`, gán mức xanh/vàng/đỏ |
| `tests/test_propagation_cli.py` | CLI sinh box, không ghi đè thư mục run đã có |
| `tests/test_t22.py` | Đường cong keyframe budget, nhóm stationary/moving |
| `tests/test_bev.py`, `tests/test_track_demo.py` | Dựng BEV, ZIP CVAT, hợp đồng đầu ra |
| `tests/test_openscene_loader.py` | Loader OpenScene: token, timestamp, hệ tọa độ |
| `tests/test_dataset_import.py` | Upload ZIP, chuẩn hóa pose, ghép job, từ chối dữ liệu lỗi |
| `tests/test_local_app.py` | HTTP loopback, Host/Origin/CSRF, phiên, quyền ghi, đọc lại sau khi ghi |
| `tests/test_human_results.py` | Hợp đồng CSV T06/T16, cặp manual/tool, aggregate saving |
| `tests/browser-smoke.cjs` | Luồng đăng nhập → dựng scene → BEV → áp dụng trên Edge |
| `tests/job-link.test.cjs`, `tests/extension.test.cjs` | Hợp đồng điều hướng chung website ↔ extension |

## 4. Kiểm thử bắt buộc theo [RULES.md](../RULES.md)

Các case này phải có và không được xoá:

| Case | Test đáp ứng |
|---|---|
| Biến đổi identity | `test_propagation_geometry.py` |
| Biến đổi thuận và nghịch | `test_geometry_and_cuboid.py` |
| Ego đi thẳng, vật đứng yên global | `test_propagation_geometry.py` |
| Ego quay 90° | `test_propagation_geometry.py` |
| Góc cuboid theo rotation và dimensions | `test_geometry_and_cuboid.py` |
| Nội suy bám đúng hai keyframe | `test_propagation_methods.py` |
| Yaw đi theo đường ngắn nhất qua ±180° | `test_propagation_methods.py` |
| Giữ ID và dimensions theo policy | `test_propagation_methods.py` |

## 5. Kiểm chứng chéo với công cụ bên ngoài

| Phép kiểm | Công cụ | Kết quả | Tài liệu |
|---|---|---|---|
| IoU sau khi căn tâm/hướng | `nuscenes-devkit` `scale_iou` | Sai lệch tuyệt đối lớn nhất **0** trên 8.000 cặp | [iou_devkit_verification.md](iou_devkit_verification.md) |
| IoU giữ nguyên tâm/yaw | Shapely | ≈ **1,963 × 10⁻⁸**, dung sai 1e-7 | [iou_devkit_verification.md](iou_devkit_verification.md) |
| Loader và transform | `nuscenes-devkit` | Ba scan LIDAR_TOP khớp tên và ma trận | [nuscenes_verification.md](nuscenes_verification.md) |
| Frame ↔ sample token | `nuscenes-devkit` | Đã xác minh | [handoffs/T02](../handoffs/T02.md) |
| Bộ chấm trên dữ liệu thật | CLI + GT nuPlan/OpenScene | Xem [T17](../handoffs/T17.md), [T22](../handoffs/T22.md) | — |

## 6. Nghiệm thu thủ công đã làm

| Nghiệm thu | Kết quả quan sát | Bằng chứng |
|---|---|---|
| Mở BEV offline, đủ 41 frame, bật/tắt lớp | Đạt, không lỗi JavaScript | [T21a](../handoffs/T21a.md), [T13](../handoffs/T13.md) |
| Kéo/xoay box C, lưu JSON, nạp lại | Payload sau nạp khớp bản gốc | [T21b](../handoffs/T21b.md) |
| Import → sửa → export CVAT | 41 frame, đúng một cuboid mỗi frame; một frame đã sửa, 40 frame giữ nguyên | [T13](../handoffs/T13.md), `results/cvat-review/` |
| Đăng nhập → dán job → BEV → F5 | Khôi phục phiên đúng tài khoản | `results/egoprop-browser/` |
| Hai tài khoản khác quyền | Tài khoản B bị từ chối khi xin dataset của A | [EGOPROP_DEPLOY_CHECKLIST.md](EGOPROP_DEPLOY_CHECKLIST.md) |
| Kiểm tra pose trên scan thật | Ba scan nuScenes và ba scan OpenScene khớp manifest | [EGOPROP_DEPLOY_CHECKLIST.md](EGOPROP_DEPLOY_CHECKLIST.md) |
| Thời gian mở viewer offline | Chrome trên máy demo: trung bình **0,496 s**, đạt mục tiêu dưới 3 s | [T21a](../handoffs/T21a.md) |
| User test manual vs tool | **2 cặp**, cùng một người; xem giới hạn bên dưới | [T16](../handoffs/T16.md) |

## 7. Phần còn thiếu — không được coi là đã kiểm thử

| Hạng mục | Trạng thái | Rủi ro |
|---|---|---|
| Round-trip ghi annotation có xác thực trên job CVAT thật | **Chưa chạy** | Ghi vào CVAT là bước không thể hoàn tác; cần job thử trước |
| Người dùng ngoài nhóm tự import và tự dùng | **Chưa nghiệm thu** | Luồng upload có thể vỡ với dữ liệu thật |
| Tải đồng thời trên máy staging | **Chưa đo** | Giới hạn tài nguyên chưa có số |
| Sao lưu và khôi phục | **Chưa thử** | Mất bản nháp review khi sự cố |
| Truy cập qua HTTPS từ Internet | **Chưa có** | Cần tên miền và máy staging |
| Load unpacked extension trên Chrome/Edge thật | **Chưa** | Mới chỉ kiểm thử bằng Chrome API giả lập |
| Keyframe có nhiễu (mô phỏng người vẽ) | **Chưa chạy** | Số benchmark hiện dùng keyframe hoàn hảo lấy từ nhãn tự động |
| Người đo độc lập quan sát T06/T16 | **Chưa có** | Thời gian hiện tự bấm giờ |
| Export kiểm chứng cho lượt manual `ego-stationary` | **Chưa có** | Chất lượng và số frame của lượt này chưa kiểm chứng được |

## 8. Quy tắc khi thêm test

- Test phải **fail trước khi fix** và pass sau khi fix; không thêm test chỉ để tăng số lượng.
- Không dùng `except Exception: pass`, không bỏ qua test, không hard-code đường dẫn máy.
- Test hình học phải nêu rõ hệ tọa độ và đơn vị.
- Không commit dữ liệu thô, credential hoặc output sinh ra; test dùng fixture trong `tests/`.
- Mọi số liệu trong báo cáo phải truy được về lệnh đã chạy và file kết quả.
