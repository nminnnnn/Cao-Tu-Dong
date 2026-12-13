# CuoiLop — EgoProp 3D

> **Propagate cuboids once. Review only what matters.**

Dự án N1-02B xây dựng EgoProp 3D để giảm thao tác lặp lại khi gán nhãn cuboid 3D cho dữ liệu xe tự hành. Người gán nhãn xác nhận keyframe của một track, EgoProp sinh cuboid giữa các mốc dựa trên ego-pose và LiDAR, rồi xếp ưu tiên các frame cần xem lại. Người dùng có thể chỉnh box trên BEV (góc nhìn từ trên xuống) và xác nhận ghi kết quả về CVAT.

## Tổng quan dự án

| Thành phần | Vai trò |
|---|---|
| Website và extension Chrome/Edge | Mở job CVAT, chọn track và dataset, duyệt timeline và chỉnh cuboid trên BEV. |
| Dịch vụ Python | Xác thực với CVAT, kiểm tra ánh xạ frame, điều phối sinh box và lưu phiên xét duyệt. |
| Dữ liệu và thuật toán | Đọc bộ dữ liệu đã chuẩn bị trong danh mục scene. Phương pháp C nội suy tâm XY bằng PCHIP trong hệ global và khớp mẫu khi có LiDAR. T15 v2 xếp ưu tiên xét duyệt. |
| Benchmark và demo | Chấm A / baseline / B / C theo ngân sách keyframe, đối chứng CVAT Track trên một clip và hỗ trợ demo BEV ngoại tuyến. |

Để mở một job trong EgoProp, cần ghép job với dataset có point cloud, timestamp và pose tương ứng. Luồng sinh box trong workspace cần tối thiểu hai keyframe đã lưu của cùng track. Người chuẩn bị dữ liệu đăng ký scene trong danh mục trước khi mở job. [Kiến trúc hệ thống](docs/architecture.md) · [Hướng dẫn dữ liệu](docs/EGOPROP_DEPLOY_CHECKLIST.md)

### Tiến độ ghi nhận đến 13/12/2026

- **T06:** Đã có baseline thủ công cho 4/4 clip, từ **1.214 đến 2.100 giây** mỗi lượt. Ba người tự bấm giờ và quy trình giữa các lượt có khác biệt. [Bàn giao T06](handoffs/T06.md)
- **Benchmark hình học:** Ở gap 4 giây, trên mọi track ô tô của bốn đoạn OpenScene, phương pháp C hiện tại đạt **60,0%** box không cần vẽ hoặc sửa theo ngưỡng strict, so với **29,2%** của baseline nội suy trong hệ LiDAR. Trên riêng track xe `moving-vehicle`, C đạt **30/35** box tự sinh, CVAT Track 2.81.0 chạy offline đạt **4/35**. [Tổng hợp T17](handoffs/T17.md) · [Đối chứng CVAT](handoffs/T22/moving-vehicle-with-cvat.md)
- **T16:** Có **một cặp đo** trên `moving-vehicle`: khoảng **938 giây thủ công** và **794 giây với tool**, lượt tool có tính thời gian tự vẽ keyframe. Hai lượt lần lượt đạt 30/41 và 27/41 frame theo ngưỡng tâm và yaw. Kết quả còn giới hạn ở một người, một clip và chưa tính IoU cho cặp đo này. [Bàn giao T16](handoffs/T16.md)
- **Bàn giao:** Repo có kịch bản demo, nội dung slide, phương án chạy offline và runbook triển khai. Biên bản T18/T19 còn ghi việc thu video và kiểm tra tái tạo trên máy độc lập. [Demo T18](handoffs/T18.md) · [Đóng gói T19](handoffs/T19.md) · [Runbook](docs/DEPLOY_RUNBOOK.md)

Xem [nhật ký tuần](docs/weekly-logs.md) để theo dõi đóng góp của từng thành viên và các thay đổi đã vào `main`.

Để thử EgoProp, mở job CVAT của một scene đã chuẩn bị. Trong Cài đặt, chọn track và bộ dữ liệu tương ứng từ [danh mục scene](configs/datasets.json), rồi mở trên BEV. Với dữ liệu riêng, vào **Cài đặt → Chọn tệp từ máy**, chọn nguồn pose và tải ZIP của một scene (tối đa 512 MiB). Dùng cùng các scan đã nhập vào job CVAT. Sau khi hệ thống ghép frame thành công, chọn track và bấm **Mở dataset trên BEV**.

