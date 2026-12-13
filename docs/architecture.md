# Kiến trúc EgoProp 3D

EgoProp ghép một job CVAT 3D với dữ liệu LiDAR có pose, sinh cuboid từ keyframe và đưa kết quả vào workspace BEV để xét duyệt. Bộ chấm benchmark chạy riêng từ CLI với nhãn tham chiếu.

```mermaid
flowchart LR
    subgraph Browser["Trình duyệt"]
        User["Người gán nhãn"]
        Extension["Extension Chrome / Edge"]
        Web["Website · BEV · timeline · xét duyệt"]
        User --> Web
        User --> Extension
        Extension -->|"Mở link job hoặc frame"| Web
    end

    subgraph Backend["Dịch vụ Python EgoProp"]
        API["HTTP API · xác thực · định tuyến"]
        Import["Nhập dataset và tạo ánh xạ frame"]
        Scene["Liên kết scene với job và track"]
        Review["Điều phối sinh box · chỉnh sửa · áp dụng"]
        Core["Biến đổi tọa độ · propagation C · confidence T15"]
        API --> Import
        API --> Scene
        API --> Review
        Import --> Scene
        Scene --> Review
        Review --> Core
    end

    subgraph Storage["Dữ liệu và trạng thái"]
        Dataset["Manifest · bảng ánh xạ · point cloud"]
        State["Phiên review · keyframe đã chọn · bản chỉnh"]
    end

    CVAT["CVAT · job 3D · track · annotation"]
    Reference["Nhãn tham chiếu"]
    CLI["CLI · A / baseline / B / C · đánh giá"]
    Reports["CSV · JSON · BEV ngoại tuyến · ZIP Datumaro"]

    Web <-->|"Đăng nhập, mở job và xét duyệt"| API
    API <-->|"Xác thực và đọc thông tin job"| CVAT
    Scene <-->|"Kiểm tra metadata frame và track"| CVAT
    Review <-->|"Ghi theo xác nhận và đọc lại"| CVAT
    Import --> Dataset
    Dataset --> Scene
    Dataset --> Core
    Review <--> State
    Dataset --> CLI
    Reference --> CLI
    CLI --> Reports
```

## Luồng gán nhãn và xét duyệt

1. Người dùng đăng nhập bằng tài khoản CVAT, mở job từ website hoặc extension và chọn một track cuboid. Extension chuyển ngữ cảnh job/frame sang website.
2. Người dùng chọn dataset có sẵn hoặc nhập ZIP theo bộ đọc phù hợp. Khi liên kết, dịch vụ đối chiếu tên scan và số frame với metadata CVAT. Mỗi frame đã ghép có đường dẫn point cloud, timestamp và phép biến đổi từ hệ point cloud sang global.
3. Người dùng xác nhận ít nhất hai keyframe cùng track. Dịch vụ sinh các box ở giữa bằng C. Tâm XY dùng PCHIP trong hệ global, có thêm bước tinh chỉnh bằng mẫu LiDAR khi dữ liệu sẵn sàng. T15 tính mức ưu tiên hiển thị trên BEV.
4. Người dùng kiểm tra timeline, chỉnh box và lưu phiên. Khi xác nhận áp dụng và dịch vụ có quyền ghi, backend kiểm tra trạng thái track, gửi bản cập nhật đến CVAT và đọc lại kết quả.

## Thành phần trong repo

| Thành phần | Vị trí |
|---|---|
| Website, màn hình đăng nhập, job và BEV | [web/dist](../web/dist) |
| Launcher Chrome/Edge | [extension](../extension) |
| API, điều phối xét duyệt và client CVAT | [server.py](../src/local_app/server.py), [service.py](../src/local_app/service.py), [cvat.py](../src/local_app/cvat.py) |
| Nhập ZIP, định danh dataset và liên kết frame | [datasets.py](../src/local_app/datasets.py), [scene.py](../src/local_app/scene.py), [configs/datasets.json](../configs/datasets.json) |
| Hình học, sinh box và xếp ưu tiên review | [src/propagation](../src/propagation) |
| Benchmark, đánh giá và xuất dữ liệu | [run_propagation.py](../scripts/run_propagation.py), [run_t22.py](../scripts/run_t22.py), [src/evaluation](../src/evaluation), [export_track.py](../src/cvat/export_track.py) |

## Chạy local và triển khai

- **Local:** tác vụ khởi động `scripts/serve_egoprop.py` phục vụ giao diện và API. CVAT chạy ở địa chỉ được cấu hình riêng. Nguồn scene và thư mục trạng thái là hai tham số của dịch vụ.
- **Triển khai:** runbook mô tả Caddy nhận HTTPS và chuyển yêu cầu đến hai dịch vụ riêng. EgoProp chạy bằng systemd, CVAT chạy trong Docker sau Traefik. Dataset và trạng thái xét duyệt nằm ở thư mục vận hành ngoài repo. [Runbook triển khai](DEPLOY_RUNBOOK.md)
- **Ngoại tuyến:** bộ sinh BEV đóng gói HTML từ dữ liệu đã chuẩn bị. Khi benchmark, CLI dùng GT để chọn keyframe thực nghiệm và chấm box ngoài keyframe. GT ở các frame trung gian phục vụ phép chấm.
