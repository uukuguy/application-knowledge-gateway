"use strict";

const $ = (selector) => document.querySelector(selector);
const html = (value) =>
  String(value ?? "—")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

const paths = {
  edit: "M13 5H4v15h15v-9 M9 15l1-4L19 2l3 3-9 9z",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  play: "M6 3l14 9L6 21z",
  down: "M12 5v14m-6-6 6 6 6-6",
  panel: "M3 4h18v16H3z M9 4v16",
  hamburger: "M4 6h16 M4 12h16 M4 18h16",
  "panel-close": "M3 4h18v16H3z M9 4v16 M16 10l-2 2 2 2",
  "panel-open": "M3 4h18v16H3z M9 4v16 M14 10l2 2-2 2",
  home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  layers: "m12 3 10 5-10 5L2 8z M2 12l10 5 10-5 M2 16l10 5 10-5",
  book: "M12 6Q8 3 2 5v14q5-2 10 1 5-3 10-1V5q-6-2-10 1v14",
  box: "m12 2 9 5v10l-9 5-9-5V7z M3 7l9 5 9-5 M12 12v10 M7 5l9 5",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0 M16 16l5 5",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 5 2l-2 2v1 M12 17h.01",
  arrow: "m9 6 6 6-6 6",
  up: "M12 19V5m-6 6 6-6 6 6",
  compare: "M3 7h17l-4-4 M21 17H4l4 4 M4 7v4 M20 17v-4",
  shield: "M12 2 3.5 5v6Q4 18 12 22q8-4 8.5-11V5z M8 12l3 3 5-6",
  file: "M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6 M9 16h6",
  download: "M12 3v12l5-5m-5 5-5-5 M4 15v5h16v-5",
  graph: "M9 2h6v6H9z M2 16h6v6H2z M16 16h6v6h-6z M12 8v4 M5 16v-4h14v4",
  full: "M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6",
  close: "M5 5l14 14 M5 19 19 5",
  db: "M3 6a9 3.5 0 1 0 18 0 9 3.5 0 1 0-18 0 M3 6v12a9 3.5 0 0 0 18 0V6 M3 12a9 3.5 0 0 0 18 0",
  bolt: "M14 2 4 14h7l-1 8 10-12h-7z",
  line: "M3 20 8 4l4 16m0 0 4-16 5 16 M3 9h18 M5 14h14 M6 5q6 4 12 0",
  branch: "M6 3v12a5 5 0 0 0 5 5h9 M6 9h14 M16 5l4 4-4 4 M16 16l4 4-4 4",
  lock: "M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 15v2",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 2",
  copy: "M8 8h12v13H8z M16 5V3H4v13h1",
  check: "M4 12l5 5L20 6",
  upload: "M12 15V3l5 5m-5-5L7 8 M4 15v5h16v-5",
  list: "M9 5h12 M9 12h12 M9 19h12 M3 5h1 M3 12h1 M3 19h1",
  link: "M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2 M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2",
  sun: "M12 3v2m0 14v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M3 12h2m14 0h2M4.9 19.1l1.4-1.4m11.4-11.4 1.4-1.4M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0z",
  moon: "M20 14.5A8.5 8.5 0 1 1 9.5 4a6.8 6.8 0 0 0 10.5 10.5z",
  "chevron-left": "m15 6-6 6 6 6",
  alert: "M12 3 2 20h20L12 3z M12 9v5 M12 17h.01",
  flask: "M9 3h6 M10 3v5l-5.5 9.5A2 2 0 0 0 6.2 20h11.6a2 2 0 0 0 1.7-2.5L14 8V3",
  settings: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.2a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.2a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3h.1a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.2a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9v.1a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.2a1.7 1.7 0 0 0-1.5 1z",
  split: "M3 4h18v16H3z M14 4v16",
};

const icon = (name) =>
  `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name] || paths.box}"/></svg>`;
const tile = (name, color = "blue") => `<span class="tile ${color}">${icon(name)}</span>`;
const button = (action, name, label, style = "") =>
  `<button type="button" class="btn ${style}" data-action="${action}">${icon(name)}${label}</button>`;
const small = (action, name, label) =>
  `<button type="button" class="plain" data-action="${action}" title="${label}" aria-label="${label}">${icon(name)}</button>`;

function epistemicBadge(kind, label, symbol = "") {
  const icons = {
    verified: "check",
    knowledge: "lock",
    synthetic: "flask",
    gap: "alert",
    blocked: "close",
  };
  const cls =
    kind === "verified" || kind === "knowledge" || kind === "synthetic" || kind === "gap" || kind === "blocked"
      ? `is-${kind}`
      : "is-knowledge";
  return `<span class="badge ${cls}">${icon(symbol || icons[kind] || "lock")}${html(label)}</span>`;
}

const pages = {
  graph: ["graph", "业务知识图谱"],
  jar: ["box", "资产目录 · JAR 制品"],
  tool: ["bolt", "资产目录 · 算子与调用"],
  unit: ["layers", "资产目录 · 业务单元"],
  model: ["db", "资产目录 · 数据模型"],
  studio: ["edit", "业务单元设计"],
  s07: ["shield", "S07 · 省间通道"],
  card: ["layers", "S07 · 业务知识卡"],
  evidence: ["shield", "S07 · 证据核验"],
  compare: ["compare", "S07 · 样本对拍"],
  sources: ["book", "S07 · 来源索引"],
  settings: ["settings", "服务配置"],
};

const requirements = {
  application_build: ["应用版本", "核对部署记录、制品摘要、内部依赖与业务日的生效区间。"],
  method_and_config: ["方法与配置", "定位总线调用签名及分支，核对配置、字典和视图版本。"],
  permission_equivalence: ["权限等价", "核实原应用的组织、区域和行级限制，并与当前授权求交集。"],
  matched_snapshot: ["同日快照", "锁定业务日期、时区、输入快照及独立的原应用输出。"],
  blind_comparison: ["盲测对拍", "用未参与调试的日期及区域逐项比较，解释核心差异。"],
  business_approval: ["业务签认", "由责任人确认适用口径、范围、有效期和失效条件。"],
};

const groups = [
  ["对象与归属", "branch", [0, 1]],
  ["状态与补值", "clock", [2, 3]],
  ["可见范围", "lock", [4]],
];

const sourceIcons = [
  ["layers", "blue"],
  ["bolt", "purple"],
  ["line", "green"],
];

const catalogKinds = ["unit", "jar", "tool", "model"];
const pilotPages = ["s07", "card", "evidence", "compare", "sources"];