## Hướng dẫn sử dụng website và extension

### 1. Khởi động EgoProp

Chuẩn bị một job CVAT 3D có một track xe với ít nhất hai cuboid đã lưu ở hai frame khác nhau. Từ thư mục gốc của repo, chạy các lệnh sau trong PowerShell. Nếu đã cài môi trường Python, chỉ cần chạy lệnh cuối.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/serve_egoprop.py --cvat http://localhost:8080 --allow-write
```

Thay địa chỉ CVAT bằng địa chỉ máy chủ chứa job. Cờ `--allow-write` cho phép ghi bản chỉnh sau khi bạn xác nhận. Bỏ cờ này nếu chỉ muốn xem và thử chỉnh trong phiên local.

### 2. Mở job và liên kết dữ liệu

1. Mở **http://127.0.0.1:8000**, bấm **Start** để mở màn hình đăng nhập. Nhập tên tài khoản và mật khẩu CVAT rồi bấm **Đăng nhập**.
2. Nếu dùng extension, vào `chrome://extensions` hoặc `edge://extensions`, bật **Developer mode**, chọn **Load unpacked** và mở thư mục [extension](extension). Trong **Options**, đặt địa chỉ CVAT và dịch vụ EgoProp giống bước trên. Tại tab job CVAT, bấm biểu tượng EgoProp để mở workspace ở frame đang xem.
3. Sau đăng nhập, dán địa chỉ task CVAT (ví dụ `http://localhost:8080/tasks/62`) rồi bấm **Tiếp tục**. Nếu task có nhiều job, chọn job để mở BEV. Bạn cũng có thể dán link job trực tiếp. Trong workspace, chọn track cuboid ở **Cài đặt**.
4. Trong **Cài đặt**, chọn **Bộ dữ liệu** tương ứng với task (ví dụ `moving-vehicle` hoặc `near-stationary-vehicle`) rồi bấm **Mở dataset trên BEV**. EgoProp ghi nhớ bộ dữ liệu theo máy chủ CVAT và task trong trình duyệt này.

Người chuẩn bị dữ liệu khai báo mỗi bộ một lần trong [configs/datasets.json](configs/datasets.json) dưới thư mục `--scene-root`. Mỗi mục gồm đường dẫn tương đối tới manifest, bảng ánh xạ frame của bản xuất CVAT và thư mục gốc LiDAR. Tên PCD trong bảng phải khớp metadata của job. Bản clone mới cần chuẩn bị các tệp dữ liệu tương ứng.

### 3. Workflow xét duyệt và ghi CVAT

1. **Chỉnh sửa box** (tùy chọn). Kéo box theo XY trên BEV hoặc nhập tọa độ, góc và kích thước. Khi thả chuột hoặc xác nhận giá trị hợp lệ, EgoProp lưu trong phiên local. Timeline bên dưới dùng để chọn frame.
2. **Bắt đầu**. Kiểm tra ít nhất hai keyframe trong tab **Track**, rồi bấm **Bắt đầu** trên thanh bước ngay dưới Header. EgoProp sinh box bằng phương pháp C, tính mức ưu tiên QC bằng T15 v2 và mở đề xuất đầu tiên trong hàng đợi.
3. **Xét duyệt**. Kiểm tra các frame trên timeline. Dùng nút **Chỉnh sửa box** ở góc phải để chỉnh trực tiếp trên BEV khi cần.
4. **Áp dụng vào CVAT**. Nút ở thanh trên luôn bấm được. Sau khi sinh box, bấm nút, đối chiếu job, track và số box sẽ xuất rồi xác nhận **Xuất sang CVAT**. Thao tác này xuất toàn bộ kết quả hiện tại kể cả các frame chưa kiểm tra riêng lẻ.

Trình duyệt giữ mã phiên EgoProp bằng cookie HttpOnly tối đa một ngày (khởi động lại dịch vụ cần đăng nhập lại) và lưu link job và track trong cookie để dùng lại khi F5. Mở lại bằng cùng trình duyệt và địa chỉ dịch vụ. Xem thêm [hướng dẫn dữ liệu, đóng gói và kiểm thử](web/README.md).

**Thành viên**

| STT | Họ tên | MSSV | Vai trò |
|---|---|---|---|
| 1 | Nguyễn Hữu Thịnh | 2A202603308 | Dữ liệu và tọa độ |
| 2 | Đào Bình An | 2A202603264 | Nội suy chuyển động và đóng gói code |
| 3 | Nguyễn Nhật Minh | 2A202603210 | CVAT và tích hợp |
| 4 | Nguyễn Minh Triết | 2A202603279 | Đánh giá và metric |
| 5 | Đinh Hữu Thái An | 2A202603283 | User test và demo |

