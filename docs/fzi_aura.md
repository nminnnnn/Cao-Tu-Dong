# Clip đô thị FZI-AURA v1.0.1

Scene train `2025-06-11-12-27-55|20` nằm trong block 99. Metadata phân loại đường là `urban`. Clip dùng 40 frame nhãn 2 Hz, từ frame gốc 0 đến 195, cách nhau 0,5 giây. Thời gian từ nhãn đầu tới nhãn cuối là 19,5 giây. Mỗi frame có 8 camera và dùng LiDAR `top_left` đã bù chuyển động. Xe mục tiêu `car:24` có nhãn trên cả 40 frame.

## Tải trên Windows

Các lệnh PowerShell dưới đây dùng revision [b1ae661](https://huggingface.co/datasets/fzi-forschungszentrum-informatik/FZI-AURA/tree/b1ae66116af1fc7d923a39537e4382e591b60cc7) của bản phát hành v1.0.1. Revision này có manifest archive dưới `metadata/v1.0` và `chunks/v1.0`. Ba archive của block chiếm khoảng 2,61 GB. Giữ môi trường SDK riêng vì các dependency của SDK và repo có thể chọn phiên bản NumPy khác nhau.

```powershell
py -3.12 -m venv data/fzi-aura-env
$python = 'data/fzi-aura-env/Scripts/python.exe'
& $python -m pip install 'fzi-aura==1.0.1'

$root = 'data/fzi-aura'
$revision = 'b1ae66116af1fc7d923a39537e4382e591b60cc7'
$url = "https://huggingface.co/datasets/fzi-forschungszentrum-informatik/FZI-AURA/resolve/$revision"
New-Item -ItemType Directory -Force $root | Out-Null
$downloads = @(
    @{remote='metadata/v1.0/dataset.json'; file='dataset.json'},
    @{remote='chunks/v1.0/train/base_keyframes/block-000099/train-base-keyframes-block-000099-part-000000.tar'; file='train-base.tar';
      sha='f8f536850bb560969dbe6d37f983f4b02f08ac51e64c1053fa35db6d748c1ced'},
    @{remote='chunks/v1.0/train/camera_keyframes/block-000099/train-camera-keyframes-block-000099-part-000000.tar'; file='train-camera.tar';
      sha='ac3eeff686abe71742ff94b87ed5824ed45fd4d4454edd705ccedf835e98b8bf'},
    @{remote='chunks/v1.0/train/lidar_motion_compensated_keyframes/block-000099/train-lidar-motion-compensated-keyframes-block-000099-part-000000.tar.xz'; file='train-lidar.tar.xz';
      sha='a0a3a34ea4aea740ec8e0d30c9bf50c987d32c7f0e14f76f1f6838eb8f440502'}
)
foreach ($item in $downloads) {
    $path = Join-Path $root $item.file
    curl.exe --fail --location --retry 2 "$url/$($item.remote)" -o $path
    if ($LASTEXITCODE -ne 0) { throw "Tải thất bại $path" }
    if ($item.sha -and (Get-FileHash -LiteralPath $path).Hash -ne $item.sha) {
        throw "Sai SHA-256 $path"
    }
}

$scene = 'scenes/2025-06-11-12-27-55_20'
tar -xf "$root/train-base.tar" -C $root "$scene/scene.json" "$scene/samples.jsonl" "$scene/calibration.json" "$scene/labels/boxes_3d.jsonl" "$scene/ego/poses.parquet" "$scene/ego/vehicle_signals.parquet"
if ($LASTEXITCODE -ne 0) { throw 'Giải nén metadata thất bại' }
tar -xf "$root/train-camera.tar" -C $root "$scene/camera/"
if ($LASTEXITCODE -ne 0) { throw 'Giải nén ảnh thất bại' }
tar -xf "$root/train-lidar.tar.xz" -C $root "$scene/lidar/motion_compensated/top_left/"
if ($LASTEXITCODE -ne 0) { throw 'Giải nén LiDAR thất bại' }
```

Để dùng adapter với môi trường SDK riêng, cài thêm `pyquaternion==0.9.9` cho các module hình học dùng chung của repo. Sau đó chạy từ thư mục gốc.

```powershell
& $python -m pip install 'pyquaternion==0.9.9'
$out = 'results/fzi-aura-urban'
& $python scripts/run_fzi_aura_demo.py --data $root --scene '2025-06-11-12-27-55|20' --track 'car:24' --out $out
.\.venv\Scripts\python.exe scripts/run_propagation.py --data $root --manifest "$out/manifest.json" --gt "$out/gt.json" --benchmark --out "$out/benchmark"
```

## Định dạng và tọa độ

Adapter dùng `odom` của scene làm `global` và `base_link` làm `ego`. `global_from_lidar` là tích của pose `T_odom_from_base_link` với calibration `T_base_link_from_lidar`. Tâm và quaternion của nhãn được đổi từ `base_link` sang `odom` trước khi lấy yaw quanh +Z và chuẩn hóa góc. Cuboid của repo lưu yaw nên roll và pitch của nhãn chỉ tham gia vào phép đổi hệ. Adapter giữ thứ tự kích thước length, width, height và ánh xạ lớp `car` sang `vehicle.car` để dùng ngưỡng chấm hiện có. Các đường dẫn ảnh và PCD trong manifest tương đối với `--data`.

Pipeline OpenScene hiện tại cũng xuất manifest và GT ở hệ global. Khác ở đầu vào pose và hướng box: OpenScene có sẵn ma trận LiDAR→global để đối chiếu với tích pose và calibration, và nhãn đầu vào đã dùng yaw. Benchmark nhận trực tiếp cặp JSON từ adapter. Viewer BEV và luồng CVAT của repo có các nhánh dành riêng cho dataset; hướng dẫn này kiểm chứng đường chạy propagation.

[Quy ước tọa độ FZI-AURA](https://github.com/fzi-forschungszentrum-informatik/fzi-aura-sdk/blob/main/docs/coordinate-systems.md)
