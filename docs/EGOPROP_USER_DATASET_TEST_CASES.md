# EgoProp — Bộ test case nghiệm thu người dùng tự nhập dataset

> **Luồng hiện tại:** mở job CVAT tương ứng → Cài đặt → chọn track và bộ dữ liệu có sẵn → Mở dataset trên BEV. Các mục tải ZIP trong tài liệu này ghi lại luồng thử nghiệm trước đây. Xem [hướng dẫn sử dụng hiện tại](../README.md#2-mở-job-và-liên-kết-dữ-liệu).

**Đối tượng:** tester đóng vai người lần đầu dùng EgoProp, có dữ liệu LiDAR riêng. **Đích nghiệm thu:** tự đưa một scene từ máy cá nhân vào đúng job CVAT, chọn đúng một track, sinh và chỉnh box, rồi thấy bản sửa sau khi tải lại CVAT. Các ca dưới đây là kịch bản cần chạy; kết quả của một benchmark hoặc unit test không thay cho kết quả thao tác tay.

## Cách tổ chức lần chạy

- Ghi URL EgoProp/CVAT, phiên bản backend/frontend hoặc commit, trình duyệt, ngày giờ, người thử, chế độ ghi, tài khoản thử theo bí danh, ID task/job/track. Tài liệu đối chiếu với checkout `6ddba3a`. Web được deploy có thể khác checkout.
- Dùng task QA có quyền sửa, tách khỏi job benchmark. Export annotation trước mỗi loạt có thao tác ghi. Mỗi ca cần trạng thái sạch dùng một job thử riêng hoặc bản sao có đúng các keyframe ban đầu. Không chạy tiếp ca “chỉ hai K” trên track đã được xuất 12 shape.
- **A** là tài khoản có quyền tạo/sửa job QA; **B** là người dùng độc lập; tài khoản **R** chỉ đọc. Các ca phân quyền cần môi trường public hoặc local chạy chế độ nhiều tài khoản (`--shared`). Một tester có thể chạy phần lớn các ca dữ liệu với A.
- **P0** là luồng chính, tính đúng dữ liệu hoặc quyền ghi; **P1** là hồi quy thường gặp; **P2** cần tài nguyên/môi trường chuyên biệt. Để chạy nhanh: AUTH-01 → JOB-01 → IMP-01 → BEV-01 → BEV-05 → BEV-06 → IMP-04/07/08. Dùng bản sao riêng cho các ca thay đổi annotation.
- Ghi **PASS** sau khi quan sát đủ kết quả; **FAIL** nếu có sai lệch; **BLOCKED** khi thiếu fixture, quyền hoặc môi trường; **NOT RUN** khi chưa thử. Nếu lối vào tính năng thuộc phạm vi release nhưng biến mất, ghi FAIL cho bước đó và BLOCKED cho các ca phụ thuộc. Một ca âm PASS khi hệ thống từ chối đúng đầu vào và cho phép phục hồi.
- Lưu ảnh timeline, kết quả ghép và trước/sau thao tác ghi theo ID ca. Khi gặp lỗi, ghi bước đầu tiên sai, tên file, thông báo nguyên văn và mã yêu cầu nếu có. Che thông tin đăng nhập.

## Dữ liệu thử và thiết lập

| Ký hiệu | Tệp/nguồn | Mục đích |
|---|---|---|
| 01 | `01-cvat-pcd-only.zip` | 12 scan LiDAR. Tạo job CVAT; đồng thời kiểm tra thiếu pose ở EgoProp. |
| 02 | `02-egoprop-csv.zip` | Cùng 12 scan + poses.csv hợp lệ. |
| 03 | `03-egoprop-nuscenes.zip` | Cùng đoạn nuScenes mini scene-0061, metadata gốc và scan .pcd.bin. |
| 04 | `04-custom-layout.zip` | Có scan và pose dạng navigation/trajectory.json; đối chứng cho dữ liệu cần chuyển đổi. |
| 05 | `05-missing-scan.zip` | Mất PCD của bản ghi 7. |
| 06 | `06-invalid-pose.zip` | Quaternion bằng 0 ở dòng CSV 6. |
| 07 | `07-job-name-mismatch.zip` | Tên scan và CSV khớp nội bộ nhưng khác job J12. |
| 08 | `08-duplicate-time.zip` | Hai scan có cùng timestamp. |
| F | `2025-06-11-12-27-55_20.zip` ở gốc workspace thử | Clip FZI-AURA có samples.jsonl, calibration.json và 40 PCD top_left; chỉ lấy các scan có file thực tế. |
| O | Fixture OpenScene do người phụ trách dữ liệu chuẩn bị | ZIP một scene, ở gốc có openscene.json dạng danh sách và binary PCD tại lidar_path tương ứng. Mỗi bản ghi có token, timestamp (µs), points_frame và ma trận ego2global hoặc lidar2global đúng với hệ chứa điểm. Khi dựng job dùng cùng các PCD, tên và thứ tự. |

Gói 01–08 nằm trong `test-data/user-upload-nuscenes-0061/` trên máy chuẩn bị QA. Thư mục test-data được Git bỏ qua; khi bàn giao cho tester, cung cấp các ZIP riêng. Các bản sao sửa lỗi phải có tên riêng và giữ bố cục bên trong. Với CSV, đặt **poses.csv ở gốc ZIP**, đường dẫn scan tương đối, thời gian µs, vị trí mét, quaternion theo w,x,y,z. [Mẫu CSV](examples/poses.csv) · [Checklist triển khai](EGOPROP_DEPLOY_CHECKLIST.md)

### Thiết lập J12 — job chuẩn và track đối chứng

1. Trong CVAT, tạo task 3D thử nghiệm có label `car`, tải **01**. Chọn thứ tự file theo tên, không xáo trộn; để một job bao phủ 12 frame. Ghi ID và link job.
2. Mở job, xác nhận các frame **0–11**, chọn xe nhìn được từ 0 đến 11. Vẽ cuboid ở chế độ **Track**, chỉnh cùng đối tượng tại frame 11, lưu CVAT. Kiểm tra vẫn là cùng một track ID.
3. Để test bảo vệ track khác, thêm một track đối chứng trên job riêng dùng cho BEV-07. Ghi tọa độ hoặc export annotation đầu vào. Các ca khác chọn đúng track mục tiêu.
4. Khi test lỗi import, dùng lại job mà không ghi ngược. Khi cần đối chiếu nhiều định dạng, giữ nguyên annotation và cùng một frame trong các lượt so sánh.

### Quy trình U — upload với job đã có

1. Đăng nhập → dán link job → mở **Cài đặt → Scene & track**. Chọn đúng nguồn metadata và ZIP nêu trong từng ca.
2. Bấm **Tải lên và kiểm tra** một lần. Ghi số scan/frame khớp, tên frame đầu/giữa/cuối hoặc thông báo lỗi. Nếu bị chặn, dừng tại bước lỗi để ghi bằng chứng.
3. Nếu thành công, chọn dataset vừa nhập và đúng track → **Mở dataset trên BEV**. So sánh tên file và hình học với cùng frame trên CVAT.
4. Nút tải gói PCD trước khi có job thuộc luồng **samples.jsonl**. Khi test CSV, nuScenes và OpenScene, bắt đầu từ job đã có. Nếu bản web chỉ có ô dán link và không có luồng chuẩn bị FZI, ghi theo FZI-01; việc bộ đọc backend chạy được không chứng minh người dùng làm được bằng trình duyệt.

## 1. Đăng nhập và chọn job

### AUTH-01 · Đăng nhập lần đầu (P0)

**Chuẩn bị.** Trình duyệt riêng tư, tài khoản A có quyền sửa job J12.

**Thao tác**

1. Mở URL EgoProp → Start.
2. Nhập đúng tài khoản CVAT A và mật khẩu.
3. Bấm Đăng nhập một lần.

**Kết quả mong đợi.** Mở màn chọn task/job. Chỉ mở BEV sau khi chọn job hợp lệ.

### AUTH-02 · Sai mật khẩu rồi thử lại (P1)

**Chuẩn bị.** Dùng tài khoản thử nghiệm.

**Thao tác**

1. Nhập mật khẩu sai một lần.
2. Quan sát thông báo.
3. Sửa thành mật khẩu đúng và gửi lại.

**Kết quả mong đợi.** Lần đầu ở màn login và thấy lỗi; lần hai đến bước chọn job.

### JOB-01 · Dán đúng link job (P0)

**Chuẩn bị.** Đã login A. Sao chép URL của J12 từ CVAT.

**Thao tác**

1. Dán nguyên link → Tiếp tục.
2. Mở Cài đặt và đối chiếu task/job/track với CVAT.

**Kết quả mong đợi.** Đúng job, đúng track có thể chọn. Ghi ID thực tế vào phiếu chạy.

### JOB-02 · Link task chứa nhiều job (P1)

**Chuẩn bị.** Task thử có ít nhất hai job, biết khoảng frame mỗi job.

**Thao tác**

1. Dán link task → Tiếp tục → chọn job thứ hai theo ID và khoảng frame → mở.

**Kết quả mong đợi.** Danh sách cho phân biệt các job. Workspace mở đúng job đã chọn.

### JOB-03 · Link sai hoặc không đủ quyền (P1)

**Chuẩn bị.** A đã login. Chuẩn bị link sai định dạng, link job của máy chủ khác, job A không được cấp quyền.

**Thao tác**

1. Thử từng link tại màn chọn job.
2. Sau mỗi lần ghi thông báo, rồi thử lại link J12 hợp lệ.

**Kết quả mong đợi.** Từng link sai bị chặn; job bị hạn chế không lộ track. Link hợp lệ vẫn dùng được.

### JOB-04 · Job mới chưa vẽ track (P0)

**Chuẩn bị.** Job thử có scan nhưng chưa có annotation.

**Thao tác**

1. Mở job trong EgoProp.
2. Thử chọn track/sinh box.
3. Sang CVAT tạo một cuboid dạng Track tại 0 và 11, lưu; đọc lại job trong EgoProp.

**Kết quả mong đợi.** Khi chưa có track không thể sinh. Sau khi lưu và đọc lại, thấy đúng track vừa tạo.

## 2. Nhập dataset và ghép frame

### IMP-01 · CSV chuẩn (P0)

**Chuẩn bị.** J12, A, gói 02.

**Thao tác**

1. Thực hiện quy trình U bên dưới với chế độ CSV.
2. So tên file ở các frame 0, 6, 11 với CVAT; mở thử cả ba frame.

**Kết quả mong đợi.** Ghép 12/12. Ba frame đều có điểm LiDAR và đúng tên scan của J12.

### IMP-02 · nuScenes gốc trên chính job CSV (P0)

**Chuẩn bị.** J12, gói 03; có kết quả IMP-01.

**Thao tác**

1. Thực hiện U với nuScenes v1.0-mini; đối chiếu frame đầu/giữa/cuối với IMP-01.
2. Dùng cùng track trước khi chỉnh hoặc xuất.

**Kết quả mong đợi.** 12/12; cùng thứ tự scan và cùng vị trí box trên BEV. Không yêu cầu người dùng tạo poses.csv.

### IMP-03 · OpenScene đúng cấu trúc (P1)

**Chuẩn bị.** Chuẩn bị O như phần dữ liệu. Dùng job chứa đúng các PCD trong O.

**Thao tác**

1. Thực hiện U, chọn OpenScene v1.1.
2. Kiểm tra số scan, tên và frame đầu/cuối.

**Kết quả mong đợi.** Số ghép bằng số frame của job; điểm và box đúng hệ tọa độ. Thiếu O thì ghi BLOCKED.

### IMP-04 · Chỉ có PCD (P0)

**Chuẩn bị.** J12, gói 01 đã dùng tạo task CVAT.

**Thao tác**

1. Chọn CSV và upload chính 01 vào EgoProp.
2. Ghi lỗi.
3. Thử lại bằng 02.

**Kết quả mong đợi.** 01 dùng xem điểm trong CVAT nhưng thiếu pose cho EgoProp. 01 bị từ chối; 02 ghép 12/12.

### IMP-05 · Có pose nhưng schema riêng (P0)

**Chuẩn bị.** J12, gói 04.

**Thao tác**

1. Mở ZIP kiểm tra navigation/trajectory.json.
2. Upload 04 ở chế độ CSV; sau đó dùng bản đã chuẩn hóa 02.

**Kết quả mong đợi.** 04 không tạo dataset sẵn sàng theo schema CSV. 02 thành công. Ghi riêng nếu thông báo lỗi khiến người mới không biết cần poses.csv.

### IMP-06 · CSV tham chiếu scan bị thiếu (P0)

**Chuẩn bị.** J12, gói 05.

**Thao tác**

1. Thực hiện U với 05, ghi tên bản ghi/file được báo.
2. Mở lại dataset 02 đã nhập.

**Kết quả mong đợi.** 05 bị chặn ở bản ghi 7. Dataset 02 vẫn mở được.

### IMP-07 · Quaternion bằng 0 (P0)

**Chuẩn bị.** J12, gói 06.

**Thao tác**

1. Upload 06 ở chế độ CSV.
2. Đối chiếu lỗi với dòng 6 trong poses.csv.

**Kết quả mong đợi.** Không mở scene lỗi; thông báo nhận diện lỗi pose/quaternion.

### IMP-08 · Cùng số frame nhưng tên file khác (P0)

**Chuẩn bị.** J12, gói 07.

**Thao tác**

1. Upload 07 ở chế độ CSV.
2. So basename frame 0 trong CVAT với đường dẫn CSV.

**Kết quả mong đợi.** Ghép job bị chặn ở frame 0 dù đủ 12 scan. Không tự ghép theo thứ tự.

### IMP-09 · Timestamp trùng (P1)

**Chuẩn bị.** J12, gói 08.

**Thao tác**

1. Upload 08 ở chế độ CSV.
2. Kiểm tra bản ghi bị báo; upload lại 02.

**Kết quả mong đợi.** 08 bị từ chối do timestamp không tăng. 02 vẫn sử dụng được.

### IMP-10 · Header CSV sai và BOM hợp lệ (P1)

**Chuẩn bị.** Tạo hai bản sao 02: X đổi timestamp_us thành timestamp; Y chỉ lưu CSV UTF-8 có BOM, giữ nguyên dữ liệu.

**Thao tác**

1. Lần lượt upload X và Y ở chế độ CSV.

**Kết quả mong đợi.** X bị chặn do sai header. Y ghép 12/12.

### IMP-11 · Trùng frame ID (P1)

**Chuẩn bị.** Bản sao 02. Đổi frame_id dòng dữ liệu thứ hai thành ID của dòng thứ nhất; giữ nguyên file và timestamp.

**Thao tác**

1. Đóng lại ZIP rồi thực hiện U.

**Kết quả mong đợi.** Báo trùng ID, không mở dataset mới.

### IMP-12 · PCD hỏng hoặc ZIP tải dở (P1)

**Chuẩn bị.** Tạo bản sao 02; thay một PCD bằng file rỗng giữ nguyên tên. Chuẩn bị thêm file .zip rỗng.

**Thao tác**

1. Upload riêng từng bản ở chế độ CSV.
2. Thử gói 02 sau mỗi lỗi.

**Kết quả mong đợi.** Cả hai bản bị chặn, giao diện thoát trạng thái chờ và cho thử lại.

### IMP-13 · Tên scan mơ hồ (P1)

**Chuẩn bị.** Trong bản sao 02, chuyển hai scan vào a/ và b/, đặt cùng basename với scan đầu J12; sửa đúng hai đường dẫn tương ứng trong CSV.

**Thao tác**

1. Upload cho J12.
2. Frame đầu chỉ trùng basename với hai ứng viên.

**Kết quả mong đợi.** Bị chặn do ghép mơ hồ; không tự chọn một file.

### IMP-14 · Job con có offset (P1)

**Chuẩn bị.** Tạo task cùng 12 scan, chia segment 6 frame, overlap 0. Ghi ID job thứ hai.

**Thao tác**

1. Mở job thứ hai, upload 02.
2. Đối chiếu tên scan đầu với frame 6 của task.

**Kết quả mong đợi.** Ghép 6/6 frame trong đoạn 6–11. Không bắt buộc job con có đủ 12 frame.

### IMP-15 · Giới hạn upload (P2)

**Chuẩn bị.** Môi trường QA có đủ đĩa; quản trị cấp ZIP thử lớn hơn 512 MiB.

**Thao tác**

1. Chọn file quá giới hạn rồi gửi nếu UI cho phép; quan sát lỗi.
2. Sau đó upload 02.

**Kết quả mong đợi.** Gói vượt giới hạn bị từ chối. Có thể thử lại và không sinh dataset dùng được từ upload lỗi.

### IMP-16 · Người ngoài tự chuẩn bị CSV từ dữ liệu riêng (P0)

**Chuẩn bị.** Tester mang một clip chưa dùng để phát triển, có binary PCD và pose thật. Ghi nguồn, hệ điểm, đơn vị, thứ tự quaternion và số scan N.

**Thao tác**

1. Chọn một đoạn liên tục.
2. Dùng mẫu CSV để lập một dòng/scan theo thời gian, với đường dẫn trong ZIP.
3. Nếu pose là của thân xe, kết hợp với hiệu chuẩn LiDAR theo đúng chiều.
4. Đặt poses.csv ở gốc, nén và import PCD vào CVAT với đúng tên.
5. Tạo track, tải ZIP vào EgoProp.
6. Xem đầu/giữa/cuối; chạy tới mốc cuối rồi thử sửa một box và ghi lại.

**Kết quả mong đợi.** Ghép N/N nếu job bao phủ cả clip. Người dùng tìm được scan, pose, mapping và tự xác minh box trong CVAT. Nếu thiếu pose/hiệu chuẩn, tester xác định được phần thiếu trước khi sinh. Ghi thời gian, chỗ phải hỏi nhóm và ảnh sau khi tải lại CVAT.

## 3. FZI-AURA và người dùng chưa có job

### FZI-01 · Bắt đầu chỉ với ZIP (P0)

**Chuẩn bị.** Trình duyệt sạch, A, gói F; chưa tạo job cho clip này.

**Thao tác**

1. Đăng nhập; tìm lựa chọn chuẩn bị dataset trước khi có job.
2. Chọn ZIP F → chọn bộ đọc samples.jsonl → tải lên; chọn top_left.

**Kết quả mong đợi.** Xem được 200 mốc metadata và 40 scan có dữ liệu (hoặc xác minh số mốc trong metadata nếu UI chỉ hiện số scan). Ghi chỗ thiếu nếu UI không có lối vào.

### FZI-02 · Từ ZIP gốc đến BEV (P0)

**Chuẩn bị.** FZI-01 thành công.

**Thao tác**

1. Tải gói PCD EgoProp xuất.
2. Import nguyên gói vào task CVAT mới; vẽ cuboid track ở 0 và 39, lưu.
3. Quay lại EgoProp, dán link job, chọn lại dataset F đã nhập và mở BEV.

**Kết quả mong đợi.** Ghép 40/40 theo tên được xuất. Mở frame 0 và 39 đúng đám mây điểm; không phải nhập đường dẫn máy chủ hay upload lại F.

### FZI-03 · Thiếu calibration (P1)

**Chuẩn bị.** Trên bản sao F bỏ calibration.json, giữ samples.jsonl và các PCD đúng vị trí.

**Thao tác**

1. Nhập bản sao ở chế độ metadata gốc.
2. Sau đó chọn lại F hợp lệ.

**Kết quả mong đợi.** Bản thiếu hiệu chuẩn bị từ chối, bản hợp lệ vẫn nhận top_left.

### FZI-04 · Đã có job với tên scan nguồn (P1)

**Chuẩn bị.** Tạo job thử từ đúng 40 PCD top_left của F, giữ tên file nguồn và thứ tự thời gian; đã lưu track.

**Thao tác**

1. Dán link job trước.
2. Gắn F, chọn top_left và xem frame đầu, giữa và cuối.

**Kết quả mong đợi.** 40/40 frame tương ứng; kiểm tra 0, 20, 39 trước khi sinh.

## 4. Keyframe, BEV và ghi sang CVAT

### BEV-01 · Sinh hết đoạn 12 frame (P0)

**Chuẩn bị.** J12 sạch, chỉ hai box thủ công, IMP-01.

**Thao tác**

1. Trên BEV chọn đúng track.
2. Xác nhận K tại 0 và 11; bấm bước 2 Bắt đầu.
3. Đợi tác vụ xong, mở frame 1, 6, 10.

**Kết quả mong đợi.** Có 10 box được sinh trên 1–10. Hai mốc vẫn là box đầu vào. Lưu số box và ảnh timeline.

### BEV-02 · Phân biệt M và K ở mốc cuối (P0)

**Chuẩn bị.** Bản sao job, track có box thủ công ở 0, 5, 11.

**Thao tác**

1. Chọn K ở 0 và 5, bỏ chọn 11 để hiện M.
2. Sinh và kiểm tra phạm vi.
3. Chọn ô 11, nhấn K hoặc tích Frame 11 trong Track.
4. Kiểm tra ký hiệu rồi sinh lại.

**Kết quả mong đợi.** Lần đầu chỉ sinh 1–4. Lần sau 11 là K, sinh cả 6–10 (tổng 9 frame ngoài ba mốc). Box thủ công 11 giữ nguyên hình học.

### BEV-03 · Chọn thiếu keyframe (P1)

**Chuẩn bị.** Bản sao J12 đã mở trên BEV.

**Thao tác**

1. Bỏ chọn mốc 11, chỉ để K tại 0.
2. Thử Bắt đầu.
3. Chọn lại 11 rồi thử lần nữa.

**Kết quả mong đợi.** Một K không tạo tác vụ hợp lệ. Hai K cho sinh.

### BEV-04 · Tải lại box vừa xác nhận ở CVAT (P1)

**Chuẩn bị.** Track mới có K tại 0 và 5; box ở 11 hiện trong CVAT nhờ track kéo dài.

**Thao tác**

1. Trong CVAT chọn đúng track tại 11, bật keyframe nếu đang tắt, Save.
2. Sang EgoProp đến 11, Tải lại frame, chọn frame 11 làm K và sinh.

**Kết quả mong đợi.** Nhận được box 11; chọn K mà không cần di chuyển box; có box sinh ở frame 10.

### BEV-05 · Chỉnh và lưu nháp trước khi xuất (P0)

**Chuẩn bị.** BEV-01, đã lưu bản export trước thử.

**Thao tác**

1. Chọn frame 6, ghi giá trị X hiện tại.
2. Mở Chỉnh sửa box, tăng X khoảng 0,5 m, giữ các trường khác, lưu vào phiên.
3. Mở frame 7 rồi quay về 6.
4. Kiểm tra CVAT trước khi áp dụng.

**Kết quả mong đợi.** BEV giữ giá trị đã sửa sau khi đổi frame. CVAT chưa nhận chỉnh sửa này.

### BEV-06 · Hủy rồi xác nhận ghi (P0)

**Chuẩn bị.** Tiếp BEV-05, A có quyền ghi, chế độ ghi bật.

**Thao tác**

1. Bấm Áp dụng vào CVAT; đối chiếu server/job/track; chọn Hủy và kiểm tra CVAT.
2. Mở lại hộp thoại và xác nhận; tải lại frame 6 trong CVAT.

**Kết quả mong đợi.** Hủy không ghi. Sau xác nhận thành công, box 6 khớp bản sửa trong cùng hệ tọa độ theo độ chính xác hiển thị; job và track đúng.

### BEV-07 · Bảo vệ keyframe và track khác (P0)

**Chuẩn bị.** Job thử có track mục tiêu và track đối chứng. Có export trước khi ghi.

**Thao tác**

1. Chỉ sinh và áp dụng cho track mục tiêu.
2. Export sau ghi; so hình học và frame của các keyframe gốc và toàn bộ track đối chứng.

**Kết quả mong đợi.** Keyframe chưa chủ động sửa và track đối chứng giữ nguyên. Không phát sinh track hoặc shape trùng tại frame đã ghi.

### BEV-08 · Hủy chỉnh sửa (P1)

**Chuẩn bị.** Có box frame 6, ghi lại thông số.

**Thao tác**

1. Sửa thông số nhưng chọn hủy trước khi lưu vào phiên.
2. Đổi frame rồi quay lại.

**Kết quả mong đợi.** Hình học quay về giá trị trước khi sửa. Bản hủy không xuất sang CVAT.

### BEV-09 · Đổi frame không tự phê duyệt (P1)

**Chuẩn bị.** Đã sinh, chưa review; ghi số đề xuất đã duyệt.

**Thao tác**

1. Chọn một frame cảnh báo, phát qua vài frame, tạm dừng rồi quay lại.

**Kết quả mong đợi.** Điểm QC và số đã duyệt không thay đổi chỉ do điều hướng. Màu QC không được diễn giải thành sai số GT.

## 5. Phiên, quyền và phục hồi

### SES-01 · F5 và mở lại draft (P0)

**Chuẩn bị.** A đã lưu chỉnh sửa tại 6 vào phiên, chưa xuất.

**Thao tác**

1. F5, mở lại job/dataset/track và tiếp tục phiên đã lưu nếu được hỏi.
2. Chọn lại frame 6.

**Kết quả mong đợi.** A tìm lại đúng job, track, danh sách K và box đã lưu. Không tự xuất sang CVAT khi F5.

### SES-02 · Tài khoản B không dùng được dataset/draft của A (P0)

**Chuẩn bị.** Môi trường nhiều tài khoản, A và B có job riêng, hai profile trình duyệt.

**Thao tác**

1. A nhập dataset và lưu draft.
2. B mở danh sách của B; thử mở link workspace của A bằng profile B.
3. Sau đó A logout và login B trên cùng profile.

**Kết quả mong đợi.** B không thấy dataset/draft riêng của A hoặc annotation của job B không có quyền. Sau đổi tài khoản không khôi phục nhầm draft A.

### SES-03 · Tài khoản chỉ đọc (P0)

**Chuẩn bị.** Job QA, tài khoản có quyền xem nhưng không có quyền cập nhật annotation; lưu export ban đầu.

**Thao tác**

1. Đăng nhập bằng tài khoản này, mở job; thử thao tác xuất có xác nhận nếu nút cho phép.
2. A đọc lại CVAT.

**Kết quả mong đợi.** Không ghi được, không báo thành công giả. Annotation trước/sau của job giống nhau.

### SES-04 · Xung đột chỉnh sửa ngoài EgoProp (P0)

**Chuẩn bị.** Job QA riêng; A đã sinh. Có tab CVAT thứ hai.

**Thao tác**

1. Trong CVAT sửa box cùng track và Save.
2. Trở về bản EgoProp cũ, thử áp dụng; đọc lại hình học ở frame vừa sửa.

**Kết quả mong đợi.** Ứng dụng phát hiện bản CVAT đã thay đổi hoặc yêu cầu đồng bộ. Bản sửa bên CVAT không bị âm thầm ghi đè.

### SES-05 · Bấm hai lần và mất phản hồi (P1)

**Chuẩn bị.** Job QA riêng; browser DevTools có Network throttling.

**Thao tác**

1. Bật mạng chậm; bấm nhanh Bắt đầu hai lần.
2. Khi hoàn tất, mở xác nhận xuất; thử bấm xác nhận hai lần.
3. Nếu có môi trường điều khiển mạng, ngắt phản hồi sau khi server nhận yêu cầu rồi khôi phục và thử xác minh.

**Kết quả mong đợi.** Một lần sinh logic và một kết quả ghi. Sau mất phản hồi phải xác minh trạng thái trước khi ghi lại. Đối chiếu số shape trong export CVAT; trường hợp chưa tạo được mất phản hồi ghi BLOCKED cho lần thử đó.

### SES-06 · Đăng xuất và quay lại bằng Back (P1)

**Chuẩn bị.** A đã mở được workspace.

**Thao tác**

1. Đăng xuất trong Cài đặt.
2. Bấm Back, F5 và thử mở lại job bằng URL cũ.

**Kết quả mong đợi.** Thao tác cần phiên yêu cầu đăng nhập lại. Người tiếp theo không thể ghi bằng phiên đã đăng xuất.

## Phiếu chạy và kết luận

Dùng bản sao của [phiếu ghi kết quả CSV](EGOPROP_USER_DATASET_TEST_RUN.csv) cho mỗi phiên bản. Mỗi biến thể có thể nhân thêm một dòng cùng ID và ghi tên ZIP/job ở cột dữ liệu. Tách lỗi chuẩn bị dữ liệu của tester khỏi lỗi sản phẩm bằng cách thử lại cùng job với gói 02 chuẩn.

Để nghiệm thu luồng có job, cần chứng minh ít nhất một vòng trên dataset thật ngoài nhóm (IMP-16), một lần ghi được đọc lại (BEV-06), keyframe/track khác được bảo vệ (BEV-07), và các P0 thuộc phạm vi đều PASS. Để công bố luồng chưa có job, cần thêm bằng chứng FZI-01 và FZI-02 trên trình duyệt sạch. Ghi riêng các ca BLOCKED và lỗi còn mở khi kết luận. Số frame sinh được và việc đọc lại box là tiêu chí chức năng; đánh giá chất lượng thuật toán theo GT dùng báo cáo benchmark riêng.
