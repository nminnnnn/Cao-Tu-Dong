# EgoProp website và local workspace

Triển khai theo [logic-web-exten](../logic-web-exten). Trang bắt đầu và extension cùng tạo URL GET `/open?origin=…&task=…&job=…&frame=…`; mở link không ghi annotation. Website xử lý URL trong trình duyệt, không analytics và không gọi CVAT từ trang HTTPS.

## Chạy

Từ thư mục repo, dùng Python đã cài `requirements.txt`:

```powershell
.venv/Scripts/python.exe scripts/serve_egoprop.py
```

Mở **http://127.0.0.1:8000**. Dùng `python` thay đường dẫn `.venv` nếu môi trường đã kích hoạt. Dịch vụ không thêm dependency Python web framework.

```powershell
python scripts/serve_egoprop.py --cvat http://localhost:8080 --port 8000 --scene-root .
```

Dịch vụ mặc định chỉ đọc. Sau khi kiểm tra tương thích trên job CVAT 3D thử, khởi động với `--allow-write` để cho phép PATCH một track có xác nhận. Token nhập trên workspace local hoặc qua biến môi trường `EGOPROP_CVAT_TOKEN`; token được ghi nhớ bằng cookie HttpOnly, SameSite=Strict trong 1 ngày sau khi kết nối thành công. Cookie khôi phục xác thực khi mở lại trang hoặc khởi động lại dịch vụ; link job, track và đường dẫn scene cũng được ghi nhớ bằng cookie 1 ngày trên cùng trình duyệt và địa chỉ truy cập. Mặc định dùng API access token **Bearer** tạo trong profile CVAT; token đăng nhập cũ dùng lựa chọn **Token** trên form hoặc `--auth-scheme Token`. `--state-dir` mặc định `results/egoprop-local` (được ignore bởi quy tắc `results/*` sẵn có). Mỗi phiên được lưu theo origin/task/job/track/đường dẫn scene; không ghi credential vào session, URL hoặc log.

Xem hướng dẫn dữ liệu và thao tác chi tiết tại **http://127.0.0.1:8000/guide.html** hoặc [guide.html](dist/guide.html). Cần manifest với `frame_id`, `timestamp_us`, `lidar_path`, `global_from_lidar`; `frames.csv` với `cvat_frame`, `sample`, `file`, `sample_token` (hoặc `frame_id`). Tên file phải khớp metadata task, số frame dùng offset và `step` thật. Dữ liệu LiDAR nằm trong `--scene-root`; hỗ trợ binary PCD và nuScenes BIN. Không đọc GT.

