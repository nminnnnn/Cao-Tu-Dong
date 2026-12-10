# EgoProp · Nghiệm thu Quick Tour V1

Trong Review Workspace, bấm **? → Bắt đầu hướng dẫn**. Khi chưa mở scene, tour có ba bước về cài đặt, BEV và workflow. Khi scene đã mở, tour có tối đa tám bước. Các mục bị ẩn được lọc theo giao diện thực tế. Có thể dùng mũi tên để đi tới/lùi, Tab để chọn nút, hoặc Escape để thoát. Nút **Phím tắt** trong màn hình chào mở bảng phím tắt hiện có.

## Phạm vi và mã nguồn

| Tệp | Vai trò |
|---|---|
| [review.html](../web/dist/review.html) | Nút trợ giúp, dialog chào và điểm vào bảng phím tắt |
| [workspace-guide.js](../web/dist/workspace-guide.js) | Nội dung theo scene, tiến trình tour, khóa tương tác nền và khôi phục focus |
| [workspace-guide.css](../web/dist/workspace-guide.css) | Giao diện sáng/tối, mobile và hiệu ứng tôn trọng reduced motion |
| [review.js](../web/dist/review.js) | Tạm dừng phát, khóa phím nghiệp vụ và bảo toàn draft khi chuyển focus sang guide |
| [Driver.js 1.14.0](../web/dist/vendor/driver-1.14.0/LICENSE) | Bản JS/CSS đóng gói cục bộ, kèm giấy phép MIT |
| [browser-smoke.cjs](../tests/browser-smoke.cjs) | Kiểm thử trên Edge với CVAT mô phỏng và chụp ảnh |

Workspace dùng HTML/CSS/JavaScript tĩnh. Modal dùng phần tử dialog và CSS của ứng dụng. Driver.js được lấy từ gói npm đã ghim phiên bản, đưa trực tiếp vào thư mục tài nguyên web. Cách này phù hợp với server local hiện có và dùng được ngoại tuyến sau khi trang đã tải. Thực hành demo dành cho người dùng là giai đoạn riêng. Fixture trong tests dùng cho QA.

## Bằng chứng

- [Màn hình chào tối](../results/egoprop-browser/guide-welcome.png) · [Màn hình chào sáng](../results/egoprop-browser/guide-welcome-light.png) · [Hoàn tất](../results/egoprop-browser/guide-done.png)
- [Workflow](../results/egoprop-browser/guide-workflow.png) · [Timeline](../results/egoprop-browser/guide-timeline.png) · [Inspector](../results/egoprop-browser/guide-inspector.png) · [Áp dụng](../results/egoprop-browser/guide-apply.png)
- [Spotlight Timeline trên mobile](../results/egoprop-browser/guide-mobile-light.png)

Ảnh được tạo bởi smoke test trong thư mục results của máy chạy. Bài test ghi nhận mọi request tới /api/ trong lúc chạy tour, so sánh frame, bước workflow, camera, trạng thái edit và revision trước/sau, rồi kiểm tra việc gỡ overlay và inert. Cả hai tour hoàn tất khi Playwright đặt trình duyệt ở chế độ offline. Đợt kiểm tra trên phiên đã sinh prediction mở/thoát 10 lần. Bộ smoke tiếp tục kiểm tra sinh 35 đề xuất, chỉnh box, áp dụng và đọc lại trên dịch vụ mô phỏng.

## Đối chiếu đặc tả