let data,
  unit,
  page,
  tab = 0,
  toastTimer,
  settings;
const dialog = $("dialog");
const checked = new Set();

function applyTheme(theme) {
  const next = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = next;
  try {
    localStorage.setItem("akg.theme", next);
  } catch {
    // Ignore storage restriction
  }
  const topBtn = $("#theme-btn");
  const railBtn = $("#rail-theme-btn");
  if (topBtn) {
    topBtn.innerHTML = icon(next === "dark" ? "sun" : "moon");
    topBtn.title = next === "dark" ? "切换浅色主题" : "切换深色主题";
    topBtn.setAttribute("aria-label", topBtn.title);
  }
  if (railBtn) {
    railBtn.innerHTML = `${icon(next === "dark" ? "sun" : "moon")}<span>${next === "dark" ? "浅色模式" : "深色模式"}</span>`;
  }
}

function applyRailState(compact) {
  const next = Boolean(compact);
  document.body.classList.toggle("rail-compact", next);
  try {
    localStorage.setItem("akg.railCompact", next ? "1" : "0");
  } catch {
    // Ignore storage restriction
  }
  const btn = $("#rail-compact-btn");
  if (btn) {
    btn.innerHTML = icon(next ? "panel-open" : "panel-close");
    btn.setAttribute("aria-pressed", String(next));
    btn.setAttribute("aria-label", next ? "展开导航栏" : "切换紧凑图标栏");
    btn.title = next ? "展开导航栏 (224px)" : "切换紧凑图标栏 (56px)";
  }
}

function applyRailOpen(open) {
  const isDesktop = window.innerWidth > 1100;
  const nextOpen = Boolean(open);
  if (isDesktop) {
    document.body.classList.toggle("rail-closed", !nextOpen);
    document.body.classList.remove("menu");
    try {
      localStorage.setItem("akg.railOpen", nextOpen ? "1" : "0");
    } catch {
      // Ignore storage restriction
    }
  } else {
    document.body.classList.toggle("menu", nextOpen);
  }
  const menuBtn = $("#nav-menu-btn");
  if (menuBtn) {
    menuBtn.setAttribute("aria-expanded", String(nextOpen));
    menuBtn.title = nextOpen ? "收起导航栏" : "展开导航栏";
  }
}

function initPreferences() {
  try {
    const savedTheme = localStorage.getItem("akg.theme");
    if (savedTheme === "dark" || savedTheme === "light") applyTheme(savedTheme);
    else applyTheme("light");
    applyRailState(localStorage.getItem("akg.railCompact") === "1");
    const savedOpen = localStorage.getItem("akg.railOpen");
    if (window.innerWidth > 1100) applyRailOpen(savedOpen !== "0");
    else applyRailOpen(false);
  } catch {
    applyTheme("light");
    applyRailState(false);
  }
}

function notify(message, tone = "info") {
  clearTimeout(toastTimer);
  const el = $("#notice");
  el.dataset.tone = tone;
  el.innerHTML = message
    ? `${icon(tone === "success" ? "check" : tone === "error" ? "alert" : "bolt")}<span>${html(message)}</span>`
    : "";
  if (message) {
    toastTimer = setTimeout(() => {
      el.textContent = "";
      delete el.dataset.tone;
    }, 3000);
  }
}

function modal(titleText, content, mode = "") {
  dialog.className = mode;
  if (mode === "palette") {
    dialog.setAttribute("aria-label", titleText);
    dialog.removeAttribute("aria-labelledby");
    $("#modal").innerHTML = content;
  } else {
    dialog.removeAttribute("aria-label");
    dialog.setAttribute("aria-labelledby", "dialog-title");
    $("#modal").innerHTML = `<div class="panel-title"><h2 id="dialog-title">${html(titleText)}</h2>
      ${small("close", "close", "关闭")}</div><div class="modal-body">${content}</div>`;
  }
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

dialog.addEventListener("click", (e) => {
  if (e.target === dialog) dialog.close();
});

function confirmModal({
  title: titleText,
  message,
  confirmLabel = "确认",
  cancelLabel = "取消",
  tone = "primary",
}) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (ok) => {
      if (settled) return;
      settled = true;
      dialog.removeEventListener("close", onClose);
      if (dialog.open) dialog.close();
      resolve(ok);
    };
    const onClose = () => finish(false);
    dialog.addEventListener("close", onClose);
    modal(
      titleText,
      `<p>${html(message)}</p>
      <div class="confirm-actions">
        <button type="button" class="btn" data-confirm="cancel">${html(cancelLabel)}</button>
        <button type="button" class="btn ${tone === "danger" ? "danger" : "primary"}" data-confirm="ok">${html(confirmLabel)}</button>
      </div>`,
    );
    $("#modal").querySelector('[data-confirm="cancel"]').onclick = () => finish(false);
    $("#modal").querySelector('[data-confirm="ok"]').onclick = () => finish(true);
    $("#modal").querySelector('[data-confirm="ok"]').focus();
  });
}

function setCrumb(items) {
  $("#crumb").innerHTML = items
    .map((item, idx) => {
      const prefix = idx ? icon("arrow") : "";
      if (item.current) return `${prefix}<strong>${html(item.label)}</strong>`;
      if (!item.href) return `${prefix}<span class="crumb-parent">${html(item.label)}</span>`;
      return `${prefix}<a href="${html(item.href)}">${html(item.label)}</a>`;
    })
    .join("");
}

function title(name, description, actions = "", tags = "") {
  return `<section class="intro"><div><div class="heading"><h1>${html(name)}</h1>${tags}</div>
    <p>${html(description)}</p></div><div class="actions">${actions}</div></section>`;
}

function renderSidebarNav() {
  const isCatalog = catalogKinds.includes(page);
  const isPilot = pilotPages.includes(page);
  const dirtyStudio = typeof studio?.isDirty === "function" && studio.isDirty();
  const pendingCount = unit ? Math.max(0, unit.required_evidence.length - checked.size) : 0;
  const items = [
    { group: "工作空间" },
    { id: "graph", href: "#graph", icon: "graph", label: "业务知识图谱", active: page === "graph" },
    { id: "unit", href: "#unit", icon: "layers", label: "资产目录", active: isCatalog },
    {
      id: "studio",
      href: "#studio",
      icon: "edit",
      label: "业务单元设计",
      active: page === "studio",
      dirty: dirtyStudio,
    },
    { group: "取证试点" },
    {
      id: "s07",
      href: "#s07",
      icon: "shield",
      label: "S07 · 省间通道",
      active: isPilot,
      badge: pendingCount > 0 ? String(pendingCount) : "",
    },
    { group: "环境" },
    { id: "settings", href: "#settings", icon: "settings", label: "服务配置", active: page === "settings" },
  ];
  $("#nav").innerHTML = items
    .map((entry) => {
      if (entry.group) return `<h3>${entry.group}</h3>`;
      return `<a href="${entry.href}" title="${html(entry.label)}" aria-label="${html(entry.label)}" ${
        entry.active ? 'aria-current="page"' : ""
      }>${icon(entry.icon)}<span class="nav-label">${html(entry.label)}</span>${
        entry.dirty ? '<span class="nav-dot" title="有未保存更改"></span>' : ""
      }${entry.badge ? `<small>${entry.badge}</small>` : ""}</a>`;
    })
    .join("");
}

