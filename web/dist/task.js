"use strict";
const form = document.querySelector("#task-form");
const address = document.querySelector("#task-url");
const submit = document.querySelector("#submit");
const error = document.querySelector("#error");
const choice = document.querySelector("#job-choice");
const jobs = document.querySelector("#task-job");
const params = new URLSearchParams(location.search);
try {
  document.documentElement.dataset.theme = localStorage.getItem("egoprop.workspaceTheme") || "dark";
} catch { /* Theme storage is optional. */ }

async function readStatus() {
  const response = await fetch("/api/status", {cache: "no-store"});
  if (!response.ok) throw new Error("Không kết nối được dịch vụ EgoProp.");
  const status = await response.json();
  if (!status.authenticated) {
    location.replace("/login" + location.search);
    throw new Error("Vui lòng đăng nhập lại.");
  }
  return status;
}

async function initialize() {
  const status = await readStatus();
  address.placeholder = status.cvat_origin + "/tasks/62";
  if (!address.value && params.has("task")) {
    const url = new URL(params.get("origin") || status.cvat_origin);
    url.pathname = "/tasks/" + params.get("task");
    if (params.has("job")) url.pathname += "/jobs/" + params.get("job");
    if (params.has("frame")) url.searchParams.set("frame", params.get("frame"));
    address.value = url.href;
    if (params.get('choose') === '1') form.requestSubmit();
  }
}

address.addEventListener("input", () => {
  choice.hidden = true;
  jobs.replaceChildren();
  error.textContent = "";
  submit.textContent = "Tiếp tục";
});

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (submit.disabled) return;
  submit.disabled = true;
  address.readOnly = true;
  jobs.disabled = true;
  error.textContent = "";
  submit.textContent = "Đang kiểm tra…";
  try {
    const status = await readStatus();
    async function request(path, body) {
      const response = await fetch(path, {
        method: "POST",
        headers: {"Content-Type":"application/json", "X-EgoProp-CSRF":status.csrf},
        body: JSON.stringify(body)
      });
      if (response.status === 401) location.replace("/login" + location.search);
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Không đọc được dữ liệu CVAT.");
      return result;
    }
    const url = new URL(address.value);
    if (url.origin !== status.cvat_origin || url.username || url.password) {
      throw new Error("Địa chỉ phải thuộc máy chủ CVAT " + status.cvat_origin);
    }
    const match = url.pathname.match(/^\/tasks\/(\d+)\/?$/);
    let target;
    if (match) {
      const task = Number(match[1]);
      if (!Number.isSafeInteger(task) || task < 1) throw new Error("ID task không hợp lệ.");
      let job = jobs.value;
      if (choice.hidden) {
        const result = await request("/api/task-jobs", {task});
        if (!result.jobs.length) throw new Error("Task chưa có job mà tài khoản này có thể mở.");
        if (result.jobs.length > 1) {
          jobs.replaceChildren(...result.jobs.map(j => new Option(
            "Job " + j.id + " · frame " + j.start_frame + "–" + j.stop_frame, j.id)));
          choice.hidden = false;
          jobs.disabled = false;
          jobs.focus();
          return;
        }
        job = result.jobs[0].id;
      }
      target = {origin: url.origin, task, job};
    } else {
      target = EgoPropLink.parseJob(url.href, status.cvat_origin);
    }
    await request("/api/job", target);
    const query = new URLSearchParams(Object.entries(target));
    location.assign('/open?' + query);
  } catch (problem) {
    error.textContent = problem instanceof TypeError ? "Kiểm tra địa chỉ và kết nối đến dịch vụ EgoProp." : problem.message;
  } finally {
    submit.disabled = false;
    address.readOnly = false;
    jobs.disabled = false;
    submit.textContent = choice.hidden ? "Tiếp tục" : "Mở BEV";
  }
});

initialize().catch(problem => { error.textContent = problem.message; });
document.querySelector('#logout').addEventListener('click', async event => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const status = await readStatus();
    const response = await fetch('/api/logout', {
      method: 'POST',
      headers: {'Content-Type':'application/json', 'X-EgoProp-CSRF':status.csrf},
      body: '{}'
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Đăng xuất chưa thành công.');
    location.replace('/login');
  } catch (problem) {
    error.textContent = problem.message;
    button.disabled = false;
  }
});
