# Benchmark moving-vehicle với CVAT Track

Một track xe qua 41 khung OpenScene. Cả năm phương pháp nhận cùng bộ keyframe lấy từ nhãn tham chiếu theo từng khoảng 0,5 / 1 / 2 / 4 / 8 giây. Kết quả gồm cả ngưỡng strict và loose.

- [Bảng kết quả đầy đủ](moving-vehicle-with-cvat.csv)
- [Phiên bản và SHA-256 mã nguồn CVAT](moving-vehicle-cvat-meta.json)
- [Script đối chứng](compare_moving_vehicle_cvat.py)

Ở khoảng 4 giây, EgoProp C đạt strict ở 30/35 box tự sinh và CVAT Track đạt 4/35. Đối chứng chạy routine nội suy cuboid 3D của backend CVAT 2.81.0 offline. Kết quả đo hình học trên một track. Thời gian thao tác được đo riêng theo T16.

## Tái tạo

Chuẩn bị thư mục scene có manifest.json và gt.json theo T02. Từ gốc repo, dùng thư mục đầu ra mới.

```powershell
$py = ".\.venv\Scripts\python.exe"
$scene = "results/t10-input/moving-vehicle"
$out = "results/benchmark-moving-vehicle-cvat-rerun"
& $py scripts/run_propagation.py --data data/openscene --manifest "$scene/manifest.json" --gt "$scene/gt.json" --benchmark --out "$out/egoprop"
curl.exe -fsSL https://raw.githubusercontent.com/cvat-ai/cvat/v2.81.0/cvat/apps/dataset_manager/annotation.py -o "$out/cvat-v2.81.0-annotation.py"
& $py handoffs/T22/compare_moving_vehicle_cvat.py $out $scene
```
