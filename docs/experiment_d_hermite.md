# Thử nghiệm D — nội suy cong qua nhiều keyframe (08/12)

**Người làm** Nguyễn Minh Triết (với AI hỗ trợ). **Cần duyệt** Đào Bình An (chủ phần nội suy, T09) và Nguyễn Hữu Thịnh.

## Vì sao

Với C, xe đứng yên gần như không sai (0–0,3% ở 1–4 s), nên ego-pose đúng. Lỗi tập trung ở xe đang chạy: 9,0% ở 1 s, 36,2% ở 2 s, 56,0% ở 4 s (ô tô, ngưỡng strict). Ở 2 s, xe dưới 1 m/s sai 6,9%, còn xe 1–3, 3–8 và trên 8 m/s sai 59,5%, 72,7% và 59,2%. Lỗi không tăng đều theo tốc độ, và điểm LiDAR cũng xác nhận phần lớn box sai thật sự lệch. Vậy nguyên nhân là đường thẳng giữa hai keyframe không theo kịp khi xe tăng/giảm tốc hoặc rẽ, không phải lỗi toạ độ hay timestamp.

## Cách làm

D = bù ego-pose như C, rồi nội suy x, y và yaw trong hệ global bằng đường cong Hermite bậc ba. Hướng tiếp tuyến tại mỗi keyframe lấy theo hai keyframe kề bên (Catmull-Rom, cho phép timestamp không đều); ở hai đầu track lấy một phía. z vẫn nội suy thẳng như C vì độ cao nhãn dao động.

- Chỉ dùng keyframe và ego-pose, không dùng GT trung gian.
- Track chỉ có hai keyframe thì D trùng hệt C (có test).
- Với vận tốc tăng đều và keyframe cách đều, D đúng chính xác; C lệch a·h²/8 (có test).
- D là phương pháp **thử nghiệm**: `METHODS` vẫn là A/baseline/B/C để BEV, demo 41 frame và biểu đồ T22 không đổi. Muốn chạy D phải ghi `--method D`.
- Chỉ thử đúng một biến thể này, chọn trước khi chạy. Không có tham số nào để chỉnh.

Code: `hermite_between_keyframes` và nhánh `method == "D"` trong `src/propagation/methods.py`; test ở cuối `tests/test_propagation_methods.py`.

## Kết quả trên 4 đoạn OpenScene

Ô tô, ngưỡng strict, tỉ lệ box sai nếu không review. Cùng keyframe, cùng box với C.

| Keyframe cách | Đứng yên C → D | Đang chạy C → D | Lệch tâm trung vị, đang chạy C → D |
|---|---|---|---|
| 1 s | 0 → 0% | 9,0 → 6,3% | 0,083 → 0,057 m |
| 2 s | 0 → 0% | **36,2 → 16,0%** | 0,172 → 0,103 m |
| 4 s | 0,3 → 0,3% | 56,0 → 48,4% | 0,394 → 0,260 m |
| 8 s | 0,9 → 0,5% | 66,6 → 68,7% | 0,943 → 0,871 m |

- Ở 2 s, D tốt hơn C ở cả 4 đoạn (ví dụ ego-turn 45,7 → 22,1%, moving-vehicle 40,8 → 18,3%). Trên 3.018 cặp box ô tô cùng vị trí, D gần GT hơn C trên 0,1 m ở 845 box và xa hơn ở 55 box.
- Ở 2 s, xe 3–8 m/s: 72,7 → 28,8%; xe trên 8 m/s: 59,2 → 24,8%.
- Ở 8 s, D không tốt hơn: keyframe quá thưa để đường cong đoán đúng.
- Người đi bộ: gần như không đổi (ví dụ 2 s: 20,8 → 21,0%), vì lỗi của người đi bộ chủ yếu là yaw dao động, không phải quỹ đạo.

## Cảnh báo T15 v2 chưa tận dụng được D

Tỉ lệ phải review của ô tô ở 2 s chỉ giảm 55,3 → 54,2%, dù box sai giảm 29,9 → 13,2%. Lý do: `motion_mismatch` so box với các đường thẳng qua keyframe, nên box của D càng bám đường cong thì càng bị báo vàng. Đổi luật này cho D là một quyết định mới sau khi đã thấy kết quả; cần thống nhất trong nhóm và kiểm chứng trên dữ liệu khác trước khi dùng để báo số.

## Tái tạo

```powershell
.\.venv\Scripts\python.exe scripts/run_t15.py --input results/openscene --data data/openscene --method C D --out results/t15-cd
```

Kết quả 08/12 trên máy Triết: `results/t15v2-withD/` (gộp lần chạy v2 của A/baseline/B/C với lần chạy D, chạy tách theo đoạn vì giới hạn 180 s mỗi lệnh). Số box của D bằng số box của C (45.982). Metric cảnh báo: `results/t15v2-withD/metrics-v2/`.

## Giới hạn

- Một log, nhãn tự động nuPlan, 4 đoạn. Chưa thử trên nuScenes.
- D chưa có trong BEV, CVAT export và đường cong T22; thêm vào đó cần sửa các script đang cố định A/B/C/baseline.
- Đường cong cần ít nhất ba keyframe mới khác C; ở đầu và cuối track D vẫn gần như thẳng.
