# EgoProp — Checklist triển khai bản web cho người dùng tự test

> **Luồng hiện tại:** mở job CVAT tương ứng → Cài đặt → chọn track và bộ dữ liệu có sẵn → Mở dataset trên BEV. Các mục tải ZIP trong tài liệu này ghi lại luồng thử nghiệm trước đây. Xem [hướng dẫn sử dụng hiện tại](../README.md#2-mở-job-và-liên-kết-dữ-liệu).

**Mục tiêu nghiệm thu:** Một người dùng bên ngoài mở link HTTPS, đăng nhập bằng tài khoản trên máy chủ CVAT của nhóm, mở job 3D họ đã tự import, tải các scan cùng metadata theo một trong hai cách ở mục 3, sinh và chỉnh cuboid trên BEV, rồi nhìn thấy thay đổi sau khi tải lại đúng frame trong CVAT.

**Phạm vi đã chốt:** Một máy chủ CVAT do nhóm quản lý. Người dùng tự tạo task, import dữ liệu và tạo track trong CVAT như hiện tại. EgoProp phụ trách nối dataset với job, sinh box, review và ghi lại một track sau khi xác nhận. Trình duyệt là đủ cho người test.

**Trạng thái triển khai.** Bản trong repo đã có luồng đăng nhập, upload ZIP, kiểm tra pose, ghép job, mở BEV và áp dụng có xác nhận. Chế độ nhiều tài khoản chạy bằng một tiến trình trên loopback. Nhóm chưa có tên miền, CVAT HTTPS hay máy staging để nghiệm thu từ Internet. Checklist bên dưới tiếp tục được dùng cho vận hành và nghiệm thu với dữ liệu thật.

### Chạy thử trên máy có CVAT

Từ thư mục gốc repo trong PowerShell, dùng môi trường Python đã cài theo README. Nếu dịch vụ cũ đang chiếm cổng 8000, có thể chọn cổng khác bằng `--port`.

```powershell
.\.venv\Scripts\python.exe scripts\serve_egoprop.py --shared --cvat http://localhost:8080 --allow-write
```

1. Mở `http://127.0.0.1:8000`. Đăng nhập bằng tài khoản CVAT trên máy chủ đã cấu hình và dán link job.
2. Trong **Cài đặt → Scene & track → Chọn tệp từ máy**, chọn nguồn pose và một ZIP. Nhấn **Tải lên và kiểm tra**. Kết quả cho biết số frame ghép được và các frame đầu, giữa, cuối. Kiểm tra tên scan trước khi tiếp tục.
3. Chọn track có ít nhất hai cuboid thủ công đã lưu trên CVAT, chọn dataset vừa tải và nhấn **Mở dataset trên BEV**. Khi F5 hoặc đăng nhập lại cùng tài khoản, có thể mở lại bản nháp. Dataset đã nhập cũng có thể được chọn cho job khác; backend ghép lại theo metadata của job đó.
4. Nhấn **Bắt đầu**, kiểm tra box trên BEV và dùng **Áp dụng vào CVAT** nếu muốn ghi. Cờ `--allow-write` bật khả năng ghi có xác nhận. Bỏ cờ để thử chỉ đọc.

**Đổi link sau khi mở workspace.** Trong Cài đặt → Job đang làm, nhập link máy chủ, task hoặc job rồi bấm Áp dụng đường dẫn. Với CVAT local khác cổng hoặc hostname, nhập tài khoản của máy chủ đích. Bản staging HTTPS chỉ cho chọn task/job thuộc CVAT đã cấu hình.

**Thử bằng dữ liệu tổng hợp.** Chạy lệnh bên dưới một lần với một thư mục đích mới. Script tạo 41 scan từ tọa độ hình học trong mã. Import `cvat-scans.zip` vào task CVAT 3D, tạo một track có box tại frame 0 và 40, rồi tải `egoprop-demo.zip` lên EgoProp với chế độ CSV. Để thử bảy keyframe, dùng 0, 5, 10, 15, 20, 25, 40. Tâm vật thể ở frame `i` là `(6 + i/10, 2, 1)` m, kích thước dài × rộng × cao là `4 × 2 × 1,6` m và yaw bằng 0. Bộ này dùng để kiểm tra luồng thao tác.

```powershell
.\.venv\Scripts\python.exe scripts\make_import_example.py test-data\demo-import
```

**Hợp đồng của ba lựa chọn trong giao diện**

| Lựa chọn | Nội dung ZIP | Quy ước |
|---|---|---|
| CSV | `poses.csv` ở gốc, binary PCD có XYZ tại đường dẫn ghi trong mỗi dòng | Xem mẫu mục 3. Dung sai norm quaternion là 0,0001. |
| OpenScene v1.1 | Binary PCD và `openscene.json` ở gốc. JSON là danh sách bản ghi xuất tại nguồn tin cậy. | Mỗi bản ghi gồm `token`, `timestamp` tính bằng µs, `lidar_path` tương đối, `points_frame` bằng `ego` hoặc `lidar` và ma trận 4×4 `ego2global` hoặc `lidar2global` tương ứng. Phải khai báo đúng hệ điểm trong PCD. |
| nuScenes v1.0-mini | Một thư mục `v1.0-mini/` có các bảng `sample.json`, `sample_data.json`, `sensor.json`, `calibrated_sensor.json` và `ego_pose.json`; các scan keyframe của một scene ở đúng đường dẫn `samples/LIDAR_TOP/*.pcd.bin`. | Backend chọn scan có trong ZIP, ghép ego pose với hiệu chuẩn LiDAR theo token. Khi import bản PCD tương ứng vào CVAT, giữ tên scan và đổi đuôi `.pcd.bin` thành `.pcd`. |

Upload tối đa 512 MiB, sau giải nén tối đa 1 GiB và 12.000 mục; mỗi scan tối đa 64 MiB, mỗi tệp metadata tối đa 32 MiB. Kho dataset có giới hạn 4 GiB mỗi tài khoản trong chế độ dùng chung. Các mức này là mặc định thử nghiệm. Bản đầu ghép theo đường dẫn hoặc basename duy nhất, từ chối frame đã xóa, job gián đoạn và kết quả mơ hồ. Với CVAT đã đổi tên scan, dùng lại đúng tên trước khi đóng ZIP. Trang hiện có báo trạng thái trong khi upload và kiểm tra. Việc dọn dataset do quản trị viên thực hiện khi dịch vụ đã dừng, sau khi kiểm tra bản nháp phụ thuộc và bản sao lưu.

### Kết quả kiểm tra trong repo

| Bài kiểm tra | Kết quả quan sát |
|---|---|
| Trình duyệt Edge, CVAT mô phỏng | Đăng nhập → dán job → tải ZIP tổng hợp → chọn track → mở BEV 41 frame → F5 khôi phục phiên. |
| HTTP với hai tài khoản và CVAT mô phỏng | Tài khoản A sinh 35 box từ 6 keyframe trên 41 frame, xác nhận ghi một lần rồi đăng nhập lại. Tài khoản B bị từ chối khi yêu cầu dataset và bản nháp của A. |
| Kiểm tra pose trên scan thật | Ba scan LIDAR_TOP trong nuScenes v1.0-mini ghép đúng tên và khớp ma trận từ nuScenes devkit. Ba scan moving-vehicle nhập qua CSV khớp pose của manifest tham chiếu trong repo. |
| Hạ tầng còn chờ | Cần xác nhận luồng ghi trên job CVAT thật bằng tài khoản người test, thử tải đồng thời trên máy staging, khôi phục từ backup và truy cập từ Internet qua HTTPS. |

### Chuẩn bị staging khi có tên miền

Chạy CVAT và EgoProp trên hai origin HTTPS đã chọn. Trên máy EgoProp, đặt dữ liệu bền vững ngoài thư mục checkout, chạy **một** tiến trình backend sau reverse proxy và dùng riêng một thư mục trạng thái cho môi trường này. Ví dụ lệnh Linux sau khi tạo môi trường Python và cấp quyền ghi vào volume:

```sh
.venv/bin/python scripts/serve_egoprop.py --port 8000 --cvat https://cvat.example.org --public-origin https://egoprop.example.org --state-dir /srv/egoprop/state
```

Thay cả hai tên ví dụ bằng tên thật. Cấu hình Caddy tối thiểu trên cùng máy như sau. Proxy cần giữ Host của EgoProp và chuyển cả giao diện lẫn API tới cùng backend. [Caddy reverse_proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) · [Caddy request_body](https://caddyserver.com/docs/caddyfile/directives/request_body)

```caddyfile
egoprop.example.org {
    request_body {
        max_size 512MiB
    }
    reverse_proxy 127.0.0.1:8000
}
```

Kiểm tra `/healthz` qua tên miền EgoProp, đăng nhập từ trình duyệt sạch, thử upload/BEV bằng hai tài khoản rồi kiểm tra quyền với job thật. Sau đó bật `--allow-write` để nghiệm thu ghi và đọc lại trên job thử. Cookie của chế độ HTTPS có cờ Secure, HttpOnly và thời hạn 24 giờ. Khởi động lại tiến trình yêu cầu đăng nhập lại; dataset và bản nháp nằm trong volume. Trước khi phát link rộng rãi, hoàn tất đo tài nguyên, giới hạn lưu lượng ở proxy, chính sách lưu trữ/dọn dữ liệu, sao lưu/khôi phục và bài nghiệm thu mục 6.

## 1. Những gì từng bên phải chuẩn bị

| Bên | Đầu vào cần có | Đầu ra bàn giao |
|---|---|---|
| Chủ máy chủ CVAT | URL HTTPS của CVAT, phiên bản đang vận hành, cách cấp tài khoản và quyền task/job | Hai tài khoản thử với quyền khác nhau, một job được phép sửa và một job dùng để kiểm tra từ chối quyền |
| Người triển khai | Máy chủ chạy được Python và thư viện hiện tại, tên miền EgoProp, quyền DNS/TLS, dung lượng lưu trữ bền vững, kết nối từ backend tới CVAT | Link public, cấu hình môi trường, bản phát hành có thể quay lui và hướng dẫn vận hành |
| Nhóm phát triển | Repo EgoProp, một scene có pose và các frame CVAT tương ứng | Bộ import, API nhiều người dùng, giao diện upload, mẫu CSV/ZIP, bài kiểm thử và hướng dẫn người dùng |
| Người test | Tài khoản CVAT của chính họ, link job, track cuboid có các keyframe bao quanh đoạn muốn sinh, cùng bộ scan và pose | Một track đã được kiểm tra trên BEV và đọc lại thành công trong CVAT |

Không yêu cầu người dùng xuất GT hoặc tự viết manifest. Nhãn tham chiếu độc lập chỉ cần cho bài **đo độ chính xác**. Quyền ghi của từng người do CVAT quyết định.

## 2. Luồng thao tác của người dùng

Các bước dưới đây áp dụng khi đã có job. Kế hoạch nhận ZIP gốc cho cả người đã có job và người chưa tạo job nằm ở [mục 8](#zip-goc).

1. **Trên CVAT:** tạo task point cloud 3D, chọn đúng nhãn, import dữ liệu. Tạo hoặc import một cuboid track theo cùng đối tượng ở nhiều frame, đánh dấu các keyframe cần dùng và lưu trong CVAT. Sao chép link job.
2. **Trên EgoProp:** mở link → Start → đăng nhập máy chủ CVAT của nhóm. Dán link job; ứng dụng hiển thị task, job, dải frame và các track mà tài khoản được phép xem.
3. **Gắn dataset:** chọn ZIP mới hoặc dataset của mình đã tải. Khi tải mới, chọn **Dùng poses.csv theo mẫu** hoặc **Đọc metadata có sẵn**. Backend chuẩn hóa các scan thành manifest của dataset, rồi đối chiếu với metadata job để tạo bảng ánh xạ. Khi đã có dataset hợp lệ, lần mở lại có thể dùng ngay.
4. **Kiểm tra ghép:** xem số frame khớp, các frame thiếu/trùng và bản xem trước box trên point cloud. Nếu sai, kiểm tra dòng CSV hoặc bản ghi metadata được chỉ ra và xác nhận lại dataset/job. Khi hợp lệ, chọn track và các keyframe.
5. **Sinh và review:** nhấn Bắt đầu một lần, xem tiến độ, chuyển frame trên BEV, chỉnh box nếu cần và lưu bản nháp. Làm mới trang có thể khôi phục bản nháp đúng tài khoản.
6. **Ghi về:** nhấn Áp dụng vào CVAT → kiểm tra job, track và số box trong hộp xác nhận → xác nhận. Backend kiểm tra lại quyền và phiên bản annotation, ghi, đọc lại và báo kết quả.
7. **Tự kiểm chứng:** mở link đúng frame trong CVAT, tải lại và kiểm tra box. Người dùng có thể đăng xuất; quản lý hoặc xóa dataset đã tải theo chính sách lưu trữ được công bố.

## 3. Hai cách nhập dataset, một manifest chung

| Lựa chọn trên web | Người dùng chuẩn bị | EgoProp thực hiện |
|---|---|---|
| **Dùng poses.csv theo mẫu** | ZIP gồm các scan binary PCD và CSV theo mẫu bên dưới. Người dùng có thể xuất CSV từ log thu thập. | Đọc một dòng cho mỗi scan, kiểm tra đường dẫn, timestamp, pose và chuẩn hóa về hệ global. |
| **Đọc metadata có sẵn** | Chọn định dạng được liệt kê, tải metadata gốc, các scan được tham chiếu và hiệu chuẩn nếu pose được ghi cho thân xe. Giữ cấu trúc đường dẫn mà bộ đọc yêu cầu. | Bộ đọc của định dạng ghép scan với timestamp và pose, chuyển đơn vị và hệ tọa độ rồi tạo manifest trực tiếp. Người dùng được bỏ qua bước tạo CSV. |

Ưu tiên tích hợp OpenScene và nuScenes dựa trên [luồng OpenScene hiện tại](../scripts/run_openscene_demo.py) và [luồng nuScenes hiện tại](../scripts/verify_nuscenes.py). Đây là nguồn tham khảo cho bộ đọc. Chỉ hiển thị phiên bản định dạng đã kiểm thử trên web, kèm ví dụ cấu trúc ZIP, loại scan và danh sách tệp cần tải. Với định dạng khác, hướng dẫn xuất metadata sang mẫu CSV.

### Chọn cách nhập khi thử một dataset mới

| Dữ liệu đang có | Thao tác của người test |
|---|---|
| Scan và metadata thuộc phiên bản có trong danh sách hỗ trợ | Chọn **Đọc metadata có sẵn** và đóng gói các tệp theo ví dụ của phiên bản đó. |
| Scan và log pose của LiDAR từ hệ thống thu thập hoặc định vị | Tải mẫu CSV, lấy pose tại thời điểm từng scan, chuyển đơn vị và thứ tự quaternion theo bảng bên dưới. Đóng gói CSV cùng các scan. |
| Scan và log pose của thân xe | Lấy thêm hiệu chuẩn giữa LiDAR và thân xe từ bộ dữ liệu hoặc đơn vị thu thập. Ghép hai phép biến đổi trước khi xuất CSV. |
| Chỉ có scan từ LiDAR di động | Xin quỹ đạo đồng bộ từ bên thu thập hoặc tạo quỹ đạo bằng một quy trình định vị riêng và kiểm tra độ chính xác trước khi dùng. Chỉ có link job và các box CVAT thì còn thiếu pose của cảm biến. |
| LiDAR đặt cố định suốt scene | Có thể chọn hệ LiDAR cố định làm hệ global cục bộ, với phép biến đổi đơn vị ở mọi dòng. Vẫn cần timestamp của từng scan. Điều kiện này áp dụng cho cảm biến, kể cả khi xe được gán nhãn đang chạy. |

Nhóm EgoProp cung cấp [mẫu poses.csv](examples/poses.csv). Hai dòng ví dụ chỉ minh họa cú pháp. Khi thử scene thật, thay toàn bộ các dòng bằng dữ liệu của lần thu đó. Cùng một bộ xuất CSV có thể dùng lại cho các scene có chung schema và quy ước. Khi nguồn đổi cấu trúc metadata, chỉ phần chuyển đổi từ nguồn sang CSV cần điều chỉnh.

### Cách chuẩn bị dữ liệu cho mẫu CSV


**CSV phổ thông** ở đây là một mẫu đích công khai, mở được trong trình soạn bảng và có ví dụ kèm theo. Các nguồn dùng tên cột hoặc quy ước hệ trục khác cần được chuyển sang mẫu này. Bản đầu nên công bố rõ một quy ước duy nhất.

~~~text
scene.zip
├── poses.csv
└── scans/
    ├── 000020.pcd
    └── 000021.pcd
~~~

~~~csv
frame_id,pointcloud_path,timestamp_us,tx_m,ty_m,tz_m,qw,qx,qy,qz
scan_020,scans/000020.pcd,1624899583800090,0.0,0.0,0.0,1.0,0.0,0.0,0.0
scan_021,scans/000021.pcd,1624899584300090,0.5,0.0,0.0,1.0,0.0,0.0,0.0
~~~

| Trường | Ý nghĩa và kiểm tra |
|---|---|
| `frame_id` | ID scan dạng chuỗi duy nhất; giữ nguyên số 0 ở đầu. Số frame CVAT được xác định riêng theo job. |
| `pointcloud_path` | Đường dẫn tương đối trong ZIP, duy nhất, trỏ tới binary PCD có XYZ theo mét. Đọc header và kiểm tra payload. |
| `timestamp_us` | Số nguyên microgiây của cùng đồng hồ trong scene, tăng theo thứ tự thu nhận. Ví dụ hai dòng trên cách nhau 0,5 giây. |
| `tx_m,ty_m,tz_m` | Tọa độ gốc LiDAR trong hệ global, đơn vị mét. Mọi scan phải dùng cùng hệ global. |
| `qw,qx,qy,qz` | Quaternion đơn vị theo thứ tự w,x,y,z; mọi giá trị hữu hạn. Công bố dung sai norm và quy tắc xử lý sai số làm tròn. Quaternion bằng 0 hoặc sai đáng kể phải báo lỗi. |

**Chiều biến đổi:** `p_global = R(q) × p_lidar + t`. Nếu thiết bị cung cấp pose thân xe, cần phép hiệu chuẩn để tính `T_global_from_lidar = T_global_from_ego × T_ego_from_lidar`. Với LiDAR gắn cố định, pose có thể giống nhau ở mọi dòng nếu đúng với cách thu dữ liệu. Không tự điền pose đơn vị cho xe đang di chuyển. Tài liệu phải ghi hệ trục, đơn vị và một ví dụ có quay để người dùng kiểm tra chiều.

Lấy ID và đường dẫn từ danh sách scan, timestamp từ đồng hồ thu nhận, vị trí và hướng từ metadata hoặc log định vị. Nếu pose và scan dùng lịch ghi khác nhau, phải ghép pose theo thời điểm scan và xác minh quy tắc đồng bộ. Với LiDAR di động thiếu pose, giao diện cần nêu dữ liệu còn thiếu trước khi cho mở scene.

**Ví dụ tự kiểm tra chiều pose.** Giả sử LiDAR ở vị trí global `(10, 2, 0)` m và quay +90° quanh trục Z trong hệ tay phải. Khi đó `(qw,qx,qy,qz) ≈ (0.70710678, 0, 0, 0.70710678)`. Một điểm ở `(1, 0, 0)` m trong scan phải thành `(10, 3, 0)` m trong hệ global. Dùng ví dụ này để thử bộ chuyển đổi trước khi xuất cả scene. Nếu log chứa phép biến đổi từ global về LiDAR, phải đảo **toàn bộ** phép biến đổi trước khi lấy vị trí và quaternion.

**Đối chiếu với dữ liệu đang dùng trong repo.** Với bản ghi OpenScene có `token`, `timestamp`, `ego2global` và `lidar2global`, kiểm tra scan thực tế được lưu theo hệ LiDAR hay hệ thân xe. Áp dụng ma trận đưa **hệ của các điểm trong file** sang global đúng một lần. Với nuScenes, ví dụ trong repo kết hợp pose thân xe với hiệu chuẩn LiDAR. Khi chuyển scan sang binary PCD cho nhánh CSV, kiểm tra tọa độ điểm và pose vẫn cùng quy ước sau chuyển đổi. [Bộ đọc OpenScene](../src/propagation/openscene_loader.py) · [Ví dụ nuScenes](../scripts/verify_nuscenes.py)

### Đầu ra dùng chung cho cả hai cách

**Hai tệp EgoProp sinh:** `manifest.json` thuộc **phiên bản dataset**, chứa `frame_id`, `timestamp_us`, `lidar_path`, `global_from_lidar`. `frames.csv` thuộc **cặp dataset–job**, chứa `cvat_frame`, `sample`, `file` và `sample_token` hoặc `frame_id`. Một dataset có thể dùng ở nhiều job với các bảng ánh xạ khác nhau.

## 4. Checklist phát triển theo thứ tự

### A. Khảo sát và chốt cấu hình

- [ ] Ghi hai URL public EgoProp/CVAT và địa chỉ CVAT backend thực sự truy cập. Trong container, localhost trỏ về chính container.
- [ ] Xác minh phiên bản CVAT, cách đăng nhập thực tế (tài khoản/mật khẩu hoặc cơ chế khác nếu server bật SSO), quyền đọc job, metadata, track và quyền cập nhật.
- [ ] Chốt loại PCD, quy ước pose, giới hạn dung lượng ZIP sau giải nén, số frame, quota mỗi người, số lượt sinh đồng thời và thời hạn lưu. Đo bằng scene đại diện trước khi đặt con số.
- [ ] Đo thời gian, RAM, CPU, dung lượng tạm của import/sinh box trên máy dự kiến. Checkpoint và GPU của các tracker benchmark là hạng mục nghiên cứu riêng.
- [ ] Chuẩn bị scene mẫu có quyền phân phối, ZIP chỉ chứa keyframe đầu vào và một mẫu lỗi có chủ đích.

### B. Backend public, tài khoản và phiên

- [ ] Tách cấu hình local/public. Giữ một CVAT origin cố định phía server; kiểm tra link job thuộc origin đó. Chặn chuyển credential sang origin khác khi redirect.
- [ ] Thay mô hình client/state dùng chung của local bằng CVAT client theo phiên. Xác thực danh tính qua CVAT, gắn owner vào dataset, mapping, draft và tác vụ xử lý; kiểm tra quyền ở mỗi API.
- [ ] Backend gửi mật khẩu qua HTTPS để đăng nhập rồi bỏ mật khẩu; bảo vệ credential phiên ở phía server. Dùng cookie phiên HttpOnly, Secure, SameSite phù hợp; CSRF theo phiên cho thao tác ghi, kiểm tra Origin/Host qua reverse proxy tin cậy.
- [ ] Xử lý hết hạn, F5, logout, đổi tài khoản và thu hồi quyền. Không đưa token, mật khẩu hay đường dẫn nội bộ vào URL/log hoặc trả về danh sách dữ liệu của người khác.
- [ ] Có trạng thái lưu bền cho dataset, mapping, bản nháp và thao tác áp dụng. Khóa theo job/track khi ghi; nếu có nhiều worker phải dùng khóa và trạng thái chia sẻ giữa các tiến trình.

### C. Upload và chuẩn hóa dataset

- [ ] Tạo hai lựa chọn nhập ở bước gắn dataset. Với metadata gốc, cho chọn định dạng và báo rõ tệp hoặc bản ghi còn thiếu. Dùng lại phần đọc dữ liệu phù hợp, tách khỏi các giả định về log demo, track cố định hoặc nhãn GT.
- [x] Cho cả hai bộ đọc trả về ID scan, đường dẫn, timestamp microgiây và ma trận LiDAR sang global. Dùng chung phần kiểm tra manifest, tạo fingerprint và ghép job. Với metadata chứa pose và hiệu chuẩn, kiểm tra thứ tự nhân ma trận bằng một ví dụ có dịch và quay.
- [x] Chỉ dùng bộ phân tích an toàn cho dữ liệu tải lên. Với metadata OpenScene ở dạng pickle, yêu cầu chuyển trên nguồn tin cậy sang định dạng an toàn trước khi upload hoặc cung cấp gói chuyển đổi đã xác minh; tránh giải tuần tự pickle tùy ý trong dịch vụ public.
- [ ] Cung cấp file mẫu `poses.csv` tải được, ZIP ví dụ và trang hướng dẫn ngay cạnh nút upload.
- [ ] Upload theo luồng vào vùng tạm theo owner; kiểm tra quota/dung lượng trống. Từ chối đường dẫn tuyệt đối, thoát thư mục, liên kết và các mục trùng có thể ghi đè khi giải nén.
- [ ] Thử quy trình chuẩn bị CSV với một người ngoài nhóm. Người test xác định được pose của cảm biến hay thân xe, tìm đúng hiệu chuẩn nếu cần và kiểm chứng ví dụ quay +90° trước khi import.
- [ ] Kiểm tra CSV UTF-8 (kể cả BOM), header, kiểu số, đơn vị, timestamp, pose, scan tồn tại và định dạng thực tế. Thông báo lỗi có dòng CSV, tên file và cách sửa.
- [ ] Tạo manifest, ID và fingerprint của dataset; chỉ đánh dấu sẵn sàng khi tất cả tệp hợp lệ. Upload lỗi hoặc hủy phải dọn tệp tạm. Thay nội dung tạo phiên bản mới để bản nháp cũ không trỏ nhầm.
- [ ] Có danh sách dataset riêng của người dùng, tiến độ upload/import, chức năng thử lại và xóa. Ghi nhận thời điểm hết hạn nếu hệ thống tự dọn.

### D. Ghép job CVAT với scene

- [ ] Đọc metadata theo tài khoản hiện tại. Ghép đường dẫn/tên scan đã chuẩn hóa; chỉ chấp nhận một kết quả duy nhất. Không suy ra tương ứng từ việc hai bên có cùng số frame.
- [ ] Nếu CVAT đổi tên file hoặc nhiều thư mục có cùng basename, hiển thị danh sách chưa khớp; cho người dùng cung cấp bảng đối chiếu rõ ràng hoặc đổi tên rồi thử lại. Không âm thầm ghép theo thứ tự.
- [ ] Xử lý đúng offset của job, frame filter/step và frame đã xóa. Tái sử dụng quy tắc của scene loader; với loại job chưa hỗ trợ thì báo rõ trước khi bắt đầu.
- [ ] Kiểm tra đủ scan trong phạm vi job và ánh xạ một-một. Ví dụ: nếu job lấy scan 20–60, frame đầu có thể ứng với scan 20. Hiển thị frame đầu, giữa, cuối để kiểm tra bằng mắt.
- [ ] Lưu mapping kèm ID job và fingerprint dataset/metadata. Khi job hoặc dataset thay đổi, yêu cầu kiểm tra lại.

### E. Workspace và ghi annotation

- [ ] Giữ luồng login → link job → dataset → BEV. Thay các ô nhập đường dẫn ổ đĩa máy chủ bằng upload/chọn dataset; có trạng thái chưa có track, thiếu pose, hết dung lượng và job chỉ đọc.
- [ ] Chọn đúng một track và các keyframe hợp lệ. Backend dùng manifest/mapping đã kiểm tra, tái sử dụng C/T15 và editor hiện có. Trên UI phân biệt bản nháp với bản đã ghi CVAT.
- [ ] Tác vụ sinh box có mã theo dõi, tiến độ, lỗi và cơ chế chống bấm trùng. Cho phép khôi phục sau F5; giới hạn tài nguyên theo người dùng.
- [ ] Trước khi ghi, hiển thị máy chủ, task/job/track và số thay đổi. Kiểm tra phiên/quyền lại; bảo vệ keyframe thủ công và track khác.
- [ ] Kiểm tra xung đột với bản CVAT mới nhất. Nếu timeout sau khi gửi, đọc lại trạng thái trước khi thử ghi lại. Chỉ báo thành công sau khi đối chiếu dữ liệu đã lưu; cung cấp link tới đúng frame.

## 5. Checklist triển khai và vận hành

| Việc | Tiêu chí hoàn thành |
|---|---|
| [ ] CVAT | Người dùng tự tạo/import task trên máy chủ của nhóm đúng quyền; trình duyệt và backend đều truy cập được. |
| [ ] EgoProp | Đóng gói frontend và backend cùng phiên bản. Có thể phục vụ cùng domain; nếu dùng worker riêng thì API, worker và storage cùng truy cập đúng dữ liệu. |
| [ ] HTTPS và mạng | DNS/TLS hoạt động; reverse proxy chuyển đúng yêu cầu, giới hạn upload và timeout phù hợp; tách endpoint nội bộ. Bản local hiện bind loopback, public cần cấu hình proxy và xác thực tương ứng. |
| [ ] Lưu trữ | Volume bền vững cho scan, metadata, mapping và draft; giới hạn dung lượng; dọn dữ liệu hết hạn; xác minh restart không làm mất draft. |
| [ ] Cấu hình và bí mật | Có file cấu hình mẫu cho CVAT origin, public origin, storage, session, upload và chế độ ghi. Tách cấu hình thật khỏi Git; khóa chế độ ghi cho tới khi test đọc và xác nhận xung đột đạt. |
| [ ] Quan sát | Health/readiness, dung lượng đĩa, upload lỗi, job kẹt, thời gian sinh, lỗi CVAT, log có mã yêu cầu; che credential. |
| [ ] Khôi phục | Sao lưu metadata/cấu hình cần thiết, thử phục hồi và quay lại bản trước; xác định người phụ trách xử lý lỗi và hỗ trợ người test. |
| [ ] Pilot | Deploy staging, mời hai người dùng thử với job riêng, ghi lỗi rồi mới mở link cho nhóm rộng hơn. |

## 6. Bài nghiệm thu trước khi gửi link

| Tình huống | Kết quả phải quan sát được |
|---|---|
| [ ] Máy ngoài mạng phát triển | Mở URL public từ trình duyệt sạch, đăng nhập CVAT của nhóm, tự import task mà không cần cài EgoProp hay extension. |
| [ ] Happy path 41 frame | Trên clip mẫu, tạo job với 7 keyframe tại 0, 5, 10, 15, 20, 25, 40. Upload ZIP và ghép đủ frame; sinh 34 box trong phạm vi giữa các keyframe. |
| [ ] Ghi ngược | Chỉnh frame 28 trong BEV, áp dụng, mở CVAT và tải lại frame 28. Xác nhận thay đổi, bảy keyframe được bảo vệ và track khác giữ nguyên. Lưu bằng chứng trước/sau. |
| [ ] Dataset mới | Thử với ít nhất một scene ngoài bộ demo, không trùng tên track mẫu. Import qua CSV, ghép đúng tên scan; kiểm tra pose có dịch và quay. |
| [ ] Hai cách nhập cùng scene | Với mỗi định dạng gốc được công bố, nhập cùng scene qua metadata và CSV tương đương. So số scan, ID, timestamp, pose trong dung sai số học, ánh xạ job và vị trí box trên BEV. |
| [ ] Metadata gốc lỗi | Thiếu hiệu chuẩn cần thiết, thiếu scan hoặc sai phiên bản: báo tên bản ghi/tệp, hướng xử lý hoặc đường dẫn tới mẫu CSV; giữ nguyên dataset đã import thành công trước đó. |
| [ ] Dữ liệu lỗi | Thiếu scan, trùng ID, sai timestamp, quaternion lỗi, tên file mơ hồ, frame count lệch: chỉ rõ lỗi và chặn kết quả sai. |
| [ ] Phân quyền | Người A/B dùng song song; B không đọc hoặc tải dataset/draft của A qua ID. Tài khoản chỉ đọc xem được theo quyền nhưng không ghi được. |
| [ ] Lỗi giữa chừng | F5 lúc sinh, bấm hai lần, CVAT offline, mất mạng khi áp, sửa track từ tab CVAT khác. Không ghi trùng, không báo thành công nhầm. |
| [ ] Vận hành | Upload vượt quota bị từ chối; restart backend khôi phục đúng phiên/draft theo chính sách; logout và đăng nhập người khác không mở lại dữ liệu người trước. |

**Điều kiện mở public:** có link staging chạy được từ bên ngoài; tất cả bài nghiệm thu liên quan tới dữ liệu thật, cách ly người dùng và ghi về CVAT đã đạt; có hướng dẫn sử dụng, giới hạn hỗ trợ và cách quay lui. Ghi lại phiên bản EgoProp/CVAT, dataset thử, ngày test và người xác nhận.

## 7. Thứ tự làm trong repo và bộ bàn giao

1. **Chốt manifest chung và hai đường nhập.** Làm bộ đọc CSV và adapter metadata theo từng định dạng hỗ trợ; chạy cùng bài test chuyển pose và đối chiếu một frame đã biết. Dùng lại loader trong [scene.py](../src/local_app/scene.py).
2. **Chốt tính đúng của mapping.** Đối chiếu exporter hiện tại trong [export_track.py](../src/cvat/export_track.py); viết test cho trường hợp người dùng đã tạo job trên CVAT trước khi upload dataset.
3. **Làm phiên nhiều người dùng và upload** trước khi mở backend ra mạng. Các điểm bắt đầu là [server.py](../src/local_app/server.py), [service.py](../src/local_app/service.py) và [cvat.py](../src/local_app/cvat.py).
4. **Nối UI vào luồng mới** và giữ chức năng BEV, review, ghi có xác nhận. Tham khảo [kiến trúc web hiện tại](../web/README.md).
5. **Đóng gói và deploy staging**, chạy checklist mục 6, xử lý lỗi rồi phát hành.
6. **Bàn giao cho người test:** URL EgoProp, URL CVAT, cách xin tài khoản và quyền job, mẫu CSV/ZIP, danh sách metadata gốc được hỗ trợ và ví dụ gói cho từng định dạng, ví dụ import task và track, hướng dẫn từ login đến đọc lại frame, giới hạn dữ liệu, cách xóa dataset và kênh báo lỗi. Phía quản trị nhận thêm cấu hình triển khai, quota, quy trình backup/rollback và kết quả nghiệm thu.

<a id="zip-goc"></a>

## 8. Kế hoạch nhận ZIP gốc cho người đã có job và người chưa có job

**Mục tiêu bàn giao.** Người test bắt đầu với một ZIP chứa `samples.jsonl`, `calibration.json` và các scan PCD. Họ có thể đi từ ZIP đến BEV bằng trình duyệt, kể cả khi chưa tạo job CVAT. Việc tạo task và gán keyframe trên CVAT vẫn do người dùng thực hiện.

**Tiến độ.** Backend đã có bộ đọc ban đầu cho schema v1.2.1, tách scan theo LiDAR và tạo ZIP PCD theo manifest. API upload đang yêu cầu task/job. Màn hình chuẩn bị dataset trước khi có job, thao tác tải gói CVAT theo quyền tài khoản và bước quay lại gắn job còn chờ tích hợp. Các bước A và B bên dưới là luồng cần nghiệm thu.

**Clip đối chiếu.** ZIP mẫu có 200 bản ghi thời gian và 40 scan thực của `top_left`. Khi thử luồng A, ghi riêng số mốc metadata, số scan có pose và số frame khớp trong job. Khi thử luồng B, kiểm tra một lần upload có thể phục vụ cả xuất PCD và mở lại dataset sau khi tạo job. Ghi ID phiên bản dataset, cảm biến, job/track và kết quả đọc lại một frame đã chỉnh vào biên bản thử.

### A. Thao tác khi đã có job CVAT

1. Đăng nhập EgoProp, chọn **Tôi đã có job CVAT**, dán link job 3D mà tài khoản được phép đọc.
2. Tải ZIP gốc hoặc chọn dataset đã nhập. Xem các LiDAR thực sự có scan; nếu có nhiều cảm biến, chọn cảm biến tương ứng với dữ liệu đã đưa vào CVAT.
3. Xem riêng số mốc metadata, số scan có pose và số frame ghép được **trong phạm vi job**. Đối chiếu ba dòng đầu, giữa, cuối gồm số frame CVAT, tên scan nguồn và timestamp. Nếu thiếu hoặc trùng, xem frame bị lỗi và sửa lựa chọn trước khi mở.
4. Chọn track đã có ít nhất hai keyframe, xác nhận **Mở scene trên BEV**. Nếu job chưa có track, lưu dataset và quay lại CVAT để vẽ. Sau khi sinh box, kiểm tra một frame giữa hai keyframe, chỉnh thử, xác nhận ghi và tải lại frame đó trên CVAT.

### B. Thao tác khi mới chỉ có ZIP

1. Đăng nhập EgoProp, chọn **Tôi chưa có job CVAT**. Tải ZIP gốc, chọn LiDAR và kiểm tra số scan cùng khoảng thời gian. Lúc này giao diện hiển thị **Chờ gắn job**.
2. Tải **cvat-scans.zip** do EgoProp tạo từ đúng tập scan đã chọn. Trên CVAT, tạo task 3D, thêm label phù hợp (ví dụ `car`), import ZIP này và mở job.
3. Vẽ cùng một đối tượng trên một cuboid track ở ít nhất hai frame rồi lưu. Sao chép link job và quay lại EgoProp.
4. Trong dataset đang chờ, dán link job, kiểm tra kết quả ghép và chọn track để mở BEV như ở A. Khi quay lại sau F5 hoặc đăng nhập lại cùng tài khoản, có thể chọn dataset đã chuẩn bị và tiếp tục từ bước gắn job.

### C. Checklist triển khai theo thứ tự

| Thứ tự | Việc cần làm | Đầu ra kiểm tra được |
|---|---|---|
| 1 | [ ] Tách nhập dataset khỏi ghép job trong `src/local_app/datasets.py` và `server.py`. | Upload trả ID dataset thuộc tài khoản và bản tóm tắt. Xem trước ánh xạ, chọn track và mở BEV là các thao tác sau khi có job. Luồng CSV, OpenScene và nuScenes đang dùng vẫn chạy. |
| 2 | [ ] Nhận diện bộ metadata theo nội dung và phiên bản. Tìm cùng thư mục gốc của hai tệp metadata, kể cả khi ZIP có thư mục bao ngoài. | Liệt kê số scan có thật theo từng LiDAR. Đọc JSONL và PCD cần dùng; bỏ qua ảnh, nhãn và Parquet không dùng trong schema này. Duy trì kiểm tra đường dẫn và giới hạn ZIP trước khi đọc. |
| 3 | [ ] Ghép scan với đúng bản ghi theo đường dẫn và timestamp. Từ `ego_pose` và hiệu chuẩn của cảm biến đã chọn, tính pose của hệ chứa điểm. | Với clip mẫu, dùng `T_odom_from_base × T_base_from_sensor`; đọc quaternion nguồn theo `xyzw`, đổi ns sang µs. Phát hiện thiếu pose/hiệu chuẩn, sai hệ điểm, trùng ID hoặc timestamp. Mốc metadata không có PCD được thống kê riêng. |
| 4 | [ ] Tạo gói CVAT chỉ gồm các PCD đã chọn, đặt tên ổn định theo thời gian và lưu bảng đối chiếu cùng phiên bản dataset/cảm biến. | Với clip mẫu, tên xuất có tiền tố nhận diện dataset và cảm biến, cùng số thứ tự từ `000000` đến `000039`. Mỗi tên truy ngược được scan nguồn, ID và timestamp. Tải lại cùng phiên bản cho cùng ánh xạ. |
| 5 | [ ] Dùng chung bước xem trước cho A và B. Hỗ trợ job dùng tên scan nguồn hoặc tên do EgoProp xuất, kiểm tra offset và frame filter. | Từng frame của job ghép đúng một scan. Nếu người dùng đã tự đổi tên ngoài hai quy ước, chỉ rõ các tên chưa khớp và hướng dẫn dùng bảng đối chiếu hoặc gói xuất. Số lượng bằng nhau chưa đủ để mở BEV. |
| 6 | [ ] Bổ sung hai lựa chọn sau đăng nhập trong `web/dist/task.html` và `task.js`. Nối phần xác nhận với workspace hiện tại. | A mở được job trước khi chọn ZIP. B tải được gói CVAT trước khi có link job. Cả hai dùng lại dataset, chọn track và giữ xác nhận trước khi ghi CVAT. |
| 7 | [ ] Kiểm tra quyền cho upload, xem lại, tải gói, gắn job và mở bản nháp. Xử lý tải lỗi và bấm thử lại. | Dataset/gói tải thuộc tài khoản đã nhập, job thuộc đúng máy chủ CVAT và có quyền truy cập. Upload hỏng không tạo dataset sẵn sàng; chuẩn bị gói hoặc xem trước không ghi annotation. |

### D. Nghiệm thu trước khi đánh dấu hoàn thành

- [ ] **A — Job có sẵn.** Dùng job chứa đủ 40 scan cùng cảm biến. Đọc được 200 mốc, 40 scan và ghép 40/40 frame. Kiểm tra tên, timestamp và vị trí box tại các keyframe. Thử thêm job con chỉ bao phủ một phần clip.
- [ ] **B — Trình duyệt sạch, chưa có job.** Upload ZIP gốc đúng một lần. Tải gói 40 PCD, tự import CVAT, lưu một track, F5 EgoProp, gắn job và mở được frame 0–39. Người test hoàn thành bằng trình duyệt.
- [ ] **Cùng kết quả.** So A và B với cách chuyển CSV tham chiếu trên cùng clip và cùng keyframe. ID nguồn, timestamp và ánh xạ tương ứng phải khớp; ghi lại dung sai và đối chiếu ma trận pose cùng vị trí box trên BEV.
- [ ] **Dữ liệu khác và lỗi.** Thử clip cùng schema có số scan khác; nhiều cảm biến; thiếu hiệu chuẩn; hai tên scan mơ hồ; job sai scene dù có cùng số frame. Kiểm tra thông báo chỉ rõ nguyên nhân và có thể chọn lại dataset hoặc job.
- [ ] **Ghi thật và phân quyền.** Trên job thử, chỉnh một box rồi đọc lại đúng frame trong CVAT. Kiểm tra keyframe được bảo vệ và tài khoản B không thể tải gói của A. Ghi phiên bản ứng dụng, ID job/track, số scan ghép và ảnh trước/sau.
