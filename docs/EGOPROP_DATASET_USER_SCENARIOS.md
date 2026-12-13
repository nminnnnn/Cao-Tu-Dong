# Bảng hướng dẫn tự test dataset trong EgoProp

> **Luồng hiện tại:** mở job CVAT tương ứng → Cài đặt → chọn track và bộ dữ liệu có sẵn → Mở dataset trên BEV. Các mục tải ZIP trong tài liệu này ghi lại luồng thử nghiệm trước đây. Xem [hướng dẫn sử dụng hiện tại](../README.md#2-mở-job-và-liên-kết-dữ-liệu).

Chọn dòng mô tả tình trạng ban đầu của bạn. Chạy N01–N07 để thử các lối vào hợp lệ, sau đó L01–L10 để kiểm tra lỗi và khả năng thử lại. Dùng ca T01 cuối cùng để nghiệm thu với dataset thật của người ngoài. Các kết quả trong bảng là **kỳ vọng**, cần ghi lại kết quả quan sát trên bản web đang test.

## Chuẩn bị một job dùng lại cho nhiều ca

1. Mở CVAT bằng tài khoản test → Tasks → tạo task 3D tên `QA-upload-12` → thêm nhãn `car` → tải [01-cvat-pcd-only](../test-data/user-upload-nuscenes-0061/01-cvat-pcd-only.zip). Giữ thứ tự tên file và một job bao phủ cả đoạn.
2. Mở job. Kiểm tra frame 0–11. Tạo cuboid dạng **Track** ở frame 0 trên xe còn nhìn thấy tại frame 11. Chỉnh hoặc xác nhận chính track đó ở frame 11 rồi **Save**. Ghi link job, Track ID và export annotation ban đầu. Trong bảng gọi job này là **J12**.
3. Đăng nhập EgoProp. Dán link J12 sau đăng nhập hoặc vào **Cài đặt → Job đang làm → Áp dụng đường dẫn**. Đối chiếu Track ID. Giữ một tab CVAT và một tab EgoProp.
4. Quy trình **Upload** trong bảng: tại **Cài đặt → Scene & track**, chọn nguồn pose → **Chọn tệp** → **Tải lên và kiểm tra**. Quy trình **Mở**: chọn đúng **Track cuboid** và **Dataset đã nhập hoặc có sẵn** → **Mở dataset trên BEV**.
5. Để so nhiều định dạng trên J12, thử ghép và mở bằng từng định dạng trước khi xuất annotation. Khi cần chạy lại từ đầu sau khi đã ghi, dùng một job QA sạch có cùng hai keyframe.

## Bảng 1 — Dataset có sẵn, dataset tự tải và các định dạng hỗ trợ

| ID | Tình trạng của người dùng | Trong CVAT | Trong EgoProp | Quan sát để đánh dấu PASS |
|---|---|---|---|---|
| N01 | Lần đầu đăng nhập, muốn dùng scene do nhóm chuẩn bị | Mở job thuộc **đúng scene mẫu** mà tài khoản có quyền, kiểm tra track đã lưu. Nếu chỉ có scan, tạo track với hai keyframe. | Dán link job → mở Cài đặt → **bỏ qua Chọn tệp**, chọn scene có sẵn và track → Mở. | Thấy đúng xe, file đầu/cuối và số frame của job. Nếu dùng scene có kết quả cũ, số shape hiện có không phải số keyframe đã vẽ. |
| N02 | Tự upload dataset riêng đã đúng mẫu CSV | Dùng J12. | Upload [02-egoprop-csv](../test-data/user-upload-nuscenes-0061/02-egoprop-csv.zip) ở chế độ CSV → Mở. | Ghép 12/12. Có điểm và đúng track ở frame 0, 6, 11. |
| N03 | Quay lại dùng dataset chính mình đã upload | Giữ nguyên J12 và tài khoản của N02. | F5 hoặc đăng xuất rồi đăng nhập lại → mở J12 → chọn dataset N02 từ danh sách → Mở. | Mở được dataset cũ mà không chọn lại file từ máy. |
| N04 | Tự upload nuScenes mini đúng cấu trúc gốc | Vẫn dùng J12: PCD trong job tương ứng với LiDAR của gói 03. | Upload [03-egoprop-nuscenes](../test-data/user-upload-nuscenes-0061/03-egoprop-nuscenes.zip) ở chế độ **nuScenes v1.0-mini**. | 12/12; so frame 0, 6, 11 với N02 thấy cùng cảnh và vị trí box. |
| N05 | Tự upload OpenScene đúng cấu trúc | Tạo **job mới** từ [pointcloud.zip của ego-turn](../results/openscene-pchip-template/ego-turn/cvat/C/pointcloud.zip), lưu một track từ 0 đến 40 nếu xe còn xuất hiện. | Đổi sang job vừa tạo → Upload [09-openscene-ego-turn](../test-data/user-upload-nuscenes-0061/09-openscene-ego-turn.zip) ở chế độ **OpenScene v1.1** → Mở. | 41/41, mở đúng các frame 0, 20, 40. Chỉ chọn K tại 0 và 40 thì sinh 39 box ở giữa. |
| N06 | Có ZIP FZI-AURA, **chưa có job** | Sau khi EgoProp xuất gói scan, tạo task từ gói đó → lưu một track có mốc 0 và 39 → sao chép link job. | **Bắt đầu ở EgoProp trước**: tìm luồng chuẩn bị dataset → tải [ZIP FZI](../2025-06-11-12-27-55_20.zip), chọn top_left → tải gói cho CVAT. Làm bước CVAT rồi quay lại gắn job với dataset đã nhập. | 40/40, mở frame 39, không cần upload ZIP lần hai. Nếu bản web chỉ có ô dán link job thì ghi nhận thiếu lối vào; các bước sau BLOCKED. |
| N07 | Có ZIP FZI và **đã có job** | Dùng job chứa đúng 40 scan top_left, theo đúng thứ tự thời gian, tên nguồn hoặc tên EgoProp xuất. | Dán link job → chọn/gắn dataset FZI và đúng cảm biến khi bản web cung cấp lựa chọn này. | Đúng 40 frame và vị trí box ở đầu, giữa, cuối. Chỉ có backend đọc được file chưa đủ để đánh dấu PASS cho UI. |
| N08 | Đã nhập dataset, muốn dùng cho job khác cùng dữ liệu | Tạo job thứ hai từ cùng 12 scan hoặc chia segment không overlap để job con chỉ bao phủ frame 6–11. Lưu track trong đoạn cần mở. | Đổi link sang job mới → chọn lại dataset N02 → kiểm tra lại ánh xạ rồi Mở. | Job con ghép 6/6 khi phạm vi là 6–11; điểm đầu khớp scan 6 của task. Không lấy nhầm track hoặc frame 0 của job cũ. |

## Bảng 2 — Người dùng có dữ liệu chưa đúng hoặc chọn sai

Dùng J12 và chế độ **CSV** trừ chỗ ghi khác. Mỗi ca âm đều có hai điểm kiểm tra: dừng đúng nguyên nhân, sau đó thử lại bằng 02 vẫn mở được J12. Ghi nguyên văn thông báo và trả lời “Tôi có biết sửa gì tiếp theo không?”.

| ID | Tình trạng | Trong CVAT | Tệp và thao tác trong EgoProp | Kết quả mong đợi / cách tiếp tục |
|---|---|---|---|---|
| L01 | Chỉ có PCD, thiếu pose | Gói 01 đã xem được trong J12. | Upload [01-cvat-pcd-only](../test-data/user-upload-nuscenes-0061/01-cvat-pcd-only.zip) vào **EgoProp**. | Dừng vì thiếu poses.csv. Với dữ liệu riêng, tìm log pose/timestamp; với bài thử dùng 02. |
| L02 | Có pose nhưng schema riêng | Giữ J12. | Upload [04-custom-layout](../test-data/user-upload-nuscenes-0061/04-custom-layout.zip). Bên trong có navigation/trajectory.json. | Chế độ CSV không tự đọc JSON riêng. Upload 02 (bản chuẩn hóa từ cùng dữ liệu) → 12/12. |
| L03 | Chọn sai bộ đọc cho dataset hợp lệ | Giữ J12. | Upload 03 nhưng chọn CSV → sau đó chọn lại nuScenes. | Lần đầu báo thiếu đầu vào CSV; lần hai mở được mà không sửa gói 03. |
| L04 | CSV trỏ đến scan không có | Giữ J12. | Upload [05-missing-scan](../test-data/user-upload-nuscenes-0061/05-missing-scan.zip). | Chặn ở bản ghi 7; xác định được tên scan thiếu. |
| L05 | Quaternion không hợp lệ | Giữ J12. | Upload [06-invalid-pose](../test-data/user-upload-nuscenes-0061/06-invalid-pose.zip). | Lỗi pose ở dòng 6 CSV. |
| L06 | Có đúng số scan nhưng tên không khớp | Giữ nguyên tên file trong J12. | Upload [07-job-name-mismatch](../test-data/user-upload-nuscenes-0061/07-job-name-mismatch.zip). | Dừng từ frame 0. Muốn dùng được phải đồng bộ tên và đường dẫn giữa job và dataset. |
| L07 | Hai thời điểm quét trùng nhau | Giữ J12. | Upload [08-duplicate-time](../test-data/user-upload-nuscenes-0061/08-duplicate-time.zip). | Từ chối timestamp không tăng. |
| L08 | Dataset hợp lệ nhưng đang ở nhầm job | Dùng J12 thay vì job ego-turn. | Upload 09 ở đúng mode OpenScene nhưng gắn với J12. Sau đó đổi sang job N05. | Lần đầu chặn do tên scan không ghép được. Lần hai ghép đúng 41/41. |
| L09 | Có scan, có pose, chưa có track hoặc thiếu mốc | Tạo job thử từ 01, ban đầu không vẽ; sau đó lưu một track lần lượt có 1 rồi 2 mốc. | Đọc lại job ở mỗi lần. Khi có 2 mốc, kiểm tra cả hai được chọn làm K trước khi sinh. | Không có track/thiếu hai K thì không thể sinh hợp lệ; sau khi có K đầu/cuối sinh được đoạn giữa. |
| L10 | Dữ liệu hoặc đóng gói lỗi khác | Giữ J12; chuẩn bị bản sao ZIP riêng. | Thử từng biến thể độc lập: header sai, trùng frame ID, file rỗng, tên scan mơ hồ, ZIP quá lớn. Thử thêm CSV UTF-8 có BOM như ca đối chứng. | Lỗi bị chặn và vẫn thử lại được; bản BOM đúng dữ liệu phải ghép 12/12. Xem IMP-10 đến IMP-15 trong bộ chi tiết để tạo từng biến thể. |

## Bảng 3 — Kết thúc lượt test bằng thao tác thật

| ID | Tình trạng | Trong CVAT | Trong EgoProp | Kết quả mong đợi |
|---|---|---|---|---|
| E01 | Muốn sinh đến frame cuối | Kiểm tra 0 và 11 là hai mốc của cùng track J12; nếu box cuối đã đúng, có thể bật keyframe và Save. | Tải lại frame nếu vừa sửa bên CVAT. Nếu 11 là M, chọn ô 11 rồi nhấn K. Chỉ giữ hai K là 0 và 11, bấm Bắt đầu. | Đủ 10 đề xuất tại frame 1–10. |
| E02 | Muốn lưu và kiểm chứng một box đã chỉnh | Giữ bản export trước ghi. Sau khi xác nhận ghi, tải lại đúng job và xem frame 6. | Chỉnh X của box 6 khoảng 0,5 m, lưu vào phiên. Lần đầu mở xác nhận rồi Hủy; lần hai kiểm tra Job/Track ID rồi xác nhận ghi. | Trước khi xác nhận, CVAT còn bản cũ; sau khi xác nhận, CVAT hiện đúng bản chỉnh. Hai box đầu/cuối giữ hình học. |
| T01 | Người ngoài mang dataset của chính họ | Tạo job từ scan cùng scene, giữ tên và thứ tự; lưu một track với hai mốc. Nếu đã có job, dùng lại. | Tự quyết định dùng bộ đọc gốc hay chuẩn hóa CSV. Đối chiếu timestamp, pose cảm biến, số frame ghép và hai đầu đoạn. Thực hiện E01/E02 với số frame thực tế. | Tester tự mở BEV và đọc lại được box đã sửa trên CVAT; ghi thời gian và **bước đầu tiên phải hỏi nhóm**. Nếu thiếu pose thật, dừng và ghi dữ liệu cần bổ sung. |

**Phiếu chạy:** ghi ID dòng, ID ca chi tiết nếu có, tên ZIP, job/track, số frame mong đợi/thực tế, PASS/FAIL/BLOCKED và ảnh. Để kiểm tra thêm quyền, xung đột khi ghi, mất mạng và khôi phục phiên, tiếp tục các nhóm AUTH/JOB, SES và BEV của [bộ 41 test case](EGOPROP_USER_DATASET_TEST_CASES.md); dùng [phiếu CSV](EGOPROP_USER_DATASET_TEST_RUN.csv) cho các ID trong bộ đó.

Các ZIP thử nằm trên máy QA, ngoài Git. Khi gửi bảng cho tester ở máy khác, chuyển kèm bộ fixture hoặc cung cấp vị trí tải.
