"use strict";

function createWorkspaceGuide({hasScene, blocked, pause, shortcuts}) {
  const help = document.querySelector('#help-button');
  const dialog = document.querySelector('#workspace-guide');
  const title = dialog.querySelector('h2');
  const intro = dialog.querySelector('p');
  const start = dialog.querySelector('#guide-start');
  let mode = 'closed';
  let tour = null;
  let returnFocus = help;
  let background = [];
  let steps = [];
  let completed = false;

  const settingsStep = ['#settings-button', 'Cài đặt job và dữ liệu', 'Mở bánh răng → Hướng dẫn cài đặt để xem cách chọn job, dataset tải lên và track tương ứng. Trong Hiển thị và thao tác, bạn có thể đổi lớp LiDAR, Box hoặc bật Follow.', 'bottom'];
  const overview = [
    ['.step-scroll', 'Quy trình 1–4', 'Chỉnh box nếu cần, sinh các box trung gian, xét duyệt rồi áp dụng vào CVAT. Bạn có thể quay lại bước chỉnh sửa bất cứ lúc nào.', 'bottom'],
    settingsStep,
    ['#corner-edit', 'Chỉnh sửa box', 'Bật chế độ chỉnh sửa để kéo box trên BEV hoặc nhập tọa độ, góc quay và kích thước. Bản chỉnh được lưu trong phiên.', 'bottom'],
    ['#bev', 'Quan sát LiDAR từ trên cao', 'Dùng con lăn để zoom và kéo nền để di chuyển camera. Nhấn F khi có box để căn khung nhìn vào đối tượng.', 'right'],
    ['.timeline-panel', 'Dùng box thủ công làm keyframe', 'Chọn ô M của frame muốn dùng, chờ BEV tải xong rồi nhấn K. Khi ô đổi thành K, box đã được chọn làm mốc. Nhấn K lần nữa để bỏ chọn. Bạn cũng có thể tích frame trong tab Track.', 'top'],
    ['#generate', 'Sinh box giữa các keyframe', 'Chọn ít nhất hai mốc K của cùng một xe rồi bấm bước 2. Ví dụ muốn sinh đến frame 40, hãy kiểm tra ô 40 có chữ K. Nếu chỉ chọn đến 15, quá trình sinh dừng tại 15.', 'bottom'],
    ['.timeline-panel', 'Đọc thanh tin cậy', 'K màu Cyan đánh dấu keyframe được chọn. M màu Rose đánh dấu box thủ công ngoài tập keyframe đang chọn. Trỏ chuột hoặc dùng Tab trên từng ô để xem nguồn, trạng thái lưu và QC. Các ô vàng hoặc đỏ giúp bạn chọn frame cần kiểm tra trước.', 'top'],
    ['.inspector-menu', 'Xem chi tiết trong Inspector', 'Mở menu để xem thông số Box, thông tin Track hoặc dữ liệu của frame. Trong lúc xét duyệt, bạn vẫn có thể chỉnh trực tiếp box đang xem.', 'left'],
    ['.playback-controls', 'Di chuyển qua chuỗi frame', 'Nhấn ← hoặc → để đi một frame, giữ Shift để đi năm frame. Space phát hoặc dừng. Nhấn N hoặc W tới cảnh báo tiếp theo, B quay về cảnh báo trước.', 'top'],
    ['#finish-export', 'Áp dụng vào CVAT', 'Khi làm việc thật, hãy kiểm tra job, track và phạm vi ghi trong hộp xác nhận. Sau khi ghi, EgoProp đọc lại kết quả để xác minh.', 'bottom']
  ];
  const setup = [
    settingsStep,
    ['#empty-view', 'Mở khung nhìn BEV', 'Sau khi dữ liệu được tải, box và các điểm LiDAR sẽ xuất hiện tại đây. Bạn có thể mở lại hướng dẫn để xem cách sử dụng Timeline.', 'top'],
    overview[0]
  ];

  function visible(element) {
    return element && element.getClientRects().length && element.offsetWidth && element.offsetHeight;
  }
  function updateAvailability() {
    help.disabled = blocked();
    help.title = help.disabled ? 'Hướng dẫn sẽ khả dụng khi thao tác hiện tại kết thúc.' : 'Hướng dẫn sử dụng EgoProp';
  }
  function restoreFocus() {
    (returnFocus.isConnected && !returnFocus.disabled ? returnFocus : help).focus({preventScroll:true});
  }
  function showDialog(done = false) {
    mode = done ? 'done' : 'welcome';
    title.textContent = done ? 'Đã hoàn tất hướng dẫn' : 'Làm quen với workspace';
    intro.textContent = done ? 'Bạn có thể mở lại hướng dẫn từ nút ? bất cứ lúc nào.' :
      hasScene() ? 'Khám phá cách chỉnh box, đọc Timeline và áp dụng kết quả vào CVAT ngay trên giao diện đang mở.' :
      'Tìm hiểu cách chọn track và bộ dữ liệu để mở khung nhìn LiDAR cho job của bạn.';
    if (!done) intro.textContent += ' Khi xem hướng dẫn, bấm vùng bên ngoài thẻ để sang bước tiếp theo.';
    const available = typeof window.driver?.js?.driver === 'function';
    if (!done && !available) intro.textContent = 'Chưa tải được hướng dẫn tương tác. Bạn có thể xem phím tắt hoặc đóng cửa sổ này để tiếp tục.';
    start.disabled = !done && !available;
    start.textContent = done ? 'Trở về workspace' : 'Bắt đầu hướng dẫn';
    dialog.querySelector('#guide-later').hidden = done;
    dialog.showModal();
    (start.disabled ? dialog.querySelector('#guide-shortcuts') : start).focus({preventScroll:true});
  }
  function dismiss() {
    mode = 'closed';
    if (dialog.open) dialog.close();
    restoreFocus();
  }
  help.addEventListener('pointerdown', event => {
    // Opening Help must not blur an edited numeric input before the guide owns focus.
    if (document.activeElement.closest('#box-edit-form')) event.preventDefault();
  });
  help.addEventListener('click', () => {
    if (blocked() || mode !== 'closed' || document.querySelector('dialog[open]')) return;
    returnFocus = document.activeElement.closest('#box-edit-form') ? document.activeElement : help;
    mode = 'welcome';
    pause();
    showDialog();
  });
  dialog.querySelectorAll('[data-guide-close]').forEach(button => button.onclick = dismiss);
  dialog.addEventListener('cancel', event => { event.preventDefault(); dismiss(); });
  dialog.querySelector('#guide-shortcuts').onclick = () => {
    dialog.close();
    mode = 'shortcuts';
    const shortcutDialog = document.querySelector('#shortcut-help');
    shortcutDialog.addEventListener('close', dismiss, {once:true});
    shortcuts();
  };
  function move(delta) {
    const index = tour.getActiveIndex() + delta;
    if (index >= steps.length) {
      completed = true;
      tour.destroy();
    } else if (index >= 0) {
      tour.moveTo(index);
    }
  }
  function keydown(event) {
    if (mode !== 'tour') return;
    if (event.key === 'Tab') {
      const buttons = [...document.querySelectorAll('.egoprop-tour button')].filter(b => visible(b) && !b.disabled);
      if (buttons.length) {
        const next = (buttons.indexOf(document.activeElement) + (event.shiftKey ? -1 : 1) + buttons.length) % buttons.length;
        buttons[next].focus();
      }
    } else if (event.key === 'Escape') tour.destroy();
    else if (event.key === 'ArrowRight') move(1);
    else if (event.key === 'ArrowLeft') move(-1);
    else return;
    event.preventDefault();
    event.stopImmediatePropagation();
  }
  function reposition() {
    if (!tour) return;
    const index = tour.getActiveIndex();
    if (!Number.isInteger(index)) return;
    if (!visible(tour.getActiveElement())) {
      const remaining = steps.filter(step => visible(step.element));
      if (!remaining.length) { tour.destroy(); return; }
      steps = remaining;
      tour.setSteps(steps);
      tour.moveTo(Math.min(index, steps.length - 1));
    } else {
      tour.refresh();
    }
  }
  function endTour() {
    document.removeEventListener('keydown', keydown, true);
    document.removeEventListener('scroll', reposition, true);
    window.removeEventListener('resize', reposition);
    background.forEach(el => { el.inert = false; });
    background = [];
    tour = null;
    steps = [];
    if (completed) showDialog(true);
    else dismiss();
  }
  function beginTour() {
    if (mode === 'done') { dismiss(); return; }
    if (mode !== 'welcome' || blocked()) return;
    steps = (hasScene() ? overview : setup).map(([selector, title, description, side]) => ({
      element: document.querySelector(selector), popover:{title, description, side}
    })).filter(step => visible(step.element));
    if (!steps.length) { dismiss(); return; }
    mode = 'tour';
    dialog.close();
    background = [...document.body.children].filter(el => !el.inert && !['SCRIPT','STYLE','LINK'].includes(el.tagName));
    background.forEach(el => { el.inert = true; });
    completed = false;
    tour = window.driver.js.driver({
      steps, popoverClass:'egoprop-tour', animate:!matchMedia('(prefers-reduced-motion: reduce)').matches,
      duration:180, scrollIntoView:false, skipMissingElement:true, smoothScroll:false, stagePadding:4, stageRadius:8, overlayOpacity:.58,
      allowKeyboardControl:false, disableActiveInteraction:true, showProgress:true,
      progressText:'{{current}} / {{total}}', nextBtnText:'Tiếp theo', prevBtnText:'Trước', doneBtnText:'Hoàn tất',
      overlayClickBehavior:() => move(1),
      onNextClick:() => move(1), onPrevClick:() => move(-1), onDestroyed:endTour,
      onPopoverRender(popover) {
        const finish = document.createElement('button');
        finish.type = 'button';
        finish.className = 'guide-finish';
        finish.textContent = 'Kết thúc hướng dẫn';
        finish.onclick = () => tour.destroy();
        popover.wrapper.append(finish);
        popover.closeButton.setAttribute('aria-label','Thoát hướng dẫn');
        popover.wrapper.setAttribute('role','dialog');
        popover.wrapper.setAttribute('aria-modal','true');
        popover.nextButton.focus({preventScroll:true});
      }
    });
    document.addEventListener('keydown', keydown, true);
    document.addEventListener('scroll', reposition, true);
    window.addEventListener('resize', reposition);
    tour.drive();
  }
  start.onclick = beginTour;
  window.addEventListener('pagehide', () => {
    completed = false;
    if (tour) tour.destroy();
    else if (dialog.open) dismiss();
  });
  return { get active() { return mode !== 'closed'; }, updateAvailability };
}