## Giá trị sản phẩm

Trên nhánh thử nghiệm này, tải một ZIP trong `bev/test-t15-v2/`, giải nén và mở `bev.html` trong trình duyệt. Chọn C ở mục cảnh báo để xem kết quả PCHIP + mẫu LiDAR với T15 v2. Mỗi ZIP chứa viewer và dữ liệu của một scene, chạy được ngoại tuyến. File `review.csv` cùng thư mục đối chiếu cảnh báo vàng/đỏ với hai ngưỡng đánh giá GT trên các frame nội suy. ZIP dùng để import annotation vào CVAT nằm riêng ở `results/openscene-pchip-template/<scene>/cvat/C/pred_c.zip`.

Trong phiên bản hiện tại, phương pháp C nội suy tâm XY bằng PCHIP theo timestamp trong hệ global. Nó dùng điểm LiDAR trong hai box keyframe liền kề làm mẫu và dịch tâm trong mặt phẳng ngang để khớp với lần quét hiện tại (bước 0,2 m, tối đa ±3 m theo mỗi trục của xe). Z vẫn nội suy tuyến tính, yaw theo cung ngắn nhất, kích thước theo keyframe đầu. Khi manifest chỉ có pose và timestamp, C trả về box PCHIP; khi manifest khai báo file LiDAR, các file đó phải đọc được. Truyền `--data` cho `scripts/run_propagation.py` để chỉ thư mục gốc của các lần quét. GT trung gian chỉ dùng để đánh giá.

Các số liệu lịch sử của C trước thay đổi này dùng nội suy tuyến tính. Các run mới ghi biến thể C vào `meta.json`. Viewer dựng từ run mới tính lại T15 cho box C. Trên máy demo, BEV chính ở `bev/<clip>/bev.html`, bộ xuất mới ở `results/openscene-pchip-template/<clip>/`, và các bản đối chiếu ở `bev/comparison/`.

CVAT là nền tảng annotation tổng quát, nhưng workflow 3D vẫn có thể yêu cầu chỉnh cuboid lặp lại qua nhiều frame. EgoProp 3D không cố thay thế CVAT hay annotator. Mục tiêu là chuyển workflow từ:

```text
chỉnh cuboid ở từng frame
```

sang:

```text
đặt keyframe → propagate → review frame rủi ro → export
```

Giá trị cần chứng minh bằng số liệu là: giảm thời gian annotation, giảm số frame phải sửa và vẫn giữ chất lượng cuboid trong ngưỡng chấp nhận được.

## MVP trong hai tuần

### Bắt buộc

- Đọc 3–5 sequence nuScenes mini đã cố định, mỗi đoạn khoảng 20 giây/40 sample để đánh giá keyframe thưa.
- Chạy bộ chấm trên nhiều vật thể và nhiều scene bằng nhãn chuẩn, không chỉ một vật/scene.
- Đọc LiDAR timestamp, ego-pose, calibration và annotation bằng `nuscenes-devkit` làm chuẩn đối chiếu.
- Propagate cuboid vật đứng yên bằng ego-pose.
- Nội suy center/yaw giữa hai keyframe cho vật di chuyển.
- Giữ object ID và kích thước trong MVP.
- Export kết quả để review trong CVAT.
- So sánh manual, copy-box, interpolation không bù ego, ego-pose và ego-pose + interpolation.
- Đo 3D IoU, center error, yaw error, số frame sửa và thời gian.
- Gán mức tin cậy (xanh/vàng/đỏ) cho từng box và cảnh báo box ma khi điểm LiDAR trong box thấp, vật bị che hoặc biến mất — hoàn thành trong 07–09/12.

### Stretch goal — chỉ làm sau khi core MVP ổn định

Review queue, multi-object propagation, automatic keyframe suggestion và tích hợp trực tiếp vào CVAT UI/API.

## Chỉnh sửa theo rà soát của mentor (02/12)

