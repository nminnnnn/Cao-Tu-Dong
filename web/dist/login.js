"use strict";

const form = document.querySelector("#login");
const password = document.querySelector("#password");
const submit = document.querySelector("#submit");
const label = document.querySelector("#submit-label");
const error = document.querySelector("#error");
const toggle = document.querySelector("#show");
const connectionError = "Không kết nối được dịch vụ EgoProp. Hãy kiểm tra dịch vụ local.";

try {
  if (localStorage.getItem("egoprop.workspaceTheme") === "light") {
    document.documentElement.dataset.theme = "light";
  }
} catch { /* Storage is optional for sign-in. */ }

async function readStatus() {
  const response = await fetch("/api/status", {cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(15000)});
  if (!response.ok) throw new Error(connectionError);
  const status = await response.json();
  if (!status.csrf || !status.cvat_origin) throw new Error(connectionError);
  return status;
}

toggle.addEventListener("click", () => {
  const reveal = password.type === "password";
  password.type = reveal ? "text" : "password";
  toggle.setAttribute("aria-pressed", String(reveal));
});

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (submit.disabled) return;
  submit.disabled = true;
  form.setAttribute("aria-busy", "true");
  label.textContent = "Đang xác thực…";
  error.textContent = "";
  try {
    const status = await readStatus();
    const response = await fetch("/api/connect", {
      method: "POST",
      credentials: "same-origin",
      signal: AbortSignal.timeout(75000),
      headers: {"Content-Type": "application/json", "X-EgoProp-CSRF": status.csrf},
      body: JSON.stringify({username: form.elements.username.value, password: password.value})
    });
    const result = await response.json();
    if (!response.ok || result.connected !== true) {
      throw new Error(result.error || "Đăng nhập chưa thành công. Vui lòng thử lại.");
    }
    const connectedStatus = await readStatus();
    if (!connectedStatus.authenticated) {
      throw new Error("CVAT đã xác thực nhưng trình duyệt chưa giữ được phiên EgoProp. Kiểm tra cookie của trang và dùng cùng địa chỉ localhost hoặc 127.0.0.1.");
    }
    password.value = "";
    form.removeAttribute("aria-busy");
    form.dataset.state = "success";
    label.textContent = "Đang mở trang chọn task…";
    document.querySelector(".indicator").textContent = "✓";
    location.replace("/task.html" + location.search);
  } catch (problem) {
    form.removeAttribute("aria-busy");
    form.dataset.state = "error";
    document.querySelector(".indicator").textContent = "";
    error.textContent = problem.name === "TimeoutError" ? "Xác thực quá thời gian chờ. Kiểm tra kết nối CVAT rồi thử lại." : problem instanceof TypeError || problem instanceof SyntaxError ? connectionError : problem.message;
    label.textContent = "Đăng nhập";
    submit.disabled = false;
    password.focus();
    password.select();
  }
});

readStatus().then(status => {
  if (status.authenticated && !submit.disabled) location.replace("/task.html" + location.search);
}).catch(() => {
  error.textContent = connectionError;
});
