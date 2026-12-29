"use strict";
const $ = (id) => document.getElementById(id);
const studio = document.body.dataset.studio === "yes";
let ar = localStorage.lang === "ar",
  schema,
  studioData,
  layout,
  items = [],
  events = [],
  offset = 0,
  dirty = false,
  serial = 0;
const labels = {
  studio: ["Studio", "الاستوديو"],
  inventory: ["Inventory", "المخزون"],
  login: ["Sign in", "تسجيل الدخول"],
  logout: ["Sign out", "خروج"],
  welcome: ["Welcome back", "أهلًا بعودتك"],
  username: ["Username", "اسم المستخدم"],
  password: ["Password", "كلمة المرور"],
  otp: ["Authenticator code", "رمز تطبيق المصادقة"],
  hint: [
    "Use the current six digits from your authenticator. Each code works once.",
    "استخدم الرمز الحالي من تطبيق المصادقة مرة واحدة فقط.",
  ],
  new: ["+ Add record", "+ إضافة سجل"],
  edit: ["Edit", "تعديل"],
  delete: ["Delete", "حذف"],
  adjust: ["Adjust stock", "تسوية المخزون"],
  name: ["Name", "الاسم"],
  sku: ["SKU", "كود الصنف"],
  stock: ["On hand", "الرصيد"],
  reorder: ["Reorder at", "حد الطلب"],
  price: ["Price (EGP)", "السعر بالجنيه"],
  delta: ["Quantity change (+ in or − out)", "التغيير (+ وارد أو − منصرف)"],
  save: ["Save", "حفظ"],
  cancel: ["Cancel", "إلغاء"],
  search: ["Filter this page…", "ابحث في الصفحة…"],
  count: ["Records on page", "سجلات الصفحة"],
  units: ["Units on page", "عدد الوحدات"],
  low: ["Low stock", "مخزون منخفض"],
  total: ["Value (EGP)", "القيمة بالجنيه"],
  journal: ["Recent activity", "النشاط الأخير"],
  prev: ["Previous", "السابق"],
  next: ["Next", "التالي"],
  empty: ["No matching records.", "لا توجد سجلات مطابقة."],
  create: ["Created", "إضافة"],
  saved: ["Saved", "تم الحفظ"],
  published: ["Published", "منشور"],
  draft: ["Draft", "مسودة"],
  saveDraft: ["Save private draft", "حفظ مسودة خاصة"],
  publish: ["Publish saved draft", "نشر المسودة المحفوظة"],
  versions: ["Published versions", "النسخ المنشورة"],
  accent: ["Accent colour", "اللون الأساسي"],
  compact: ["Compact rows", "صفوف صغيرة"],
  metrics: ["Summary cards", "بطاقات الملخص"],
  columns: ["Visible columns and order", "الأعمدة الظاهرة والترتيب"],
  preview: ["Private preview", "معاينة خاصة"],
  restore: ["Restore as draft", "استعادة كمسودة"],
  online: ["Live updates", "تحديث مباشر"],
  offline: ["Reconnecting…", "إعادة الاتصال…"],
  unsaved: ["Save changes to publish", "احفظ التغييرات للنشر"],
  product: ["Products", "الأصناف"],
  loading: ["Loading…", "جار التحميل…"],
};
function t(k) {
  return Object.hasOwn(labels, k) ? labels[k][Number(ar)] : k;
}
function el(tag, txt, cls) {
  const x = document.createElement(tag);
  if (txt !== undefined) x.textContent = txt;
  if (cls) x.className = cls;
  return x;
}
function button(txt, fn, cls) {
  const b = el("button", txt, cls);
  b.type = "button";
  b.onclick = fn;
  return b;
}
let timer;
function toast(msg) {
  $("toast").textContent = msg;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 4400);
}
function translate() {
  document.documentElement.dir = ar ? "rtl" : "ltr";
  document.documentElement.lang = ar ? "ar" : "en";
  $("lang").textContent = ar ? "English" : "عربي";
  document
    .querySelectorAll("[data-t]")
    .forEach((n) => (n.textContent = t(n.dataset.t)));
  if ($("search")) $("search").placeholder = t("search");
}
$("lang").onclick = () => {
  localStorage.lang = ar ? "en" : "ar";
  location.reload();
};
translate();
async function api(url, method = "GET", data) {
  const r = await fetch(url, {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-CSRF": document.querySelector("meta[name=csrf]").content,
    },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  if (r.status === 401 && url != "/login") location.replace("/");
  const body = await r.json();
  if (!r.ok) throw Error(body.error || r.statusText);
  return body;
}
function fmt(n) {
  return n.toLocaleString(ar ? "ar-EG" : "en-GB");
}
function money(n) {
  return (n / 100).toLocaleString(ar ? "ar-EG" : "en-GB", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}
function route() {
  return "/api/" + schema.model;
}
function render() {
  document.body.dataset.accent = layout.accent;
  document.body.classList.toggle("compact", layout.compact);
  $("heading").textContent = ar ? layout.title_ar : layout.title;
  $("title").textContent = t(schema.model);
  const stock = schema.fields.find((f) => f.kind === "stock")?.name,
    price = schema.fields.find((f) => f.kind === "money")?.name;
  const warn = (r) => stock && r[stock] <= r.reorder;
  const q = $("search").value.toLocaleLowerCase().trim();
  const cols = layout.columns
    .map((k) => schema.fields.find((f) => f.name === k))
    .filter(Boolean);
  const rows = items.filter((r) =>
    cols.some((f) => String(r[f.name]).toLocaleLowerCase().includes(q)),
  );
  const stats = $("stats");
  stats.replaceChildren();
  stats.hidden = !layout.metrics;
  function stat(k, n) {
    const d = el("div", t(k), "metric");
    d.append(el("strong", n));
    stats.append(d);
  }
  stat("count", fmt(rows.length));
  if (stock) {
    stat("units", fmt(rows.reduce((n, r) => n + r[stock], 0)));
    stat("low", fmt(rows.filter(warn).length));
    if (price)
      stat("total", money(rows.reduce((n, r) => n + r[price] * r[stock], 0)));
  }
  const head = el("tr"),
    canWrite = !studio && schema.user.role !== "viewer";
  for (const f of cols) head.append(el("th", t(f.name)));
  if (canWrite) head.append(el("th", ""));
  $("labels").replaceChildren(head);
  $("body").replaceChildren();
  $("empty").hidden = !!rows.length;
  for (const row of rows) {
    const tr = el("tr");
    for (const f of cols) {
      const td = el("td");
      td.dataset.label = t(f.name);
      td.append(
        el(
          "span",
          f.kind === "money" ? money(row[f.name]) : row[f.name],
          f.kind === "stock" && warn(row) ? "low" : "",
        ),
      );
      tr.append(td);
    }
    if (canWrite) {
      const actions = el("td", undefined, "actions");
      if (stock) actions.append(button(t("adjust"), () => edit("adjust", row)));
      actions.append(button(t("edit"), () => edit("edit", row)));
      if (schema.user.role === "admin")
        actions.append(
          button(t("delete"), () => edit("delete", row), "danger"),
        );
      tr.append(actions);
    }
    $("body").append(tr);
  }
  $("range").textContent = items.length
    ? offset + 1 + " – " + (offset + items.length)
    : "0";
  $("prev").disabled = !offset;
  $("next").disabled = items.length < 100;
  $("journal").hidden = !layout.journal;
  $("changes").replaceChildren();
  for (const log of events.slice(0, 6)) {
    const line = el("div", undefined, "change");
    const d = JSON.parse(log.detail),
      r = d.after || d.before;
    line.append(
      el("b", t(log.action) + " · " + (r.sku || r.name || "#" + log.row_id)),
    );
    if (stock)
      line.append(
        el(
          "span",
          (d.before?.[stock] ?? "—") + " → " + (d.after?.[stock] ?? "—"),
        ),
      );
    line.append(
      el(
        "span",
        log.username +
          " · " +
          new Date(log.stamp / 1000).toLocaleString(ar ? "ar-EG" : "en-GB"),
      ),
    );
    $("changes").append(line);
  }
}
function edit(action, row) {
  const form = $("edit");
  $("operation").textContent = t(action);
  $("error").textContent = "";
  $("inputs").replaceChildren();
  $("confirm").textContent = t(action === "delete" ? "delete" : "save");
  if (row) $("inputs").append(el("p", row.sku || row.name || "#" + row.id));
  const fields =
    action === "delete"
      ? []
      : action === "adjust"
        ? [{ name: "delta", kind: "integer", limit: 100000000 }]
        : schema.fields;
  for (const f of fields) {
    const label = el("label", t(f.name)),
      input = el("input");
    input.name = f.name;
    input.required = true;
    if (f.kind === "text") input.maxLength = f.limit;
    else {
      input.type = "number";
      input.min = action === "adjust" ? -f.limit : 0;
      input.max = f.kind === "money" ? f.limit / 100 : f.limit;
      input.step = f.kind === "money" ? "0.01" : "1";
    }
    if (row && action !== "adjust") {
      input.value =
        f.kind === "money" ? (row[f.name] / 100).toFixed(2) : row[f.name];
      if (f.kind === "stock") input.readOnly = true;
    }
    label.append(input);
    $("inputs").append(label);
  }
  form.onsubmit = async (e) => {
    e.preventDefault();
    $("confirm").disabled = true;
    try {
      const payload = row ? { revision: row.revision } : {},
        values = Object.fromEntries(new FormData(form));
      if (action === "adjust") payload.delta = Number(values.delta);
      else if (action !== "delete") {
        for (const f of fields)
          if (f.kind !== "text")
            values[f.name] = Math.round(
              Number(values[f.name]) * (f.kind === "money" ? 100 : 1),
            );
        payload.fields = values;
      }
      await api(
        route() +
          (row ? "/" + row.id : "") +
          (action === "adjust" ? "/adjust" : ""),
        action === "delete" ? "DELETE" : action === "edit" ? "PUT" : "POST",
        payload,
      );
      $("dialog").close();
      toast(t("saved"));
      await refresh();
    } catch (err) {
      $("error").textContent = err.message;
    } finally {
      $("confirm").disabled = false;
    }
  };
  $("dialog").showModal();
}
function applyDraft(data) {
  studioData = data;
  layout = data.layout;
  dirty = false;
  $("version").textContent = t(data.state) + " · v" + data.version;
  const controls = $("design").elements;
  for (const k of ["title", "title_ar", "accent"])
    controls[k].value = layout[k];
  for (const k of ["compact", "journal", "metrics"])
    controls[k].checked = layout[k];
  $("publish").disabled = data.state !== "draft";
  $("saved").replaceChildren(
    ...data.history.map(
      (v) => new Option("v" + v.version + " · " + v.author, v.version),
    ),
  );
  $("rollback").hidden = !data.history.length;
  const keys = [
    ...new Set([...layout.columns, ...schema.fields.map((f) => f.name)]),
  ];
  $("columns").replaceChildren();
  for (const k of keys) {
    const d = el("div", undefined, "line"),
      label = el("label", undefined, "inline"),
      cb = el("input");
    cb.type = "checkbox";
    cb.value = k;
    cb.checked = layout.columns.includes(k);
    label.append(cb, el("span", t(k)));
    d.append(
      label,
      button("↑", () => {
        if (d.previousElementSibling) d.previousElementSibling.before(d);
        updateDraft();
      }),
      button("↓", () => {
        if (d.nextElementSibling) d.nextElementSibling.after(d);
        updateDraft();
      }),
    );
    $("columns").append(d);
  }
}
function updateDraft() {
  const controls = $("design").elements;
  for (const k of ["title", "title_ar", "accent"])
    layout[k] = controls[k].value;
  for (const k of ["compact", "journal", "metrics"])
    layout[k] = controls[k].checked;
  layout.columns = [...$("columns").querySelectorAll("input:checked")].map(
    (n) => n.value,
  );
  $("version").textContent = t("unsaved");
  dirty = true;
  $("publish").disabled = true;
  render();
}
async function design(action) {
  try {
    const result = await api("/api/studio/" + action, "POST", {
      version: studioData.version,
      layout,
      restore: Number($("saved").value),
    });
    applyDraft(result);
    render();
    toast(t(result.state));
  } catch (err) {
    toast(err.message);
  }
}
async function refresh() {
  const id = ++serial;
  const [m, rows, logs] = await Promise.all([
    api("/api/schema"),
    api(route() + "?offset=" + offset),
    api("/api/audit"),
  ]);
  if (id !== serial) return;
  schema = m;
  items = rows;
  events = logs;
  if (!studio) layout = m.layout;
  render();
}
function live() {
  const socket = new WebSocket("ws://" + location.host + "/events");
  socket.onopen = () => {
    $("sync").textContent = t("online");
    refresh().catch((e) => toast(e.message));
  };
  socket.onmessage = () => refresh().catch((e) => toast(e.message));
  socket.onclose = () => {
    $("sync").textContent = t("offline");
    setTimeout(
      () =>
        api("/api/schema")
          .then(live)
          .catch(() => location.reload()),
      3000,
    );
  };
}
async function start() {
  if ($("login")) {
    $("login").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await api("/login", "POST", Object.fromEntries(new FormData(e.target)));
        location.reload();
      } catch (err) {
        toast(err.message);
      }
    };
    return;
  }
  $("logout").onclick = async () => {
    await api("/logout", "POST", {});
    location.replace("/");
  };
  $("cancel").onclick = () => $("dialog").close();
  if ($("new")) $("new").onclick = () => edit("new");
  $("search").oninput = render;
  $("prev").onclick = () => {
    offset = Math.max(0, offset - 100);
    refresh();
  };
  $("next").onclick = () => {
    offset += 100;
    refresh();
  };
  schema = await api("/api/schema");
  layout = schema.layout;
  if (studio) {
    applyDraft(await api("/api/studio"));
    $("design").oninput = updateDraft;
    $("design").onsubmit = (e) => {
      e.preventDefault();
      design("save");
    };
    $("publish").onclick = () => {
      if (!dirty) design("publish");
    };
    $("rollback").onsubmit = (e) => {
      e.preventDefault();
      design("restore");
    };
  }
  await refresh();
  live();
}
start().catch((err) => toast(err.message));