- **Mở rộng khoảng sample:** mỗi scene cần khoảng 20 s (40 sample, 2 Hz) để chạy đủ keyframe budget 0,5/1/2/4/8 s; các khoảng 6–7 sample hiện tại không đủ. Thịnh cập nhật `data/README.md` và kiểm chứng lại `sample_token` đầu/cuối bằng devkit.
- **Độ dày số liệu:** bộ chấm chạy trên nhiều vật thể và nhiều scene bằng nhãn chuẩn, không chỉ 5 vật; tỉ lệ vật đứng yên (số mở đầu, cùng ước lượng ~1.400 box cho 20 s) là đầu ra của task T20.
- **Mức tin cậy và box ma chuyển vào MVP bắt buộc** (xong 07–09/12) vì đây là phần tạo khác biệt; T15 hoàn thành trước hạn.
- **Bỏ hẳn ID continuity** (metric luôn bằng 0 do propagate giữ ID theo thiết kế); thay bằng số box ma và độ lệch frame xuất hiện/biến mất.
- **T07 dời lên 02–03/12:** bộ chấm tự động bằng nhãn chuẩn phải chạy được từ ngày đầu.
- **Dùng `nuscenes-devkit` làm chuẩn đối chiếu** cho loader và test tọa độ (T02, T03); test xe đỗ dung sai tâm cỡ vài chục cm.
- **Ngưỡng chấm (T04):** tâm ≤ 0,3 m; yaw ≤ 5°; IoU 3D ≥ 0,7 (ô tô), ≥ 0,5 (người đi bộ, xe hai bánh) — kèm một mức ngưỡng lỏng hơn; ghi vào `docs/evaluation.md`.
- Mọi thay đổi gửi dưới dạng PR để Thịnh duyệt.


### Không làm trong MVP

Không huấn luyện detector/tracker mới, không xây lại toàn bộ CVAT, không triển khai production cloud và không cam kết tự động chính xác trong mọi trường hợp occlusion hoặc object chuyển động phức tạp.

## Pipeline

```text
1. Chọn sequence và đồng bộ LiDAR / timestamp / pose / calibration
2. Chọn keyframe và xác nhận cuboid ban đầu
3. Chuẩn hóa coordinate convention, ID, dimensions và yaw
4. Propagate vật đứng yên bằng ego-pose
5. Nội suy center/yaw cho vật di chuyển giữa các keyframe
6. Sinh review flag cho frame có rủi ro
7. Export sang format tương thích CVAT
8. Người dùng review, sửa keyframe hoặc frame bị flag
9. Đánh giá quality, thời gian và chi phí
```

## Lộ trình và phân công

Lịch dự án: **02/12/2026–13/12/2026**.