function syncNavDirty() {
  if (unit) renderSidebarNav();
}

function pilotShell(activeId, heading, description, actionsHtml, bodyHtml) {
  const tabs = [
    ["s07", "通道关系"],
    ["card", "业务知识卡"],
    ["evidence", `证据核验 (${checked.size}/${unit.required_evidence.length})`],
    ["compare", "样本对拍"],
    ["sources", "来源索引"],
  ];
  const returnCtx = typeof knowledgeGraph !== "undefined" ? knowledgeGraph.getReturnContext() : null;
  const returnBtn = returnCtx
    ? `<button type="button" class="btn kg-return-btn" data-graph-return>${icon("chevron-left")}<span>返回 · ${html(returnCtx.originLabel)}</span></button>`
    : "";
  return (
    title(
      heading,
      description,
      returnBtn + actionsHtml,
      `<code class="unit">${html(unit.unit)}</code>${epistemicBadge("knowledge", "仅知识模式 · 不可直调")}`,
    ) +
    `<div class="pilot-bar"><div class="segmented" role="navigation" aria-label="S07 试点子视图">${tabs
      .map(
        ([id, label]) =>
          `<a href="#${id}" ${activeId === id ? 'aria-current="page"' : ""}>${html(label)}</a>`,
      )
      .join("")}</div></div>` +
    bodyHtml
  );
}

function parseRoute() {
  const rawHash = location.hash.slice(1);
  const [rawPage, rawQuery = ""] = rawHash.split("?");
  const params = new URLSearchParams(rawQuery);
  const targetPage = Object.hasOwn(pages, rawPage) ? rawPage : "graph";
  return { targetPage, params };
}

function navigate() {
  generation++;
  report = null;
  if (dialog.open) dialog.close();
  document.body.classList.remove("menu");
  const { targetPage, params } = parseRoute();
  page = targetPage;
  document.body.classList.toggle("is-graph-page", page === "graph");
  renderSidebarNav();

  if (page === "graph") setCrumb([{ label: "工作台" }, { label: "业务知识图谱", current: true }]);
  else if (catalogKinds.includes(page))
    setCrumb([
      { label: "工作台", href: "#graph" },
      { label: "资产目录", href: "#unit" },
      { label: pages[page][1].replace("资产目录 · ", ""), current: true },
    ]);
  else if (pilotPages.includes(page))
    setCrumb([
      { label: "取证试点", href: "#s07" },
      { label: pages[page][1].replace("S07 · ", ""), current: true },
    ]);
  else setCrumb([{ label: "工作台", href: "#graph" }, { label: pages[page][1], current: true }]);

  $("#main").innerHTML = {
    studio: studio.render,
    graph: knowledgeGraph.render,
    jar: knowledgeGraph.catalog,
    tool: knowledgeGraph.catalog,
    unit: knowledgeGraph.catalog,
    model: knowledgeGraph.catalog,
    s07: overview,
    card,
    evidence,
    compare: comparePage,
    sources,
    settings: serviceSettings,
  }[page]();

  if (page === "settings" && settings) {
    serviceDetail("gateway");
    serviceDetail("llm");
  }
  if (page === "s07") renderTable();
  knowledgeGraph.onNavigate(page, params);
  if (page === "compare") resetComparison();
  if (page === "studio") {
    studio.onNavigate();
    if (params.has("ast")) void studio.openAst(params.get("ast"));
    else if (params.has("checks")) void studio.openAst(params.get("checks"), "checks");
  }
  window.scrollTo(0, 0);
}

function wires(reverse) {
  return `<svg class="wires ${reverse ? "reverse" : ""}" viewBox="0 0 160 216" preserveAspectRatio="none" aria-hidden="true">
    <path d="M0 32 H38 C88 32 64 108 118 108 H160 M0 108 H160 M0 184 H38 C88 184 64 108 118 108"/>
    ${[32, 108, 184].map((y) => `<circle cx="3" cy="${y}" r="4"/>`).join("")}
    <circle cx="157" cy="108" r="4"/></svg>`;
}

function graph() {
  return `<div class="canvas">
    <div class="map">
      <div class="stack">${unit.candidates
        .map(
          (item, i) => `<button type="button" class="node" data-action="candidate-${i}">
        ${tile(...sourceIcons[i])}<span>${html(item.object)}<code>${html(item.table)}</code></span></button>`,
        )
        .join("")}</div>
      ${wires(false)}
      <a href="#card" class="hub">
        <div class="hub-kicker">
          <code class="unit">${html(unit.unit)}</code>
          ${epistemicBadge("knowledge", "业务知识单元")}
        </div>
        <strong>${html(unit.title)}</strong>
        <span class="hub-meta">${unit.candidates.length} 张候选表 · ${unit.unknowns.length} 项待核规则</span>
      </a>
      ${wires(true)}
      <div class="stack">${groups
        .map(
          ([label, symbol, items], i) => `<button type="button" class="node rule" data-action="group-${i}">
        ${tile(symbol, "sand")}<span>${label}</span><small>${items.length} 项待核</small></button>`,
        )
        .join("")}</div>
    </div>
  </div>`;
}

function overview() {
  return pilotShell(
    "s07",
    unit.title,
    unit.question,
    button("export", "download", "导出知识卡") +
      `<a class="btn primary" href="#compare">${icon("compare")}样本对拍</a>`,
    `<section class="panel graph">
      <div class="panel-title"><h2>${icon("graph")}候选关联拓扑</h2>
      <div class="legend"><span>候选数据源</span><span>业务单元</span><span>待核规则</span></div>
      ${small("expand", "full", "放大关联图")}</div>${graph()}</section>
    <section class="panel records"><div class="tools">
      <div id="tabs" class="segmented"></div>
      <label class="field">${icon("search")}<input id="filter" type="search" aria-label="筛选当前列表" placeholder="搜索对象或表名"></label>
    </div><div id="results"></div></section>`,
  );
}