`cvat_frame` là chỉ số annotation/URL **trong task**, không phải số frame của dữ liệu nguồn. Job bắt đầu ở 100 thì sample thứ 21 có thể là `cvat_frame=121`. `metadata.frames` của task đã lấy mẫu: không áp dụng `frame_filter` lần thứ hai. Backend lưu riêng `source_frame = data.start_frame + cvat_frame * step` để đối chiếu dữ liệu nguồn. Xem [quy đổi frame trong CVAT 2.74.1](https://github.com/cvat-ai/cvat/blob/v2.74.1/cvat/apps/dataset_manager/bindings.py). Frame đã xóa, CSV thiếu frame ở giữa đoạn hoặc scene/PCD/pose thay đổi đều chặn sinh/ghi.

## Extension

Trong `chrome://extensions` / `edge://extensions`, bật Developer mode, **Load unpacked** thư mục [extension/](../extension). Hoặc tải `http://127.0.0.1:8000/extension.zip` rồi giải nén. Cấu hình CVAT/EgoProp origin trong Options. Quyền `activeTab` đọc tab khi người dùng bấm; `storage` lưu origin, tùy chọn và ID tab. Host permissions chỉ loopback để kiểm tra tab cũ vẫn là EgoProp trước khi dùng lại. Không lưu credential CVAT, không inject vào CVAT, không suy đoán frame từ DOM.

`dist/job-link.js` là nguồn parser; `extension/job-link.js` là bản sao để Load unpacked độc lập. Sau khi sửa parser, đồng bộ bằng:

```powershell
Copy-Item web/dist/job-link.js extension/job-link.js
node --test tests/job-link.test.cjs tests/extension.test.cjs
```

## Kiến trúc

| Thành phần | Trách nhiệm |
|---|---|
| `web/dist/index.html`, `landing.js` | Trang bắt đầu tĩnh, kiểm tra link job và mở local |
| `web/dist/review.html`, `review.js` | BEV canvas, timeline, keyframe, cảnh báo, xác nhận ghi và nhận chỉnh sửa |
| `src/local_app/server.py` | HTTP loopback, kiểm tra Host/Origin/CSRF, phục vụ trang và API |
| `src/local_app/scene.py` | Ánh xạ frame thực, kiểm tra PCD/pose/timestamp và adapter cuboid |
| `src/local_app/service.py` | Lưu phiên, chạy C/T15 v2, xung đột, PATCH và đọc lại xác minh |
| `src/local_app/cvat.py` | CVAT REST, cấm redirect credential, cập nhật phạm vi một track |
| `extension/` | Popup MV3, Options, hợp đồng điều hướng chung với website |

Core geometry, phương pháp C và T15 v2 được giữ ở các module hiện hữu. Backend dùng chúng trực tiếp; không thay thuật toán bằng dữ liệu giả. Điểm hiển thị được lấy mẫu tối đa khoảng 40.000, computation dùng toàn bộ scan.

## Kiểm thử

```powershell
.venv/Scripts/python.exe -m pytest tests/test_local_app.py tests/test_propagation_methods.py tests/test_propagation_geometry.py tests/test_template_fit.py tests/test_confidence.py -q -p no:cacheprovider --basetemp=results/egoprop-regression-unique
node --test tests/job-link.test.cjs tests/extension.test.cjs
```

Chọn đường dẫn `--basetemp` **mới, chỉ dành cho test**: pytest quản lý và có thể xóa nội dung thư mục đó ở lần chạy tiếp theo.

Browser smoke dùng CVAT giả lập và binary PCD tổng hợp, cùng UI/API/thuật toán thật; không kết nối hoặc ghi lên CVAT của người dùng. Playwright chỉ là công cụ QA, không cần cho ứng dụng:

```powershell
npm install --prefix results/egoprop-browser playwright --no-audit --no-fund
.venv/Scripts/python.exe tests/serve_local_app_fixture.py
# Trong terminal khác; cần Edge có sẵn:
node tests/browser-smoke.cjs
```

Ảnh kiểm tra được tạo trong `results/egoprop-browser`. Dừng fixture bằng Ctrl+C khi xong. Fixture dùng port 8011 và tạo thư mục scene/state mới dưới `results/egoprop-ui-fixture` mỗi lần khởi động.

## Nghiệm thu trên CVAT thật

1. Ghi phiên bản CVAT từ `/api/server/about` và kiểm tra schema `/api/swagger` của máy đích.
2. Tạo job 3D thử 41 frame, ít nhất hai xe cùng label. Track cần review có keyframe 0, 8, 16, 24, 32, 40. Lưu bản annotation trước khi thử.
3. Đối chiếu manifest/frames.csv, mở scene không có GT, xác nhận 6 keyframe và 35 prediction.
4. Tại sample 21, lấy Copy frame link và kiểm tra tên PCD. Chỉ xác minh link khi tên file khớp.
5. Bật ghi bằng `--allow-write`, áp dụng, kiểm tra readback, so lại track xe khác và 6 shape thủ công (kể cả dimensions, attributes, occlusion).
6. Mở frame, sửa cuboid trong CVAT, Save rồi tải lại BEV. Box phải đổi, timeline giữ sample 21, box mới được bảo vệ.
7. Thử lại bằng extension; thử offset/step, token hết hạn, hai tab sửa đồng thời và bấm áp dụng lặp.

## Giới hạn

- Đã đọc `/api/server/about` và schema `/api/schema/` của CVAT local **2.74.1** để đối chiếu trailing slash, schema track/shape/PATCH và Bearer/Token. Chưa chạy round-trip annotation có xác thực trên job thật; cần quy trình job thử trên đây trước khi dùng dữ liệu thật.
- Một track liên tục/phiên; track có outside bị chặn. Cần ít nhất hai box thủ công. Không có import ZIP.
- Cuboid prediction dùng yaw trong global, theo core hiện hữu; không nội suy đầy đủ roll/pitch. Shape thủ công gốc được giữ nguyên khi ghi.
- Khi nhận thay đổi, confidence cũ được vô hiệu hóa; người dùng chọn thêm keyframe và chạy lại. Chưa tối ưu chỉ tính lại một đoạn.
- Tiến độ cập nhật theo frame khi chấm T15; bước chạy phương pháp C trước đó chưa có callback tiến độ. Sinh box chạy trong background thread; bản prediction chỉ thay sau khi thành công toàn bộ.
- Phát hiện thay đổi bằng snapshot track và annotation version gửi CVAT; khả năng xử lý race tại server phụ thuộc phiên bản CVAT. Không thay thế job hoặc tạo track mới.
- Đã có kiểm thử hành vi popup bằng Chrome API giả lập; vẫn cần kiểm tra Load unpacked trên Chrome/Edge thật.
- Phiên là local, không hỗ trợ nhiều người dùng hoặc nhiều tiến trình dịch vụ chung state-dir. Chỉ chạy trên máy tin cậy.

## Website HTTPS

Theo yêu cầu demo offline của repo, bản bàn giao chạy local. Có thể host các file trong `web/dist` ở root của static HTTPS hosting để dùng trang bắt đầu; workspace/API vẫn nằm trên máy người dùng. Endpoint `/extension.zip` do dịch vụ local tạo. Trên hosting tĩnh, dùng bản ZIP đóng gói riêng hoặc tải từ dịch vụ local. Không đưa session hoặc token lên hosting.

Đóng gói trang bắt đầu và ZIP extension sẵn dùng với static hosting:

```powershell
python scripts/package_web_extension.py
```

Đầu ra: `results/egoprop-release/website/` (đã kèm `extension.zip`) và `results/egoprop-release/egoprop-extension.zip`. Chỉ deploy thư mục `website/`; workspace/API không thuộc gói website tĩnh.

Tài liệu đối chiếu: [CVAT Jobs API](https://docs.cvat.ai/docs/api_sdk/sdk/reference/apis/jobs-api/) và [Chrome Tabs API](https://developer.chrome.com/docs/extensions/reference/api/tabs).

## Chỉnh box trên BEV

Bật chỉnh box để kéo theo XY hoặc nhập vị trí LiDAR, góc quay (độ), dài/rộng/cao (mét). Bấm Lưu chỉnh sửa vào phiên, sau đó Áp dụng vào CVAT và xác nhận để ghi. Bản chỉnh được lưu theo phiên và được bảo vệ trong lần sinh tiếp theo. Confidence cần sinh lại sau chỉnh sửa. Dịch vụ cần --allow-write khi áp dụng.

## Duyệt proposal trong workspace

Mở **Cấu hình** để kết nối và chọn scene. Timeline nằm dưới BEV. Chọn **Fit box** để căn vừa đối tượng hoặc **Follow** để giữ tâm box khi chuyển frame. Inspector có hàng đợi theo thứ tự, theo mức cảnh báo và danh sách cần sửa. Quyết định duyệt lưu trong tab theo phiên và revision. Bấm **Áp dụng vào CVAT** riêng khi muốn ghi.

Khi focus ở BEV, dùng ← / → để chuyển frame, Space để phát/dừng, F để căn box, K để chọn hoặc bỏ keyframe hợp lệ, W tới cảnh báo, Enter để duyệt và tiếp, Ctrl+Z để hoàn tác quyết định trong lượt làm việc. Nút **?** mở trợ giúp.