| ID | Giai đoạn | Công việc | Chính | Hỗ trợ | Hạn | Sản phẩm/tiêu chí hoàn thành |
|---|---|---|---|---|---|---|
| T01 | Nền tảng | Chọn 3–5 sequence, mở rộng mỗi đoạn lên khoảng 20 s/40 sample, ghi rõ scene type | Thịnh | Thái An | 02/12 | `data/README.md`; có scene đứng yên, di chuyển, rẽ/occlusion và đủ khoảng 0,5/1/2/4/8 s |
| T02 | Nền tảng | Loader LiDAR, timestamp, pose, calibration, annotation; dùng `nuscenes-devkit` làm chuẩn đối chiếu | Thịnh | Bình An | 03/12 | Một command in được số frame/object và kiểm tra sample token |
| T03 | Nền tảng | Chốt coordinate convention và chiều transform; đối chiếu bằng `nuscenes-devkit` | Thịnh | Bình An | 03/12 | `docs/coordinate_convention.md` + test thuận/nghịch |
| T04 | Nền tảng | Chốt metric, threshold, success criteria theo đề xuất mentor | Triết | Cả nhóm | 03/12 | `docs/evaluation.md`; ngưỡng chặt và một mức lỏng hơn |
| T05 | Nền tảng | Test import/edit/export một cuboid trên CVAT; nếu không đạt thì kích hoạt fallback BEV | Nhật Minh | Thịnh | 02–03/12 | File mẫu đúng pose, dimensions và ID hoặc quyết định fallback rõ ràng |
| T06 | Nền tảng | Manual baseline: bấm giờ và đếm frame sửa | Thái An | Triết | 04/12 | `results/manual_baseline.csv` |
| T07 | Nền tảng | Copy-box baseline và evaluation runner; viết bộ chấm tự động bằng nhãn chuẩn từ ngày đầu | Triết | Thịnh | 02–03/12 | Baseline A chạy lại được trên nhiều scene/vật thể |
| T08 | Nền tảng | Ego-pose propagation và test vật đứng yên | Thịnh | Bình An | 05/12 | Pass test đi thẳng và quay 90° |
| T09 | Nội suy | Nội suy center/yaw giữa hai keyframe | Bình An | Thịnh | 07/12 | Xử lý đúng wrap-around ±180° |
| T10 | Nội suy | Chạy nhiều sequence, log lỗi tọa độ | Thịnh | Bình An | 08/12 | `results/propagation_log.csv` |
| T11 | Nội suy | 3D IoU, center/yaw error, correction rate, dimension consistency, ghost-box và lệch frame xuất hiện/biến mất | Triết| Bình An | 08/12 | Báo cáo tách vật đứng yên/di chuyển; không dùng ID continuity |
| T12 | Nội suy | Adapter export cuboid sang CVAT | Nhật Minh | Thịnh | 08/12 | Output review được trong CVAT |
| T13 | Tích hợp | Keyframe → propagate → export → review → sửa → export | Nhật Minh | Cả nhóm | 10/12 | Một sequence chạy end-to-end |
| T14 | Tích hợp | Quy tắc thêm keyframe khi xe rẽ/đổi tốc độ | Bình An | Triết | 10/12 | `docs/keyframe_policy.md` |
| T15 | Tích hợp | Mức tin cậy xanh/vàng/đỏ, flag ít điểm LiDAR, box ma và chuyển động bất thường | Triết | Nhật Minh | 07–09/12 | MVP bắt buộc; flag chỉ ưu tiên review, không tự xóa label |
| T20 | Nền tảng | Đếm tỉ lệ vật đứng yên và chạy bộ chấm trên nhiều vật thể/nhiều scene bằng nhãn chuẩn | Triết | Thịnh | 03–04/12 | Số mở đầu và bảng dữ liệu đủ dày cho keyframe curve |
| T21a | Demo | Dựng khung BEV canvas offline cho một scene, có timeline theo track | Nhật Minh | Thái An | 02–03/12 | Mở được một scene dưới 3 giây; có khung confidence strip |
| T21b | Demo | Bật/tắt A/B/C/GT, confidence, kéo thả sửa box và fallback offline | Nhật Minh | Thái An | 04–06/12 | Demo tương tác hoàn chỉnh, không cần mạng |
| T22 | Benchmark | Đường cong keyframe budget 0,5/1/2/4/8 s | Minh Triết | Bình An | 06/12 | Bảng/biểu đồ cho từng method, tách stationary/moving |
| T16 | Demo | User test manual vs tool | Thái An | Triết | 11/12 | `results/user_test.csv` |
| T17 | Demo | Tổng hợp kết quả, failure analysis, business impact | Triết | Cả nhóm | 12/12 | Charts + business summary có nguồn số liệu |
| T18 | Demo | Slide, video demo, fallback offline | Thái An | Nhật Minh | 13/12 | Demo không cần internet |
| T19 | Demo | Đóng gói code, README, requirements, reproduce check | Bình An | Thịnh | 13/12 | Teammate khác chạy được theo README |

### Milestone

- **M1 — 03/12:** Data contract frozen: timestamp, frame convention, transform direction.
- **M2 — 05/12:** Manual, copy-box và ego-pose baseline chạy được.
- **M3 — 08/12:** Interpolation và metrics chạy trên nhiều sequence.
- **M4 — 10/12:** End-to-end review/import/export chạy được.
- **M5 — 12/12:** Có benchmark, failure analysis và business impact.
- **M6 — 13/12:** Demo offline, video backup, slide và README hoàn tất.

## Phân chia job theo hướng mentor mới

Mục tiêu chung: **“Vẽ một lần, duyệt theo ngoại lệ”**. Mỗi phần phải ghép được vào cùng một JSON contract, dùng cùng sequence/object ID/keyframe và ghi rõ số liệu là `measured`, `assumed` hay `projected`.

