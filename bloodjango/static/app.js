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
  serial = 0,
  related = {},
  totals = {},
  more = false,
  direction = "desc",
  searchTimer;
const picked = new Map();
const pageSize = 50;
const labels = {
  ...extraLabels,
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
  search: ["Search all records…", "ابحث في كل السجلات…"],
  custom: ["Field labels", "أسماء الحقول"],
  all: ["All stock", "كل الأرصدة"],
  soldOut: ["Out of stock", "نفد المخزون"],
  id: ["Added", "تاريخ الإضافة"],
  choose: ["Select page", "تحديد الصفحة"],
  clear: ["Clear selection", "إلغاء التحديد"],
  batch: ["Adjust selected", "تعديل المحدد"],
  reason: ["Reason or reference", "السبب أو المرجع"],
  check: ["Preview changes", "مراجعة التغييرات"],
  apply: ["Confirm changes", "تأكيد التغييرات"],
  guide: [
    "Enter a signed change for each item. Review the new balances before confirming.",
    "اكتب التغيير بالموجب أو السالب لكل صنف ثم راجع الرصيد قبل التأكيد.",
  ],
  only50: ["Select up to 50 rows.", "اختر ٥٠ سجلًا بحد أقصى."],
  booked: ["Stock updated", "تم تحديث الأرصدة"],
  count: ["Matching records", "السجلات المطابقة"],
  units: ["Units", "عدد الوحدات"],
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
  const amount = BigInt(n);
  const digits = (amount % 100n).toLocaleString(ar ? "ar-EG" : "en-GB", {
    minimumIntegerDigits: 2,
  });
  return fmt(amount / 100n) + (ar ? "٫" : ".") + digits;
}
function caption(name) {
  return layout.labels?.[name]?.[Number(ar)]?.trim() || t(name);
}
function rowName(r) {
  return [r.sku, r.name].filter(Boolean).join(" · ") || "#" + r.id;
}
function selection() {
  $("selected").textContent = picked.size
    ? fmt(picked.size) + " / " + fmt(50)
    : "";
  $("batch").disabled = !picked.size;
  $("choose").textContent = t(picked.size ? "clear" : "choose");
  $("choose").disabled = !items.length && !picked.size;
}
function route() {
  return "/api/" + schema.model;
}
function render() {
  renderMedia();
  document.body.dataset.accent = layout.accent;
  document.body.classList.toggle("compact", layout.compact);
  $("heading").textContent = ar ? layout.title_ar : layout.title;
  $("title").textContent = t(schema.model);
  for (const option of $("sort").options)
    option.textContent = caption(option.value);
  const stock = schema.fields.find((f) => f.kind === "stock")?.name,
    price = schema.fields.find((f) => f.kind === "money")?.name;
  const warn = (r) => stock && r[stock] <= r.reorder;

  const cols = layout.columns
    .map((k) => schema.fields.find((f) => f.name === k))
    .filter(Boolean);
  const rows = items;
  const stats = $("stats");
  stats.replaceChildren();
  stats.hidden = !layout.metrics;
  function stat(k, n) {
    const d = el("div", t(k), "metric");
    d.append(el("strong", n));
    stats.append(d);
  }
  stat("count", fmt(totals.records));
  if (stock) stat("units", fmt(BigInt(totals.units)));
  if (Object.hasOwn(totals, "low")) stat("low", fmt(totals.low));
  if (stock && price) stat("total", money(totals.worth));
  const head = el("tr"),
    canWrite = !studio && schema.user.role !== "viewer";
  $("bulk").hidden = !(canWrite && stock);
  if (canWrite && stock) head.append(el("th", ""));
  selection();
  for (const f of cols) head.append(el("th", caption(f.name)));
  if (canWrite) head.append(el("th", ""));
  $("labels").replaceChildren(head);
  $("body").replaceChildren();
  $("empty").hidden = !!rows.length;
  for (const row of rows) {
    const tr = el("tr");
    if (canWrite && stock) {
      const cell = el("td", undefined, "pick"),
        box = el("input");
      box.type = "checkbox";
      box.setAttribute("aria-label", rowName(row));
      box.checked = picked.has(row.id);
      tr.classList.toggle("selected", box.checked);
      box.onchange = () => {
        if (box.checked && picked.size >= 50) {
          box.checked = false;
          toast(t("only50"));
          return;
        }
        if (box.checked) picked.set(row.id, row);
        else picked.delete(row.id);
        tr.classList.toggle("selected", box.checked);
        selection();
      };
      cell.append(box);
      tr.append(cell);
    }
    for (const f of cols) {
      const td = el("td");
      td.dataset.label = caption(f.name);
      td.append(
        el(
          "span",
          f.kind === "reference"
            ? rowName(related[f.name][row[f.name]] || { id: row[f.name] })
            : f.kind === "money"
              ? money(row[f.name])
              : row[f.name],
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
    ? fmt(offset + 1) +
      " – " +
      fmt(offset + items.length) +
      " / " +
      fmt(totals.records)
    : "0";
  $("prev").disabled = !offset;
  $("next").disabled = !more;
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
    if (d.reason) line.append(el("span", d.reason, "reason"));
    $("changes").append(line);
  }
}
function referenceInput(field, row) {
  const group = el("div"),
    label = el("label", caption(field.name)),
    select = el("select");
  select.name = field.name;
  select.required = true;
  const search = el("input");
  search.type = "search";
  search.placeholder = t("search");
  search.setAttribute("aria-label", caption(field.name));
  label.append(select);
  group.append(search, label);
  let sequence = 0,
    timer;
  async function load(term) {
    const stamp = ++sequence;
    try {
      const result = await api(
        route() +
          "/lookup?" +
          new URLSearchParams({ q: term, field: field.name, limit: 100 }),
      );
      if (stamp !== sequence) return;
      const options = result.rows.slice();
      const id = row?.[field.name],
        linked = related[field.name]?.[id];
      if (!term && linked && !options.some((r) => r.id === id))
        options.unshift(linked);
      select.replaceChildren(
        new Option("—", ""),
        ...options.map((r) => new Option(rowName(r), r.id)),
      );
      if (!term && id) select.value = id;
    } catch (e) {
      $("error").textContent = e.message;
    }
  }
  search.oninput = () => {
    sequence++;
    select.replaceChildren();
    clearTimeout(timer);
    timer = setTimeout(() => load(search.value), 220);
  };
  load("");
  return group;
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
    if (f.kind === "reference") {
      $("inputs").append(referenceInput(f, row));
      continue;
    }
    const label = el("label", caption(f.name)),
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
  drawRules(data.layout);
  layout = data.layout;
  dirty = false;
  $("version").textContent = t(data.state) + " · v" + data.version;
  const controls = $("design").elements;
  for (const k of ["title", "title_ar", "accent","notice","image","video"])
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
  $("captions").replaceChildren();
  layout.labels ||= {};
  for (const f of schema.fields) {
    const group = el("label", t(f.name));
    for (const lang of [0, 1]) {
      const input = el("input");
      input.dir = lang ? "rtl" : "ltr";
      input.placeholder = lang ? "عربي" : "English";
      input.maxLength = 40;
      input.value = layout.labels[f.name]?.[lang] || "";
      input.dataset.key = f.name;
      input.dataset.lang = lang;
      group.append(input);
    }
    $("captions").append(group);
  }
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
  for (const k of ["title", "title_ar", "accent","notice","image","video"])
    layout[k] = controls[k].value;
  for (const k of ["compact", "journal", "metrics"])
    layout[k] = controls[k].checked;
  layout.columns = [...$("columns").querySelectorAll("input:checked")].map(
    (n) => n.value,
  );
  layout.labels = {};
  for (const input of $("captions").querySelectorAll("input")) {
    if (!input.value.trim()) continue;
    const k = input.dataset.key;
    if (!Object.hasOwn(layout.labels, k)) layout.labels[k] = ["", ""];
    layout.labels[k][input.dataset.lang] = input.value;
  }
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
  const params = new URLSearchParams({
    q: $("search").value,
    state: $("state").value,
    sort: $("sort").value || "id",
    direction,
    offset,
    limit: pageSize,
  });
  const [m, result, logs] = await Promise.all([
    api("/api/schema"),
    api(route() + "/query?" + params),
    api("/api/audit"),
  ]);
  if (id !== serial) return;
  schema = m;
  if (offset && !result.rows.length) {
    offset = 0;
    return refresh();
  }
  related = result.related;
  items = result.rows;
  totals = result.totals;
  more = result.more;
  events = logs;
  if (!studio) layout = m.layout;
  render();
}
function live() {
  const socket = new WebSocket((location.protocol==="https:"?"wss://":"ws://") + location.host + "/events");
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
  if("serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js").catch(()=>{});
  if($("login")){loginFlow();return}
  keyFlow();
  $("logout").onclick = async () => {
    await api("/logout", "POST", {});
    location.replace("/");
  };
  $("cancel").onclick = () => $("dialog").close();
  if ($("new")) $("new").onclick = () => edit("new");
  schema = await api("/api/schema");
  layout = schema.layout;
  $("state").hidden = !schema.fields.some((f) => f.kind === "stock");
  if (!schema.fields.some((f) => f.name === "reorder" && f.kind === "integer"))
    $("state").querySelector("[value=low]").remove();
  $("search").hidden = !schema.fields.some((f) => f.kind === "text");
  for (const name of ["id", ...schema.fields.map((f) => f.name)])
    $("sort").add(new Option(caption(name), name));
  function load(skip = 0) {
    offset = skip;
    refresh().catch((e) => toast(e.message));
  }
  $("search").oninput = () => {
    ++serial;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => load(), 220);
  };
  $("state").onchange = $("sort").onchange = () => load();
  $("direction").onclick = () => {
    direction = direction === "asc" ? "desc" : "asc";
    $("direction").textContent = direction === "asc" ? "↑" : "↓";
    load();
  };
  $("prev").onclick = () => load(Math.max(0, offset - pageSize));
  $("next").onclick = () => load(offset + pageSize);
  $("choose").onclick = () => {
    if (picked.size) picked.clear();
    else for (const row of items) picked.set(row.id, row);
    render();
  };
  $("batch").onclick = openReceipt;
  $("abandon").onclick = () => $("receipt").close();
  if (studio) {
    applyDraft(await api("/api/studio"));
    initConsole();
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

function openReceipt() {
  const stock = schema.fields.find((f) => f.kind === "stock").name;
  const form = $("review"),
    lines = $("lines"),
    apply = $("apply");
  const rows = Array.from(picked.values());
  let pending = null;
  form.reset();
  lines.replaceChildren();
  $("receipt").oncancel = (event) => {
    if (apply.disabled) event.preventDefault();
  };
  function resetPreview() {
    pending = null;
    apply.textContent = t("check");
    $("problem").textContent = "";
    for (const el of lines.querySelectorAll("output")) el.textContent = "";
  }
  for (const row of rows) {
    const line = el("label", undefined, "batchLine"),
      input = el("input");
    input.type = "number";
    input.required = true;
    input.min = -100000000;
    input.max = 100000000;
    input.step = 1;
    input.placeholder = "±";
    input.dir = "ltr";
    line.append(
      el("span", rowName(row) + " · " + fmt(row[stock])),
      input,
      el("output"),
    );
    lines.append(line);
  }
  resetPreview();
  form.oninput = resetPreview;
  form.onsubmit = async (e) => {
    e.preventDefault();
    const confirm = !!pending;
    const inputs = Array.from(lines.querySelectorAll("input"));
    const data = pending || {
      request_id: crypto.randomUUID(),
      reason: $("reason").value.trim(),
      lines: rows.map((r, i) => ({
        id: r.id,
        revision: r.revision,
        delta: Number(inputs[i].value),
      })),
    };
    for (const input of form.querySelectorAll("input,button"))
      input.disabled = true;
    $("problem").textContent = "";
    try {
      const result = await api(
        route() + "/batch/" + (confirm ? "apply" : "preview"),
        "POST",
        data,
      );
      if (!confirm) {
        pending = data;
        result.changes.forEach(
          (r, i) =>
            (lines.querySelectorAll("output")[i].textContent =
              "→ " + fmt(r.after)),
        );
        apply.textContent = t("apply");
      } else {
        picked.clear();
        $("receipt").close();
        toast(t("booked"));
        await refresh();
      }
    } catch (err) {
      $("problem").textContent = err.message;
    } finally {
      for (const input of form.querySelectorAll("input,button"))
        input.disabled = false;
    }
  };
  $("receipt").showModal();
}
