/* توابع مشترک فرانت‌اند */
const $ = (s, r = document) => r.querySelector(s);
const fa = n => Number(n).toLocaleString("fa-IR");
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtDate = iso => new Intl.DateTimeFormat("fa-IR-u-ca-persian", { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));
const session = {
  get token() { return localStorage.getItem("hs_token"); },
  get name() { return localStorage.getItem("hs_name") || ""; },
  get admin() { return localStorage.getItem("hs_admin") === "1"; },
  save(d) { localStorage.setItem("hs_token", d.access_token); localStorage.setItem("hs_name", d.name); localStorage.setItem("hs_admin", d.is_admin ? "1" : "0"); },
  clear() { ["hs_token", "hs_name", "hs_admin"].forEach(k => localStorage.removeItem(k)); },
};

function safeNext(n) { return n && n.startsWith("/") && !n.startsWith("//") ? n : "/"; }
function goLogin() { location.href = "/login.html?next=" + encodeURIComponent(location.pathname + location.search); }
function requireLogin() { if (!session.token) { goLogin(); return false; } return true; }

async function api(path, { method = "GET", body, auth = true, redirect401 = true } = {}) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (auth && session.token) headers.Authorization = "Bearer " + session.token;
  let res;
  try { res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined }); }
  catch { throw Object.assign(new Error("اتصال به سرور برقرار نشد؛ اینترنت را بررسی کنید"), { status: 0 }); }
  if (res.status === 401 && auth && redirect401) { session.clear(); goLogin(); }
  if (res.status === 204) return null;
  let data = null; try { data = await res.json(); } catch { }
  if (!res.ok) {
    const d = data && data.detail;
    const msg = typeof d === "string" ? d : res.status === 422 ? "اطلاعات واردشده معتبر نیست؛ فیلدها را بررسی کنید" : "خطای ناشناخته";
    throw Object.assign(new Error(msg), { status: res.status });
  }
  return data;
}

async function authBlob(path) {
  const res = await fetch(path, { headers: { Authorization: "Bearer " + session.token } });
  if (!res.ok) throw new Error("دریافت فایل ناموفق بود");
  return res.blob();
}

function nav() {
  const el = document.createElement("header");
  el.className = "top noprint";
  el.innerHTML = `<div class="wrap"><a class="brand" href="/"><i></i>هزار قدم</a>
    ${session.admin ? '<a class="l" href="/admin.html">پنل مدیر</a>' : ""}
    ${session.token ? `<span class="muted" style="font-size:.9rem">${esc(session.name)}</span><button class="l" id="out">خروج</button>`
      : '<a class="l" href="/login.html">ورود</a>'}</div>`;
  document.body.prepend(el);
  const out = $("#out", el);
  if (out) out.onclick = () => { session.clear(); location.href = "/"; };
}