| Owner | Phạm vi chính | Deliverable bắt buộc | Phối hợp |
|---|---|---|---|
| **Thịnh — Dữ liệu & tọa độ** | Chốt frame convention; loader nuScenes; kiểm tra timestamp, calibration, ego-pose; test xe đỗ và round-trip transform | `docs/coordinate_convention.md`; `src/propagation/geometry.py`; loader đọc được 5 scene trong `data/README.md`; test identity/inverse/đi thẳng/quay 90°; log điểm trong box | Bình An thống nhất schema và phép biến đổi; Triết dùng output để chấm |
| **Bình An — Propagation & interpolation** | Làm A copy-box, baseline nội suy không bù ego, B ego-pose, C ego-pose + interpolation; khóa dimensions theo track; cập nhật cả track khi sửa keyframe | `src/propagation/`; test yaw wrap ±180°, endpoint, moving/stationary; bảng so sánh A/B/C/baseline; xử lý gaps 0.5/1/2/4/8 s | Thịnh chốt tọa độ; Triết chốt input/output metric |
| **Nhật Minh — CVAT & BEV demo** | Thử import/edit/export một cuboid trước (02–03/12); dựng BEV canvas offline và timeline từ ngày đầu; sau đó thêm confidence strip, bật/tắt A/B/C/GT và kéo thả sửa box | `src/cvat/`; `demo/` hoặc `scripts/demo`; fixture round-trip CVAT hoặc fallback JSON; khung demo mở dưới 3 giây từ 02–03/12 | Thịnh cung cấp scene/point cloud; Bình An cung cấp prediction; Thái An kiểm thử thao tác |
| **Minh Triết — Metrics & benchmark** | Viết bộ chấm tự động từ ngày đầu; primary metric là tỉ lệ box không cần vẽ/sửa; 3D IoU, center/yaw error, dimension consistency, ghost-box; tách stationary/moving | `src/evaluation/`; `docs/evaluation.md`; keyframe-budget curve theo 0.5/1/2/4/8 s; bảng A/B/C/baseline; không dùng ID continuity làm metric chính | Thịnh cung cấp GT; Bình An cung cấp các method; số liệu phải có file kết quả |
| **Thái An — User test & demo story** | Thiết kế protocol manual vs tool; đo chéo thời gian/thao tác; chọn 3 cảnh demo xe đỗ/xe chạy/khúc cua; chuẩn bị slide, video fallback và thông điệp sản phẩm | `results/manual_baseline.csv`, `results/user_test.csv`; kịch bản demo dưới 3 phút; bảng vẽ tay/sửa/máy đề xuất; slide roadmap 4 giai đoạn | Minh phụ trách UI; Triết cung cấp số liệu; cả nhóm rehearsal |

Các tài liệu triển khai T06/T16/T18 hiện nằm ở [protocol đo người dùng](docs/human_test_protocol.md), [kịch bản demo](docs/demo_story.md), [slide source](docs/demo_slides.md), [fallback video/screenshot](docs/demo_video_fallback.md) và các handoff [T06](handoffs/T06.md), [T16](handoffs/T16.md), [T18](handoffs/T18.md). CSV đang ở trạng thái `planned/blocked` cho tới khi có quan sát người dùng và evidence thật; chạy `scripts/validate_human_results.py` trước khi chuyển sang `measured`.

### Quy tắc ghép việc hằng ngày

1. **Một JSON contract dùng chung ngay từ ngày đầu:** `object_id`, `frame_id`, `timestamp`, center, dimensions, yaw, coordinate frame, source, lifecycle, point count và confidence/review flag khi có.
2. **Mọi method chạy trên cùng input:** cùng scene, object ID, frame range và keyframe; không đổi threshold sau khi xem kết quả mà không ghi lại.
3. **Đánh giá theo hai nhóm:** luôn tách vật đứng yên và vật di chuyển; thêm cảnh báo box ma khi point count thấp hoặc vật biến mất/occlusion.
4. **CVAT phải được kiểm chứng sớm:** nếu import/edit/export không qua fixture thì chốt fallback BEV, không dồn rủi ro tới cuối dự án.
5. **Mỗi ngày ghép một lát cắt dọc:** loader → propagation → evaluation → export/demo; không chờ từng module hoàn thiện riêng.
6. **Mốc đóng băng:** cuối 11/12 chỉ sửa lỗi; không thêm feature mới. Point-cloud refinement là giai đoạn 3, detector/keyframe suggestion là giai đoạn 4 sau pilot.

### Roadmap kỹ thuật 4 giai đoạn

1. **Hình học:** ego-pose đúng, dimensions khóa theo track, stationary object chỉ vẽ một lần.
2. **Chuyển động:** interpolation, constant-velocity extrapolation, mô hình rẽ khi đủ dữ liệu.
3. **Bám điểm:** tinh chỉnh center/yaw/ground height theo point cloud để chịu ego-pose nhiễu.
4. **Model:** detector 3D pretrained và gợi ý nơi cần thêm keyframe sau pilot.

Mỗi owner gửi cuối ngày: `Done`, `Evidence`, `Blocked`, `Next`. Không commit raw data, credential, video lớn hoặc số liệu benchmark không có file chứng minh.