| Mục | Trạng thái | Cơ sở hoặc giới hạn |
|---|---|---|
| A01–A05 | Đạt | Một nút ?, tour theo ngữ cảnh, bảng phím tắt, X, Để sau, hoàn tất và quay về ô đang chỉnh |
| A06 | Đạt một phần | Mở theo yêu cầu. Có điều kiện khóa khi bận, đang sinh box và ghi dữ liệu. Chưa chủ động gây mọi tình huống tranh chấp để thử |
| A07 | Đạt một phần | Dialog có giới hạn chiều cao và cuộn nội bộ. Chưa thử tất cả chiều cao cửa sổ |
| B01–B05 | Đạt trong các kích thước đã thử | Một spotlight, popover và bộ đếm riêng. Đã thử tiến/lùi, thoát, hoàn tất, chuyển desktop sang mobile |
| B06–B08 | Đạt một phần | Lọc đích ẩn, cập nhật khi resize/scroll, skip khi thiếu. Chưa mô phỏng xóa bất ngờ node đang được giới thiệu hoặc mọi mức browser zoom |
| B09–B12 | Đạt | Kiểm tra tour ba bước, tour tám bước, diễn giải K/M theo workspace và theo dõi request kể cả bước Áp dụng |
| C01–C10 | N/A | Chế độ thực hành với phiên demo riêng nằm ngoài bản Quick Tour |
| D01–D06 | Đạt | Kiểm tra snapshot trước/sau, phím nghiệp vụ, bảo toàn draft, 0 request API trong hai tour; bộ smoke kiểm tra luồng xác nhận sau tour |
| D07 | Đạt một phần | Có cleanup khi pagehide. Chưa thử chuyển route cưỡng bức đúng lúc popover đang chuyển bước |
| D08–D09 | Đạt một phần | Mười lần mở/thoát cho kết quả đúng về focus, DOM và frame. Chưa đo heap/listener bằng profiler |
| D10 | Đạt | Module guide giữ tiến trình trong bộ nhớ và không có lệnh lưu preference hoặc ghi log dữ liệu người dùng |
| E01–E04 | Đạt trong phạm vi bản này | Kiểm tra modal, nội dung chuyển bước và hình minh họa tĩnh bằng ảnh thật từ Edge |
| E05 | Đạt | Ảnh màn hình tối, sáng và mobile |
| E06 | Đạt một phần | Workspace hiện có kiểm thử nhiều viewport. Riêng guide đã kiểm tra desktop 1366×768 và mobile 390×844; chưa kiểm tra browser zoom vật lý 125% và 150% |
| E07 | Đạt | Kiểm thử tiến/lùi và mở/thoát lặp lại trong chế độ reduced motion |
| E08 | Đạt một phần | Có tên truy cập, focus và điều hướng bàn phím. Chưa thử trực tiếp với NVDA hoặc Narrator |
| F01–F05 | Đạt trong smoke test | Kiểm tra workflow, Timeline, thao tác chỉnh, camera và request khi tour hoạt động |
| F06 | Đạt | Phần thay đổi giới hạn ở UI workspace và kiểm thử trình duyệt |
| F07–F08 | Đạt trong các kiểm tra đã chạy | Kiểm tra cú pháp, đóng gói, pytest, smoke và lỗi JavaScript trên trang |
| F09 | Chưa đo | Chưa có benchmark CPU, FPS hoặc bộ nhớ trước/sau |
| F10 | Đạt | Fixture cục bộ và CVAT mô phỏng |

## Kiểm thử và build

- Edge headless qua node tests/browser-smoke.cjs và tests/serve_local_app_fixture.py, với EGOPROP_TEST_PORT trỏ tới cùng cổng loopback. Kết quả đạt.
- Python qua pytest -q -p no:cacheprovider --basetemp với một thư mục mới trong results. Kết quả **146 passed**. Lần chạy trước có một lỗi quyền Windows khi thay tệp trạng thái fixture; lần chạy lại toàn bộ đã đạt.
- Kiểm tra cú pháp bằng node --check cho workspace-guide.js, review.js và browser-smoke.cjs. Kiểm tra diff bằng git diff --check.
- Đóng gói bằng scripts/package_web_extension.py --out results/egoprop-guide-build. Script đóng gói landing page và extension. Quick Tour được server local phục vụ từ web/dist và được xác minh qua bài smoke trên workspace.