function table(headers, rows) {
  return `<div class="scroll"><table><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function sourceRows() {
  return unit.evidence.map((e, i) => [
    tile("file") + `<strong>${html(e.project)}</strong>`,
    `<code>${html(e.ref)}</code>`,
    html(e.scope),
    detailButton("source-" + i),
  ]);
}

const detailButton = (key) =>
  `<button type="button" class="text" data-action="${key}">查看详情 ${icon("arrow")}</button>`;

function renderTable() {
  const sets = [unit.candidates, unit.unknowns, unit.evidence];
  const names = ["候选数据源", "待核问题", "来源依据"];
  $("#tabs").innerHTML = names
    .map(
      (label, i) =>
        `<button type="button" data-action="tab-${i}" aria-pressed="${tab === i}">${label} <b>${sets[i].length}</b></button>`,
    )
    .join("");
  const filter = $("#filter");
  filter.placeholder = ["搜索对象或表名", "搜索待核问题", "搜索来源依据"][tab];
  const q = filter.value.trim().toLowerCase();
  const rows = [
    unit.candidates.map((c, i) => [
      tile(...sourceIcons[i]) + `<strong>${html(c.object)}</strong>`,
      `<code>${html(c.table)}</code>${small("copy-" + i, "copy", "复制表名")}`,
      html(c.caution),
      detailButton("candidate-" + i),
    ]),
    unit.unknowns.map((name, i) => [
      tile("help", "sand") + `<strong>${html(name)}</strong>`,
      groups.find((g) => g[2].includes(i))[0],
      epistemicBadge("gap", "待核实"),
      detailButton("unknown-" + i),
    ]),
    sourceRows(),
  ][tab].filter((row, i) =>
    [sets[tab][i]]
      .flatMap((item) => (typeof item === "string" ? [item] : Object.values(item)))
      .join(" ")
      .toLowerCase()
      .includes(q),
  );
  const headers = [
    ["业务对象", "候选表名", "核查要点", "操作"],
    ["待核问题", "规则分类", "状态", "操作"],
    ["来源项目", "文件路径", "证据范围", "操作"],
  ];
  $("#results").innerHTML = rows.length
    ? table(headers[tab], rows)
    : `<div class="empty">没有匹配项 <button type="button" class="text" data-action="clear">清空搜索</button></div>`;
}

function fields(entries) {
  return `<dl>${entries.map(([k, v]) => `<dt>${html(k)}</dt><dd>${html(v)}</dd>`).join("")}</dl>`;
}

function fieldsHtml(entries) {
  return `<dl>${entries
    .map(([k, v, rawHtml]) => `<dt>${html(k)}</dt><dd>${rawHtml ? v : html(v)}</dd>`)
    .join("")}</dl>`;
}

function card() {
  return pilotShell(
    "card",
    "S07 业务知识卡",
    unit.question,
    button("export", "download", "导出知识卡") + button("fork", "edit", "复制为草稿", "primary"),
    `<section class="panel"><div class="panel-title"><h2>${icon("layers")}${html(unit.unit)} · ${html(unit.title)}</h2>
      ${epistemicBadge("knowledge", "仅知识模式")}</div>${fields([
        ["知识版本", unit.version],
        ["输入条件", unit.inputs.join("、")],
        ["相关术语", unit.terms.join("、")],
        ["使用边界", unit.guidance],
        ["知识修订", data.unit.revision],
        ["工具名称", "describe_application_knowledge"],
        ["允许执行", "否（等待现场证据核验与业务签认）"],
      ])}</section>
    <section class="panel"><div class="panel-title"><h2>待核问题</h2><a class="text" href="#evidence">核对证据 ${icon("arrow")}</a></div>
    ${fields(unit.unknowns.map((v, i) => ["Q0" + (i + 1), v]))}</section>`,
  );
}

function sources() {
  return pilotShell(
    "sources",
    "来源索引",
    "引用来自 Data Gateway，仅说明已有核查范围，不授予生产读取权。",
    `<a class="btn" href="#s07">${icon("graph")}返回通道关系</a>`,
    `<section class="panel">${table(["来源项目", "文件路径", "证据范围", "操作"], sourceRows())}</section>`,
  );
}

function evidence() {
  const total = unit.required_evidence.length;
  const pct = total ? Math.round((checked.size / total) * 100) : 0;
  return pilotShell(
    "evidence",
    "证据核验清单",
    "勾选仅记录本页会话的查阅进度，刷新即清除。查阅进度不等同于验收，所有证据仍待现场确认。",
    button("review", "download", "导出查阅清单"),
    `<section class="panel">
      <div class="panel-title">
        <h2>${icon("shield")}S07 直调所需六类证据</h2>
        <span id="progress" class="tabular" role="status">已查阅 ${checked.size} / ${total} (${pct}%)</span>
      </div>
      <div class="evidence-progress">
        <progress id="evidence-bar" value="${checked.size}" max="${total}" aria-label="本会话已查阅比例"></progress>
        ${epistemicBadge("gap", "会话查阅状态 · 非生产授权")}
      </div>
      ${unit.required_evidence
        .map((key) => {
          const [name, desc] = requirements[key] || [key, "待补充说明"];
          const isRead = checked.has(key);
          return `<label class="review"><input type="checkbox" value="${html(key)}" ${isRead ? "checked" : ""}>
        <span><strong>${html(name)}</strong><code>${html(key)}</code><span>${html(desc)}</span></span>
        ${isRead ? epistemicBadge("verified", "本会话已阅") : epistemicBadge("gap", "待取证")}</label>`;
        })
        .join("")}
    </section>`,
  );
}

let report,
  generation = 0;

function comparePage() {
  return pilotShell(
    "compare",
    "样本对拍",
    "按稳定业务键独立比较两份 S07 快照。对拍结果仅适用于输入样本。",
    `<a class="btn" href="#card">${icon("layers")}查看知识卡</a>`,
    `<section class="panel"><div class="panel-title"><h2>${icon("compare")}选择比对清单</h2>
    ${epistemicBadge("synthetic", "当前部署内存处理")}</div><div class="form">
    <label>数据来源<select id="sample">
      <option value="changed">合成演练 · 等行数差异</option>
      <option value="derived">合成演练 · 独立复现</option>
      <option value="partial">合成演练 · 覆盖不全</option>
      <option value="local">本地 JSON 文件</option></select></label>
    <div class="files"></div>
    <p>仅使用获准的 <code>akg.s07.snapshot/1</code> 数据，两份合计不超过 2 MiB。文件将发送到当前 AKG 部署进行内存比对。</p>
    <div class="actions">${button("run", "compare", "开始对拍", "primary")}${button("reset", "close", "重置")}</div>
    </div></section><div id="report" aria-live="polite"></div>`,
  );
}

function resetComparison() {
  generation++;
  report = null;
  $("#report").innerHTML = "";
  $('[data-action="run"]').disabled = false;
  const sample = $("#sample").value;
  $(".files").innerHTML = ["参照清单", "候选清单"]
    .map((name, i) => {
      const snapshot = i ? data.samples[sample] : data.reference;
      return sample === "local"
        ? `<label>${name}<input type="file" accept=".json,application/json"></label>`
        : `<div>${name}<strong>${html(snapshot.evidence_ref)}</strong>${snapshot.rows.length} 行 · ${
            snapshot.complete ? "完整快照" : "覆盖不全"
          }</div>`;
    })
    .join("");
}

const reasons = {
  coverage: "覆盖不全",
  same_evidence: "两份证据引用相同",
  empty_sample: "双方样本为空",
  duplicate_identity: "业务键重复",
  application: "应用",
  build: "应用版本",
  definition: "业务定义",
  config_revision: "配置",
  business_date: "业务日",
  timezone: "时区",
  sender: "送端",
  receiver: "受端",
  access_revision: "权限",
  source_snapshot: "数据快照",
};

function renderReport(result, counts = {}) {
  const { status, differences, blockers, unresolved, duplicates, inputs } = result;
  const verdictMeta = {
    sample_match: ["verified", "check", "样本匹配", "两份快照在有效业务键与核查字段上完全一致（不授予直调权）。"],
    different: ["blocked", "alert", `存在 ${differences.length} 项差异`, "候选与参照清单存在成员或字段值差异，需逐项核查原因。"],
    inconclusive: ["gap", "alert", "无法判定", "输入覆盖不全或存在阻断条件，当前无法给出匹配结论。"],
  }[status];
  const hints = blockers.map((b) => reasons[b] || b);
  const repeats = Object.entries(duplicates).flatMap(([side, items]) =>
    Object.entries(items).map(
      ([id, n]) => (side === "reference" ? "参照" : "候选") + " · " + id + " × " + n,
    ),
  );
  const rows = differences.map((d) => {
    const kind = d.field === "membership" ? (d.reference ? "is-missing" : "is-added") : "is-changed";
    const kindLabel =
      d.field === "membership" ? (d.reference ? "− 成员缺失" : "+ 新增成员") : `≠ ${d.field}`;
    return [
      `<strong>${html(d.id)}</strong>`,
      `<span class="diff-badge ${kind}">${html(kindLabel)}</span>`,
      `<code>${html(d.reference)}</code>`,
      `<code>${html(d.candidate)}</code>`,
    ];
  });
  const gaps = unresolved.map((d) => [`<code>${html(d.id)}</code>`, html(d.field)]);
  const refRows = counts.refRows ?? inputs[0]?.rows ?? "—";
  const candRows = counts.candRows ?? inputs[1]?.rows ?? "—";
  return `<section class="panel">
    <div class="verdict-banner is-${verdictMeta[0]}">
      <div class="verdict-title">
        ${icon(verdictMeta[1])}
        <div><strong>${verdictMeta[2]}</strong><small>${verdictMeta[3]}</small></div>
      </div>
      ${button("save", "download", "导出报告")}
    </div>
    <div class="kpi-strip">
      <div class="kpi-cell"><span>参照证据行</span><strong>${html(refRows)}</strong></div>
      <div class="kpi-cell"><span>候选证据行</span><strong>${html(candRows)}</strong></div>
      <div class="kpi-cell"><span>差异明细数</span><strong>${rows.length}</strong></div>
      <div class="kpi-cell"><span>未决字段数</span><strong>${gaps.length}</strong></div>
    </div>
    ${hints.length ? `<p class="warning">核查范围或阻断原因 · ${html(hints.join("、"))}</p>` : ""}
    ${repeats.length ? `<p class="warning">重复业务键 · ${html(repeats.join("、"))}</p>` : ""}
    ${rows.length ? table(["业务键", "差异类型", "参照值", "候选值"], rows) : ""}
    ${gaps.length ? table(["待核业务键", "未确定字段"], gaps) : ""}
    ${fields(inputs.map((r, i) => [i ? "候选证据" : "参照证据", r.ref + " · " + r.sha256]))}
  </section>`;
}

async function runComparison() {
  const id = ++generation;
  const submit = $('[data-action="run"]');
  submit.disabled = true;
  $("#report").innerHTML = `<div class="panel"><div class="panel-body"><div class="skeleton skeleton-bar"></div></div></div>`;
  report = null;
  try {
    const sample = $("#sample").value;
    let reference = data.reference,
      candidate = data.samples[sample];
    if (sample === "local") {
      const files = [...document.querySelectorAll('main input[type="file"]')].map(
        (input) => input.files[0],
      );
      if (files.some((file) => !file)) throw Error("请分别选择参照清单和候选清单。");
      if (files[0].size + files[1].size > 2097152) throw Error("文件合计超过 2 MiB，请缩小样本范围。");
      [reference, candidate] = await Promise.all(files.map(async (file) => JSON.parse(await file.text())));
    }
    if (id !== generation) return;
    const res = await fetch("/api/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reference, candidate }),
    });
    if (!res.ok)
      throw Error(res.status === 413 ? "数据超过 2 MiB。" : "请检查快照格式、业务日期、范围和行字段。");
    const result = await res.json();
    if (id !== generation) return;
    report = result;
    $("#report").innerHTML = renderReport(result, {
      refRows: Array.isArray(reference?.rows) ? reference.rows.length : undefined,
      candRows: Array.isArray(candidate?.rows) ? candidate.rows.length : undefined,
    });
    $("#report").scrollIntoView({ block: "nearest" });
  } catch (err) {
    if (id === generation) {
      const msg =
        err instanceof SyntaxError
          ? "无法解析 JSON，请检查所选文件。"
          : err instanceof TypeError
            ? "无法连接工作台，请检查部署服务。"
            : err.message;
      $("#report").innerHTML = `<section class="panel"><p class="warning">${html(msg)}</p></section>`;
    }
  } finally {
    if (id === generation) submit.disabled = false;
  }
}

function download(name, content, prefix = "AKG-S07") {
  const link = document.createElement("a");
  link.download = prefix + "-" + name + ".json";
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(content, null, 2)], { type: "application/json" }),
  );
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/* ---------- Non-Destructive Global Command Palette (⌘K) ---------- */
let paletteTimer,
  paletteReqId = 0,
  paletteItems = [],
  paletteIndex = 0;

function openCommandPalette() {
  const isDark = document.documentElement.dataset.theme === "dark";
  modal(
    "全局命令面板",
    `<div class="palette-box">
      <label class="palette-search">${icon("search")}
        <input type="text" id="palette-input" aria-label="搜索图谱节点、页面或命令" autocomplete="off" placeholder="输入页面名、单元/算子/表名或操作…">
        <span class="palette-esc">ESC</span>
        ${small("close", "close", "关闭命令面板")}
      </label>
      <div class="palette-list" id="palette-list" role="listbox"></div>
      <div class="palette-foot">
        <span>↑↓ 选择 · Enter 执行 · Esc 关闭</span>
        <span>当前页：${html(pages[page]?.[1] || "工作台")}</span>
      </div>
    </div>`,
    "palette",
  );

  const staticCommands = [
    { group: "页面导航", icon: "graph", title: "业务知识图谱", sub: "首页 · 聚合总览、聚焦脑图与四列血缘", run: () => (location.hash = "graph") },
    { group: "页面导航", icon: "layers", title: "资产目录 · 业务单元", sub: "按目录检索业务知识单元", run: () => (location.hash = "unit") },
    { group: "页面导航", icon: "box", title: "资产目录 · JAR 制品", sub: "按制品摘要查看静态调用路径", run: () => (location.hash = "jar") },
    { group: "页面导航", icon: "bolt", title: "资产目录 · 算子与调用", sub: "浏览计算候选、静态调用和本地契约", run: () => (location.hash = "tool") },
    { group: "快捷操作", icon: "bolt", title: "蒸馏结果 · 隔离算子", sub: "查看 MCP 示例、来源和未提取原因", run: () => knowledgeGraph.openOperators() },
    { group: "页面导航", icon: "db", title: "资产目录 · 数据模型", sub: "按数据模型反查字段映射", run: () => (location.hash = "model") },
    { group: "页面导航", icon: "edit", title: "业务单元设计", sub: "编辑 Logic IR、判定规则与执行测试", run: () => (location.hash = "studio") },
    { group: "页面导航", icon: "shield", title: "S07 · 省间通道试点", sub: "候选关系、知识卡、证据核验与对拍", run: () => (location.hash = "s07") },
    { group: "页面导航", icon: "compare", title: "S07 · 样本对拍", sub: "比较参照与候选 JSON 快照", run: () => (location.hash = "compare") },
    { group: "页面导航", icon: "settings", title: "服务配置", sub: "Data Gateway 与 LLM 模型预设", run: () => (location.hash = "settings") },
    { group: "快捷操作", icon: "plus", title: "新建业务单元", sub: "打开空白、复制 S07 或合成示例", run: () => studio.create() },
    { group: "快捷操作", icon: "upload", title: "导入 JAR 静态调用候选", sub: "上传离线分析器产物 akg.tool-candidate/1", run: () => knowledgeGraph.openImport?.() },
    { group: "快捷操作", icon: isDark ? "sun" : "moon", title: isDark ? "切换为浅色主题" : "切换为深色主题", sub: "保存在本地浏览器偏好中", run: () => applyTheme(isDark ? "light" : "dark") },
    { group: "快捷操作", icon: "book", title: "打开使用指南", sub: "查看快捷键与模块说明", run: () => $('[data-action="help"]').click() },
    ...unit.candidates.map((c, i) => ({
      group: "S07 证据与候选",
      icon: "db",
      title: c.object,
      sub: c.table,
      run: () => details("candidate", i),
    })),
    ...unit.evidence.map((e, i) => ({
      group: "S07 证据与候选",
      icon: "file",
      title: e.scope,
      sub: e.ref,
      run: () => details("source", i),
    })),
  ];

  const input = $("#palette-input");
  const listEl = $("#palette-list");

  function renderPalette(graphNodes = []) {
    const q = input.value.trim().toLowerCase();
    const matchedStatic = staticCommands.filter(
      (item) => !q || (item.title + " " + item.sub + " " + item.group).toLowerCase().includes(q),
    );
    const kindLabels = { jar: "JAR", tool: "调用或契约", unit: "单元", model: "模型" };
    const kindIcons = { jar: "box", tool: "bolt", unit: "layers", model: "db" };
    const matchedNodes = graphNodes.map((n) => ({
      group: "知识图谱节点",
      icon: kindIcons[n.kind] || "layers",
      title: n.label,
      sub: `${kindLabels[n.kind] || n.kind} · ${n.code}`,
      run: () => {
        location.hash = `graph?focus=${encodeURIComponent(n.id)}&mode=focus`;
      },
    }));

    paletteItems = [...matchedNodes, ...matchedStatic].slice(0, 24);
    paletteIndex = 0;
    if (!paletteItems.length) {
      listEl.innerHTML = '<p class="empty">没有匹配的页面、节点或命令</p>';
      return;
    }

    let lastGroup = "";
    listEl.innerHTML = paletteItems
      .map((item, idx) => {
        const header = item.group !== lastGroup ? `<div class="palette-group">${html(item.group)}</div>` : "";
        lastGroup = item.group;
        return `${header}<button type="button" class="palette-item" role="option" data-palette-idx="${idx}" aria-selected="${idx === 0}">
          <span class="palette-item-main">${icon(item.icon)}<span><strong>${html(item.title)}</strong><small>${html(item.sub)}</small></span></span>
          ${icon("arrow")}
        </button>`;
      })
      .join("");
  }

  function moveSelection(delta) {
    if (!paletteItems.length) return;
    paletteIndex = (paletteIndex + delta + paletteItems.length) % paletteItems.length;
    listEl.querySelectorAll("[data-palette-idx]").forEach((el, idx) => {
      const active = idx === paletteIndex;
      el.setAttribute("aria-selected", active ? "true" : "false");
      if (active) el.scrollIntoView({ block: "nearest" });
    });
  }

  function executeIndex(idx) {
    const item = paletteItems[idx];
    if (!item) return;
    if (dialog.open) dialog.close();
    item.run();
  }

  input.oninput = () => {
    clearTimeout(paletteTimer);
    const q = input.value.trim();
    renderPalette([]);
    if (!q) return;
    const req = ++paletteReqId;
    paletteTimer = setTimeout(async () => {
      try {
        const res = await fetch("/api/graph/view", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: q, scope: "all", mode: "auto" }),
        });
        if (!res.ok) return;
        const payload = await res.json();
        if (req !== paletteReqId || !input.isConnected) return;
        renderPalette(payload.matches?.items || []);
      } catch {
        // Ignore transient offline error during palette typing
      }
    }, 120);
  };

  input.onkeydown = (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      dialog.close();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      moveSelection(1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      moveSelection(-1);
    } else if (e.key === "Enter") {
      e.preventDefault();
      executeIndex(paletteIndex);
    }
  };

  listEl.onclick = (e) => {
    const row = e.target.closest("[data-palette-idx]");
    if (row) executeIndex(Number(row.dataset.paletteIdx));
  };

  renderPalette([]);
  input.focus();
}

function details(key, i) {
  if (key === "candidate") {
    const source = unit.candidates[i];
    modal(
      source.object,
      fields([
        ["候选表名", source.table],
        ["核查要点", source.caution],
        ["证据范围", unit.evidence[0].scope],
        ["使用边界", unit.guidance],
      ]) +
        button("copy-" + i, "copy", "复制表名") +
        ' <a class="btn primary" href="#sources">来源索引</a>',
    );
  }
  if (key === "source") {
    const e = unit.evidence[i];
    modal(
      "来源依据",
      fields([
        ["项目", e.project],
        ["文件路径", e.ref],
        ["条目", e.item],
        ["引用范围", e.scope],
      ]) + button("ref-" + i, "copy", "复制引用路径"),
    );
  }
  if (key === "unknown" || key === "group") {
    const [name, , items] = key === "group" ? groups[i] : groups.find((g) => g[2].includes(i));
    const questions = key === "group" ? items : [i];
    modal(
      name,
      fields([
        ...questions.map((j) => ["待核问题", unit.unknowns[j]]),
        [
          "取证建议",
          [
            "对照同日归档清单，核查对象粒度、去重依据及历史两端归属。",
            "核实状态映射、跨日边界、缺失值与回退顺序。",
            "比对区域与行级限制，确认当前授权和原应用可见范围。",
          ][groups.findIndex((g) => g[0] === name)],
        ],
      ]) + '<a class="btn primary" href="#evidence">核对证据</a>',
    );
  }
}

document.addEventListener("click", async (event) => {
  const link = event.target.closest("a");
  if (link) {
    document.body.classList.remove("menu");
    if (dialog.open) dialog.close();
    return;
  }
  const action = event.target.closest("[data-action]")?.dataset.action;
  if (!unit && action === "search") return;
  if (!action) return;
  const [key, index] = action.split("-");
  const i = Number(index);
  switch (key) {
    case "rail":
      applyRailState(!document.body.classList.contains("rail-compact"));
      break;
    case "railclose":
      applyRailOpen(false);
      $("#nav-menu-btn")?.focus();
      break;
    case "theme":
      applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
      break;
    case "menu":
      if (window.innerWidth > 1100) applyRailOpen(document.body.classList.contains("rail-closed"));
      else applyRailOpen(!document.body.classList.contains("menu"));
      break;
    case "close":
      dialog.close();
      break;
    case "help":
      modal(
        "AKG 工作台使用指南",
        fields([
          [
            "业务知识图谱",
            "在四列总览与聚焦脑图之间切换，右侧检视器可同步查看 Logic IR、静态血缘与直接关联。",
          ],
          [
            "业务单元设计",
            "桌面端支持左侧规则编排与右侧实时卡片预览 / 合成测试联动。⌘S 保存草稿，测试仅在内存运行。",
          ],
          ["S07 取证试点", "保留仅知识边界。通道关系、知识卡、六类证据、样本对拍与来源索引统一收敛在试点标签内。"],
          ["快捷键", "⌘K / Ctrl+K 全局命令面板 · ⌘S / Ctrl+S 保存草稿 · Esc 关闭弹窗。"],
        ]),
      );
      break;
    case "search":
      openCommandPalette();
      break;
    case "expand":
      modal("S07 候选关联拓扑", graph(), "wide");
      break;
    case "card":
    case "evidence":
      dialog.close();
      location.hash = key;
      break;
    case "fork":
      studio.fork();
      break;
    case "export":
      download("knowledge", data.unit);
      break;
    case "review":
      download("review", {
        revision: data.unit.revision,
        executable: false,
        requirements: unit.required_evidence.map((id) => ({ id, read: checked.has(id) })),
      });
      break;
    case "copy":
    case "ref":
      try {
        await navigator.clipboard.writeText(
          key === "copy" ? unit.candidates[i].table : unit.evidence[i].ref,
        );
        if (dialog.open) event.target.closest("button").textContent = "已复制";
        else notify("已复制表名", "success");
      } catch {
        modal(
          "请手动复制",
          fields([["内容", key === "copy" ? unit.candidates[i].table : unit.evidence[i].ref]]),
        );
      }
      break;
    case "tab":
    case "clear":
      if (key === "tab") tab = i;
      $("#filter").value = "";
      renderTable();
      if (key === "tab") $('#tabs [aria-pressed="true"]').focus();
      else $("#filter").focus();
      break;
    case "defaults":
      for (const kind of ["gateway", "llm"]) {
        $("#" + kind).value = settings.defaults[kind];
        serviceDetail(kind);
      }
      notify("已选择缺省项，保存后生效", "info");
      break;
    case "apply":
      await applySettings();
      break;
    case "probe":
      await checkService(index);
      break;
    case "run":
      await runComparison();
      break;
    case "reset":
      $("#sample").value = "changed";
      resetComparison();
      break;
    case "save":
      if (report) download("comparison", report);
      break;
    default:
      details(key, i);
  }
});

document.addEventListener("input", (e) => {
  if (e.target.id === "filter") renderTable();
});

document.addEventListener("change", (e) => {
  if (["gateway", "llm"].includes(e.target.id)) serviceDetail(e.target.id);
  if (e.target.id === "sample") resetComparison();
  if (page === "compare" && e.target.type === "file") {
    generation++;
    report = null;
    $("#report").replaceChildren();
    $('[data-action="run"]').disabled = false;
  }
  if (page === "evidence" && e.target.type === "checkbox") {
    if (e.target.checked) checked.add(e.target.value);
    else checked.delete(e.target.value);
    const total = unit.required_evidence.length;
    const pct = total ? Math.round((checked.size / total) * 100) : 0;
    $("#progress").textContent = `已查阅 ${checked.size} / ${total} (${pct}%)`;
    if ($("#evidence-bar")) {
      $("#evidence-bar").value = checked.size;
      $("#evidence-bar").max = total;
    }
    const row = e.target.closest(".review");
    const badge = row?.querySelector(".badge");
    if (badge) {
      badge.outerHTML = e.target.checked
        ? epistemicBadge("verified", "本会话已阅")
        : epistemicBadge("gap", "待取证");
    }
    const segLink = document.querySelector('.pilot-bar a[href="#evidence"]');
    if (segLink) segLink.textContent = `证据核验 (${checked.size}/${total})`;
    renderSidebarNav();
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") document.body.classList.remove("menu");
  if (unit && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    openCommandPalette();
  }
});

async function init() {
  initPreferences();
  document.querySelectorAll("[data-icon]").forEach((item) => (item.outerHTML = icon(item.dataset.icon)));
  if (!/Mac|iPhone|iPad/.test(navigator.platform)) $("#search kbd").textContent = "Ctrl K";
  try {
    const response = await fetch("/api/workspace");
    if (!response.ok) throw Error();
    data = await response.json();
    unit = data.unit.knowledge;
    try {
      const res = await fetch("/api/settings");
      if (res.ok) settings = await res.json();
    } catch {
      settings = null;
    }
    const envName = settings?.environment || "local";
    const relName = settings?.release ? settings.release.slice(0, 14) : "standalone";
    $("#env-pill").innerHTML = "<b></b><span>" + html(envName) + "</span>";
    $("#version").textContent = "AKG v" + unit.version;
    if ($("#release-meta")) $("#release-meta").textContent = `${envName} · ${relName}`;
    window.addEventListener("hashchange", navigate);
    navigate();
  } catch {
    $("#main").innerHTML = '<section class="panel"><p class="warning" role="alert">无法加载工作区。请确认服务可用后刷新页面。</p></section>';
  }
}

function servicePanel(kind, titleText, symbol, rows) {
  const options = rows.map((row) => {
    const label =
      kind === "llm" && row.model && row.label !== row.model ? row.model + " · " + row.label : row.label;
    return `<option value="${html(row.id)}" ${row.id === settings.selection[kind] ? "selected" : ""}>
      ${html(label)}${row.id === settings.defaults[kind] ? "（缺省）" : ""}${row.available ? "" : " · 缺配置"}</option>`;
  });
  return `<section class="panel">
    <div class="panel-title"><h2>${icon(symbol)}${titleText}</h2><span class="unit">${rows.length} 个预设</span></div>
    <div class="form">
      <label>${titleText === "LLM 模型" ? "选择 LLM 模型" : "选择" + titleText}<select id="${kind}">${options.join("")}</select></label>
      <div id="${kind}-info"></div>
      <div class="actions">${button("probe-" + kind, "link", "检查连接")}<span id="${kind}-result" role="status"></span></div>
    </div></section>`;
}

function serviceSettings() {
  if (!settings) return '<section class="panel"><p class="warning" role="alert">服务配置读取失败，请刷新页面。</p></section>';
  return (
    title(
      "服务配置",
      `${settings.environment} · ${settings.release} · 选择仅保存在当前部署中。`,
      button("defaults", "compare", "恢复缺省") + button("apply", "check", "保存配置", "primary"),
    ) +
    `<div class="services">${servicePanel("gateway", "业务数据网关", "db", settings.gateways)}
    ${servicePanel("llm", "LLM 模型", "layers", settings.models)}</div>
    <p class="settings-note">检查连接仅执行 MCP 初始化或读取模型目录，不提交业务数据、提示词或工具调用。凭据由部署端管理。S07 查阅与对拍不依赖这些连接。</p>`
  );
}

function serviceDetail(kind) {
  const entries = kind === "gateway" ? settings.gateways : settings.models;
  const entry = entries.find((item) => item.id === $("#" + kind).value);
  const policy = entry.context_policy;
  const extra =
    kind === "gateway"
      ? [["传输方式", "Streamable HTTP · MCP"]]
      : [
          ["提供方", entry.provider],
          ["模型名称", entry.model || "未设置"],
          ["上下文窗口", policy ? policy.context_window_tokens.toLocaleString() + " tokens" : "未指定"],
          ["最大输出", policy ? policy.max_output_tokens.toLocaleString() + " tokens" : "未指定"],
        ];
  $("#" + kind + "-info").innerHTML = fieldsHtml([
    ["预设标识", entry.id],
    ["服务地址", entry.url || "未设置"],
    ...extra,
    [
      "配置状态",
      entry.available
        ? epistemicBadge("knowledge", "已配置 · 待检查")
        : epistemicBadge("gap", "缺少地址、模型名或服务端凭据"),
      true,
    ],
  ]);
  $("#" + kind + "-result").innerHTML = "";
  $('[data-action="probe-' + kind + '"]').disabled = !entry.available;
  const pair = selectedServices();
  $('[data-action="apply"]').disabled = Object.keys(pair).every((k) => pair[k] === settings.selection[k]);
}

function selectedServices() {
  return { gateway: $("#gateway").value, llm: $("#llm").value };
}

async function postSettings(route, body) {
  const response = await fetch("/api/" + route, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw Error("请求失败");
  return response.json();
}

async function checkService(kind) {
  const status = $("#" + kind + "-result");
  const control = $('[data-action="probe-' + kind + '"]');
  const select = $("#" + kind);
  const row = select.value;
  select.disabled = control.disabled = true;
  status.textContent = "检查中…";
  try {
    const r = await postSettings("probe", { kind, id: row });
    const reasons = {
      unconfigured: "缺少配置",
      initialized: "MCP 初始化成功",
      listed: "模型目录已确认",
      not_listed: "已连接，目录未列出该模型",
      network: "网络连接失败",
      http: "HTTP " + r.status,
      protocol: "响应格式不兼容",
    };
    status.innerHTML = r.ok
      ? epistemicBadge("verified", reasons[r.reason] || "已连接")
      : epistemicBadge("blocked", reasons[r.reason] || "检查失败");
    status.className = "";
  } catch {
    status.innerHTML = epistemicBadge("blocked", "无法完成检查");
    status.className = "";
  } finally {
    select.disabled = control.disabled = false;
  }
}

async function applySettings() {
  const submit = $('[data-action="apply"]');
  submit.disabled = true;
  try {
    settings = await postSettings("settings", selectedServices());
    if (page === "settings") navigate();
    notify("已保存当前部署的服务选择", "success");
  } catch {
    notify("保存服务选择失败", "error");
    submit.disabled = false;
  }
}

init();