---

## Technical contract

Transformation vật đứng yên phải đi theo chuỗi:

```text
LiDAR(t) → ego(t) → global → ego(t+1) → LiDAR(t+1)
```

Tên hàm phải thể hiện frame nguồn/đích. Ví dụ:

```python
p_global = T_global_ego @ T_ego_lidar @ p_lidar
p_lidar_next = T_lidar_ego_next @ T_ego_global_next @ p_global
```

Phải xác nhận chiều matrix theo convention của nuScenes và library đang dùng; không đoán chiều từ tên biến. Cuboid tối thiểu gồm `object_id`, `frame_id`, `timestamp`, center, dimensions, yaw, `coordinate_frame` và `source`.

## Evaluation

Dùng cùng sequence, object ID, frame range và keyframe ban đầu cho mọi method.

| Method | Ý nghĩa |
|---|---|
| A — Copy box | Copy cuboid trước đó, không bù chuyển động |
| Baseline — Interpolation không bù ego | Đối chứng nội bộ nội suy trong hệ cảm biến |
| B — Ego-pose | Bù chuyển động của ego-vehicle |
| C — Ego-pose + interpolation | Bù ego-pose và nội suy object motion |
| CVAT Track | Đối chứng bổ sung dùng nội suy cuboid 3D của backend CVAT 2.81.0 trên clip moving-vehicle |
| Manual | Quy trình gán nhãn thủ công để đo thời gian và thao tác theo T06/T16 |

Primary metric là tỉ lệ box không phải vẽ và không phải sửa. Báo cáo phụ gồm 3D IoU, center error, yaw error, dimension consistency, ghost-box count và độ lệch frame xuất hiện/biến mất; luôn tách stationary/moving. Keyframe budget chạy ở 0,5/1/2/4/8 giây. Ngưỡng đề xuất: center ≤ 0,3 m, yaw ≤ 5°, IoU 3D ≥ 0,7 cho ô tô và ≥ 0,5 cho pedestrian/bike; phải báo thêm một mức lỏng hơn và ghi rõ các ngưỡng này là giả định cho tới khi đo.


## Cấu trúc repo

```text
CuoiLop/
├── README.md
├── RULES.md
├── configs/              # Cấu hình sequence và thí nghiệm
├── data/                 # Dataset local; không commit raw data
├── docs/                 # Coordinate, evaluation, keyframe policy
├── results/              # Kết quả local; không commit output lớn
├── scripts/              # Entry points chạy pipeline
├── src/
│   ├── propagation/      # Copy box, ego-pose, interpolation
│   ├── cvat/             # Import/export adapter
│   └── evaluation/       # Metrics và benchmark
└── tests/                # Geometry, interpolation, integration tests
```

## Chạy và demo

### Chạy phần propagation và interpolation của Bình An

