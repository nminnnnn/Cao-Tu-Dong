# tuat-thinh

Dự án N1-02B đề xuất cuboid 3D qua các frame LiDAR của nuScenes để giảm công chỉnh nhãn trên CVAT.

## Cây thư mục

```text
tuat-thinh/
├── configs/           # Cấu hình chuỗi dữ liệu và thí nghiệm
├── data/              # Dữ liệu nuScenes trên máy
├── docs/              # Kế hoạch, quy ước tọa độ và hướng dẫn review
├── results/           # Kết quả chạy trên máy
├── scripts/           # Script đọc dữ liệu và chạy pipeline
├── src/
│   ├── propagation/   # Copy box, bù ego-pose và nội suy giữa keyframe
│   ├── cvat/          # Chuyển đổi cuboid để import và export
│   └── evaluation/    # So sánh với nhãn chuẩn và tổng hợp công chỉnh tay
└── tests/             # Kiểm tra tọa độ, yaw và tính liên tục của ID
```

Repo hiện là khung thư mục cho nhóm. Mốc đầu tiên là so sánh copy box và bù ego-pose trên cùng một xe đỗ, sau đó bổ sung nội suy cho xe di chuyển. Git bỏ qua dữ liệu và kết quả chạy cục bộ trong `data/` và `results/`.