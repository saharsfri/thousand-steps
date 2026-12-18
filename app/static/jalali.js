/* تبدیل تاریخ شمسی/میلادی و انتخاب‌گر تاریخ-زمان شمسی (بدون وابستگی خارجی) */
function g2j(gy, gm, gd) {
  const t = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
  const gy2 = gm > 2 ? gy + 1 : gy;
  let days = 355666 + 365 * gy + ~~((gy2 + 3) / 4) - ~~((gy2 + 99) / 100) + ~~((gy2 + 399) / 400) + gd + t[gm - 1];
  let jy = -1595 + 33 * ~~(days / 12053); days %= 12053;
  jy += 4 * ~~(days / 1461); days %= 1461;
  if (days > 365) { jy += ~~((days - 1) / 365); days = (days - 1) % 365; }
  const jm = days < 186 ? 1 + ~~(days / 31) : 7 + ~~((days - 186) / 30);
  const jd = 1 + (days < 186 ? days % 31 : (days - 186) % 30);
  return [jy, jm, jd];
}
function j2g(jy, jm, jd) {
  jy += 1595;
  let days = -355668 + 365 * jy + ~~(jy / 33) * 8 + ~~(((jy % 33) + 3) / 4) + jd + (jm < 7 ? (jm - 1) * 31 : (jm - 7) * 30 + 186);
  let gy = 400 * ~~(days / 146097); days %= 146097;
  if (days > 36524) { gy += 100 * ~~(--days / 36524); days %= 36524; if (days >= 365) days++; }
  gy += 4 * ~~(days / 1461); days %= 1461;
  if (days > 365) { gy += ~~((days - 1) / 365); days = (days - 1) % 365; }
  let gd = days + 1;
  const a = [0, 31, (gy % 4 === 0 && gy % 100 !== 0) || gy % 400 === 0 ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  let gm = 0;
  for (; gm < 13 && gd > a[gm]; gm++) gd -= a[gm];
  return [gy, gm, gd];
}

const JMONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];

/* استایل داخل همین فایل است تا به کش یا نسخه‌ی style.css وابسته نباشد */
(function () {
  const st = document.createElement("style");
  st.textContent = `
    .jp{display:flex;flex-wrap:wrap;gap:8px 10px;align-items:center}
    .jp .jd,.jp .jt{display:flex;gap:6px;align-items:center}
    .jp .jd{flex:1 1 250px}
    .jp .jt{flex:0 0 auto}
    .jp select{width:auto;flex:1 1 0;min-width:0;padding-inline:6px;font-size:.92rem;background-position:left 6px center}
    .jp .jd select:nth-child(2){flex:1.7 1 0}
    .jp .jt select{flex:0 0 66px}
    .jp .sep{font-weight:800;color:var(--ink-2)}
    .row>.field:has(.jp){flex:2 1 400px}`;
  document.head.append(st);
})();

/* انتخاب‌گر: سال / ماه / روز  و  ساعت : دقیقه. get() یک رشته‌ی ISO (UTC) برمی‌گرداند. */
function jalaliPicker(el, label) {
  const pad = n => String(n).padStart(2, "0");
  const faY = y => fa(y).replace(/٬/g, "");
  const mk = (opts, aria) => {
    const s = document.createElement("select");
    s.setAttribute("aria-label", aria + " " + label);
    s.innerHTML = opts.map(([v, t]) => `<option value="${v}">${t}</option>`).join("");
    return s;
  };
  const nowJ = g2j(...(d => [d.getFullYear(), d.getMonth() + 1, d.getDate()])(new Date()));
  const years = []; for (let y = nowJ[0] - 1; y <= nowJ[0] + 3; y++) years.push([y, faY(y)]);
  const sY = mk(years, "سال");
  const sM = mk(JMONTHS.map((n, i) => [i + 1, n]), "ماه");
  const sD = mk(Array.from({ length: 31 }, (_, i) => [i + 1, fa(i + 1)]), "روز");
  const sH = mk(Array.from({ length: 24 }, (_, i) => [i, fa(pad(i))]), "ساعت");
  const sN = mk(Array.from({ length: 60 }, (_, i) => [i, fa(pad(i))]), "دقیقه");
  const jd = document.createElement("div"); jd.className = "jd"; jd.append(sY, sM, sD);
  const jt = document.createElement("div"); jt.className = "jt";
  const sep = document.createElement("span"); sep.textContent = ":"; sep.className = "sep";
  jt.append(sH, sep, sN);
  el.classList.add("jp");
  el.append(jd, jt);
  return {
    set(v) {
      const d = new Date(v);
      const [jy, jm, jdy] = g2j(d.getFullYear(), d.getMonth() + 1, d.getDate());
      if (![...sY.options].some(o => +o.value === jy)) sY.add(new Option(faY(jy), jy));
      sY.value = jy; sM.value = jm; sD.value = jdy; sH.value = d.getHours(); sN.value = d.getMinutes();
    },
    get() {
      const m = +sM.value; let d = +sD.value;
      if (m > 6 && d > 30) d = 30;
      if (m === 12 && d > 29) d = 29;
      const [gy, gm, gd] = j2g(+sY.value, m, d);
      return new Date(gy, gm - 1, gd, +sH.value, +sN.value).toISOString();
    },
  };
}