Yêu cầu Python 3.12. Từ gốc repo, trong PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/run_propagation.py --manifest handoffs/T09/example/manifest.json --keyframes handoffs/T09/example/keyframe_boxes.json --gt handoffs/T09/example/gt.json --out results/binhan-example
```

Ví dụ đi kèm là dữ liệu **tổng hợp**, gồm hai vật thể trên 41 frame/20 giây, không phải số đo nuScenes. Đầu ra `fixed/pred_A.json`, `pred_baseline.json`, `pred_B.json`, `pred_C.json` cùng `summary.csv` và `meta.json`. Mỗi lần chạy chọn thư mục output mới để giữ prediction hoặc kết quả đã sửa.

Chạy đủ khoảng keyframe 0.5/1/2/4/8 giây:

```powershell
.\.venv\Scripts\python.exe scripts/run_propagation.py --manifest handoffs/T09/example/manifest.json --gt handoffs/T09/example/gt.json --benchmark --out results/binhan-budget
```

Với dữ liệu thật, lấy `manifest.json` và `scene_gt.json` từ [T02](handoffs/T02.md), thay hai đường dẫn tương ứng trong lệnh benchmark. Chế độ chạy cố định nhận `--keyframes` là **danh sách cuboid đầy đủ**, khác với `keyframes.json` chỉ chứa ID của script Thịnh. GT là tùy chọn trong chế độ cố định; các phương pháp không nhận GT ngoài keyframe.

`src/propagation/methods.py` cung cấp `propagate_tracks(keyframes, frames, method)` và adapter `evaluation_methods(frames)` cho bộ chấm hiện có. Nội suy dùng timestamp thực, khóa dimensions theo keyframe đầu và chỉ chạy trong khoảng hai keyframe biên. Thêm/sửa keyframe rồi gọi lại hàm để tính lại track. Xem [bàn giao T09](handoffs/T09.md) và [policy T14](docs/keyframe_policy.md) trước khi tích hợp.

Đã nối output A/baseline/B/C nhiều keyframe với BEV và file export CVAT cho demo 41 frame bằng `scripts/run_track_demo.py`. Xem [bàn giao 41 frame](docs/track41_handoff.md) để chạy một lệnh và nhận viewer/ZIP; bộ ZIP mới chưa được xác nhận import/re-export trong CVAT. Confidence và UI chỉnh cuboid chưa có. File prediction toàn bộ ở hệ global.

Đã bổ sung [kiểm chứng nuScenes thật](docs/nuscenes_verification.md) trên 5 scene, 201 sample và 11.869 box GT. Chạy lại bằng `scripts/verify_nuscenes.py`; báo cáo nêu kết quả theo gap, stationary/moving, kiểm tra devkit và các giới hạn. Đây là tỷ lệ đạt ngưỡng hình học, chưa phải thời gian tiết kiệm đo bằng user test.

### Đối chiếu IoU với nuScenes devkit

Đã kiểm tra lấy mẫu **8.000 cặp prediction–GT trên 5 scene**, dùng `nuscenes-devkit==1.2.0`:

| Phép đối chiếu | Sai lệch tuyệt đối lớn nhất |
|---|---:|
| IoU sau khi căn tâm/hướng so với `scale_iou` của devkit | 0 |
| IoU giữ nguyên tâm/yaw so với đỉnh box devkit + Shapely | ≈ 1,963 × 10⁻⁸ |

Tất cả đạt dung sai số học `1e-7`; **65 test Python đã qua**. `scale_iou` chỉ so kích thước khi giả định box cùng tâm/hướng, nên không thay thế IoU hình học của repo. Phép kiểm có pose dùng `Box.corners()`/`bottom_corners()` của devkit kết hợp Shapely, trong phạm vi cuboid chỉ có yaw; chưa kiểm chứng roll/pitch. Metric và ngưỡng strict/loose được giữ nguyên.

Sau khi tái tạo run đầu vào theo [kiểm chứng nuScenes](docs/nuscenes_verification.md), chạy:

```powershell
.\.venv\Scripts\python.exe scripts/verify_iou_devkit.py --verification-run results/binhan-nuscenes-20261203-v2 --out results/binhan-iou-devkit-20261203
```

Chọn tên output mới nếu thư mục đã tồn tại. Kết quả gồm `pairs.csv`, `summary.csv`, `report.json`. Xem [báo cáo và giới hạn phép kiểm](docs/iou_devkit_verification.md), [bảng tổng hợp bàn giao](handoffs/T09/iou-devkit/summary.csv).

### Dựng BEV từ run T02

Sau khi tái tạo dữ liệu theo [T02](handoffs/T02.md), chạy lệnh dưới đây từ gốc repo để đóng gói sáu sample gồm point cloud, GT và prediction A/B thành một file HTML offline.

```powershell
.\.venv\Scripts\python.exe scripts/build_bev.py --data data/nuscenes --run results/t01-scene-0655
```

Mở `results/t01-scene-0655/bev.html` bằng trình duyệt. [Bàn giao demo BEV](handoffs/T13.md) mô tả cách kiểm tra các lớp và phạm vi đã chạy.

Demo nên dưới 3 phút: chạy copy-box để cho thấy drift, chạy ego-pose cho object đứng yên, chạy interpolation cho object di chuyển, mở output trong CVAT, rồi hiển thị time saved và edited frames. Luôn có video/screenshot fallback và chạy được offline.

## Business case

```text
saved_hours = objects × frames × seconds_saved_per_frame / 3600
labor_value_saved = saved_hours × annotation_cost_per_hour
```

Mọi con số phải ghi rõ là `measured`, `assumed` hoặc `projected`. Thông điệp chính:

> EgoProp 3D giữ con người trong vòng lặp ở frame khó, nhưng loại bỏ chỉnh sửa lặp lại ở frame dễ — biến annotation từ workflow per-frame thành workflow keyframe-and-review.

## Quy tắc làm việc

Các quy tắc chi tiết về code, Git, dữ liệu, thử nghiệm, AI/vibe coding, review và definition of done nằm ở [`RULES.md`](RULES.md).
