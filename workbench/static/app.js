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
  play: "M6 3l14 9L6 21z",
  down: "M12 5v14m-6-6 6 6 6-6",
  panel: "M3 4h18v16H3z M9 4v16",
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
};
const icon = (name) =>
  `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
const tile = (name, color = "blue") => `<span class="tile ${color}">${icon(name)}</span>`;
const button = (action, name, label, style = "") =>
  `<button class="btn ${style}" data-action="${action}">${icon(name)}${label}</button>`;
const small = (action, name, label) =>
  `<button class="plain" data-action="${action}" title="${label}" aria-label="${label}">${icon(name)}</button>`;

const pages = {
  graph: ["graph", "业务知识图谱"],
  jar: ["box", "JAR 制品"],
  tool: ["bolt", "MCP 工具"],
  unit: ["layers", "业务知识单元"],
  model: ["db", "数据模型"],
  studio: ["edit", "业务单元设计"],
  s07: ["home", "通道候选关系"],
  card: ["layers", "业务知识卡"],
  evidence: ["shield", "证据核验"],
  compare: ["compare", "样本对拍"],
  sources: ["book", "来源索引"],
  settings: ["panel", "服务配置"],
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
let data,
  unit,
  page,
  tab = 0,
  toastTimer;
const dialog = $("dialog");
const checked = new Set();

function notify(message) {
  clearTimeout(toastTimer);
  $("#notice").textContent = message;
  toastTimer = setTimeout(() => ($("#notice").textContent = ""), 2800);
}

function modal(title, content, wide = false) {
  dialog.className = wide ? "wide" : "";
  $("#modal").innerHTML = `<div class="panel-title"><h2 id="dialog-title">${html(title)}</h2>
    ${small("close", "close", "关闭")}</div><div class="modal-body">${content}</div>`;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

function title(name, description, actions = "", tags = "") {
  return `<section class="intro"><div><div class="heading"><h1>${html(name)}</h1>${tags}</div>
    <p>${html(description)}</p></div><div class="actions">${actions}</div></section>`;
}

function navigate() {
  generation++;
  report = null;
  if (dialog.open) dialog.close();
  document.body.classList.remove("menu");
  const key = location.hash.slice(1);
  page = Object.hasOwn(pages, key) ? key : "graph";
  const pilot = ["s07", "card", "evidence", "compare", "sources"];
  const inPilot = pilot.includes(page);
  $("#search span").textContent = inPilot ? "搜索 S07 证据" : "搜索图谱";
  document.title = pages[page][1] + " · AKG 工作台";
  $("#nav").innerHTML = Object.entries(pages)
    .filter(([id]) => inPilot || !pilot.includes(id) || id === "s07")
    .map(
      ([id, [symbol, label]]) =>
        (id === "graph"
          ? "<h3>工作空间</h3>"
          : id === "s07"
            ? "<h3>取证试点</h3>"
            : id === "settings"
              ? "<h3>环境</h3>"
              : "") +
        `<a href="#${id}" ${page === id ? 'aria-current="page"' : ""}>${icon(symbol)}${id === "s07" ? "S07 · 省间通道" : label}
    ${id === "evidence" ? `<small>${unit.required_evidence.length}</small>` : ""}</a>`,
    )
    .join("");
  $("#crumb").innerHTML = `<a href="#graph">工作台</a>${icon("arrow")}<strong>${pages[page][1]}</strong>`;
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
  knowledgeGraph.onNavigate(page);
  if (page === "compare") resetComparison();
  window.scrollTo(0, 0);
}

function wires(reverse) {
  return `<svg class="wires ${reverse ? "reverse" : ""}" viewBox="0 0 160 240" preserveAspectRatio="none" aria-hidden="true">
    <path d="M0 36 H35 C89 36 61 120 119 120 H160 M0 120 H160 M0 204 H35 C89 204 61 120 119 120"/>
    ${[36, 120, 204].map((y) => `<circle cx="3" cy="${y}" r="4"/>`).join("")}
    <circle cx="157" cy="120" r="4"/></svg>`;
}

function graph() {
  return `<div class="canvas">
    <div class="map">
      <div class="stack">${unit.candidates
        .map(
          (item, i) => `<button class="node" data-action="candidate-${i}">
        ${tile(...sourceIcons[i])}<span>${html(item.object)}<code>${html(item.table)}</code></span></button>`,
        )
        .join("")}</div>
      ${wires(false)}
      <a href="#card" class="hub"><span>${html(unit.unit)} · 业务单元</span><strong>${html(unit.title)}</strong>
        <img src="grid.svg" alt=""></a>
      ${wires(true)}
      <div class="stack">${groups
        .map(
          ([label, symbol, items], i) => `<button class="node rule" data-action="group-${i}">
        ${tile(symbol, "sand")}<span>${label}</span><small>${items.length} 项待核</small></button>`,
        )
        .join("")}</div>
    </div>
  </div>`;
}

function overview() {
  return (
    title(
      unit.title,
      unit.question,
      button("export", "download", "导出知识卡") +
        `<a class="btn primary" href="#compare">${icon("compare")}样本对拍</a>`,
      `<code class="unit">${html(unit.unit)}</code><span class="tag">${icon("lock")}仅知识模式</span>`,
    ) +
    `<section class="panel graph">
      <div class="panel-title"><h2>${icon("graph")}知识关联图</h2>
      <div class="legend"><span>候选数据源</span><span>业务单元</span><span>待核规则</span></div>
      ${small("expand", "full", "放大关联图")}</div>${graph()}</section>
    <section class="panel records"><div class="tools">
      <div id="tabs"></div>
      <label class="field">${icon("search")}<input id="filter" type="search" aria-label="筛选当前列表" placeholder="搜索对象或表名"></label>
    </div><div id="results"></div></section>`
  );
}

function table(headers, rows) {
  return `<div class="scroll"><table><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function sourceRows() {
  return unit.evidence.map((e, i) => [
    tile("file") + html(e.project),
    `<code>${html(e.ref)}</code>`,
    html(e.scope),
    detailButton("source-" + i),
  ]);
}
const detailButton = (key) =>
  `<button class="text" data-action="${key}">查看详情 ${icon("arrow")}</button>`;

function renderTable() {
  const sets = [unit.candidates, unit.unknowns, unit.evidence];
  const names = ["候选数据源", "待核问题", "来源依据"];
  $("#tabs").innerHTML = names
    .map(
      (label, i) =>
        `<button data-action="tab-${i}" aria-pressed="${tab === i}">${label} <b>${sets[i].length}</b></button>`,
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
      tile("help", "sand") + html(name),
      groups.find((g) => g[2].includes(i))[0],
      `<span class="tag">待核实</span>`,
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
    : `<div class="empty">没有匹配项 <button class="text" data-action="clear">清空搜索</button></div>`;
}

function fields(entries) {
  return `<dl>${entries.map(([k, v]) => `<dt>${html(k)}</dt><dd>${html(v)}</dd>`).join("")}</dl>`;
}
function card() {
  return (
    title(
      "业务知识卡",
      unit.question,
      button("export", "download", "导出知识卡") + button("fork", "edit", "复制为草稿", "primary"),
    ) +
    `<section class="panel"><div class="panel-title"><h2>${icon("layers")}${html(unit.unit)} · ${html(unit.title)}</h2>
      <span class="tag">仅知识模式</span></div>${fields([
        ["知识版本", unit.version],
        ["输入条件", unit.inputs.join("、")],
        ["相关术语", unit.terms.join("、")],
        ["使用边界", unit.guidance],
        ["知识修订", data.unit.revision],
        ["工具名称", "describe_application_knowledge"],
        ["允许执行", "否"],
      ])}</section>
    <section class="panel"><div class="panel-title"><h2>待核问题</h2><a class="text" href="#evidence">核对证据 →</a></div>
    ${fields(unit.unknowns.map((v, i) => ["Q0" + (i + 1), v]))}</section>`
  );
}
function sources() {
  return (
    title("来源索引", "引用来自 Data Gateway，仅说明已有核查范围。") +
    `<section class="panel">${table(["来源项目", "文件路径", "证据范围", "操作"], sourceRows())}</section>`
  );
}
function evidence() {
  return (
    title(
      "证据核验",
      "勾选仅记录本页会话的查阅进度，刷新即清除。所有证据仍待现场确认。",
      button("review", "download", "导出查阅清单"),
    ) +
    `<section class="panel"><div class="panel-title"><h2>${icon("shield")}S07 直调所需证据</h2>
    <span id="progress" role="status">已查阅 ${checked.size} / ${unit.required_evidence.length}</span></div>
    ${unit.required_evidence
      .map((key) => {
        const [name, desc] = requirements[key] || [key, "待补充说明"];
        return `<label class="review"><input type="checkbox" value="${html(key)}" ${checked.has(key) ? "checked" : ""}>
      <span><strong>${html(name)}</strong><code>${html(key)}</code><span>${html(desc)}</span></span><span class="tag">待取证</span></label>`;
      })
      .join("")}</section>`
  );
}

let report,
  generation = 0;
function comparePage() {
  return (
    title("样本对拍", "按稳定业务键比较两份 S07 快照。对拍结果仅适用于输入样本。") +
    `<section class="panel"><div class="panel-title"><h2>${icon("compare")}选择清单</h2>
    <span class="tag">当前部署处理</span></div><div class="form">
    <label>数据来源<select id="sample">
      <option value="changed">合成演练 · 等行数差异</option>
      <option value="derived">合成演练 · 独立复现</option>
      <option value="partial">合成演练 · 覆盖不全</option>
      <option value="local">本地 JSON 文件</option></select></label>
    <div class="files"></div>
    <p>仅使用获准的 akg.s07.snapshot/1 数据，两份合计不超过 2 MiB。文件将发送到当前 AKG 部署进行内存比对。请确认该环境有权处理输入。</p>
    <div class="actions">${button("run", "compare", "开始对拍", "primary")}${button("reset", "close", "重置")}</div>
    </div></section><div id="report" aria-live="polite"></div>`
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
        : `<div>${name}<strong>${html(snapshot.evidence_ref)}</strong>${snapshot.rows.length} 行 · ${snapshot.complete ? "完整" : "未完成"}</div>`;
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
function renderReport(result) {
  const { status, differences, blockers, unresolved, duplicates, inputs } = result;
  const title = { different: "存在差异", sample_match: "样本匹配", inconclusive: "无法判定" }[status];
  const hints = blockers.map((b) => reasons[b] || b);
  const repeats = Object.entries(duplicates).flatMap(([side, items]) =>
    Object.entries(items).map(
      ([id, n]) => (side === "reference" ? "参照" : "候选") + " · " + id + " × " + n,
    ),
  );
  const rows = differences.map((d) =>
    [
      d.id,
      d.field === "membership" ? (d.reference ? "成员缺失" : "新增成员") : d.field,
      d.reference,
      d.candidate,
    ].map(html),
  );
  const gaps = unresolved.map((d) => [html(d.id), html(d.field)]);
  return `<section class="panel"><div class="panel-title"><h2>${title} · ${rows.length} 项差异</h2>
    ${button("save", "download", "导出报告")}</div>
    ${hints.length ? `<p class="warning">核查范围或覆盖情况 · ${html(hints.join("、"))}</p>` : ""}
    ${repeats.length ? `<p class="warning">重复键 · ${html(repeats.join("、"))}</p>` : ""}
    ${rows.length ? table(["业务键", "差异项", "参照值", "候选值"], rows) : ""}
    ${gaps.length ? table(["待核业务键", "未确定字段"], gaps) : ""}
    ${fields(inputs.map((r, i) => [i ? "候选证据" : "参照证据", r.ref + " · " + r.sha256]))}</section>`;
}

async function runComparison() {
  const id = ++generation;
  const submit = $('[data-action="run"]');
  submit.disabled = true;
  $("#report").textContent = "正在对拍…";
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
    $("#report").innerHTML = renderReport(result);
    $("#report").scrollIntoView({ block: "nearest" });
  } catch (err) {
    if (id === generation)
      $("#report").textContent =
        err instanceof SyntaxError
          ? "无法解析 JSON，请检查所选文件。"
          : err instanceof TypeError
            ? "无法连接工作台，请检查部署服务。"
            : err.message;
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

function search() {
  if (page === "studio" || page === "settings") {
    location.hash = "graph";
    window.addEventListener("hashchange", () => $("#find-node")?.focus(), { once: true });
    return;
  }
  if ($("#find-node")) {
    $("#find-node").focus();
    return;
  }
  modal(
    "搜索知识与证据",
    `<label class="field">${icon("search")}<input type="search" id="query" aria-label="搜索全部内容" placeholder="输入业务术语、表名或证据名称"></label><div id="hits"></div>`,
  );
  const input = $("#query");
  const entries = [
    [unit.title, unit.unit + " " + unit.terms.join(" "), "card"],
    ...unit.candidates.map((c, i) => [c.object, c.table, "candidate-" + i]),
    ...unit.unknowns.map((v, i) => [v, "待核问题", "unknown-" + i]),
    ...unit.required_evidence.map((key) => [requirements[key]?.[0] || key, key, "evidence"]),
    ...unit.evidence.map((e, i) => [e.scope, e.ref, "source-" + i]),
  ];
  input.oninput = () => {
    const query = input.value.toLowerCase().trim();
    $("#hits").innerHTML =
      entries
        .filter(([a, b]) => (a + b).toLowerCase().includes(query))
        .map(
          ([a, b, key]) =>
            `<button class="hit" data-action="${key}">${html(a)}<small>${html(b)}</small></button>`,
        )
        .join("") || '<p class="empty">没有匹配项</p>';
  };
  input.oninput();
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
    case "menu":
      document.body.classList.toggle(matchMedia("(max-width: 800px)").matches ? "menu" : "compact");
      break;
    case "close":
      dialog.close();
      break;
    case "help":
      modal(
        "使用指南",
        fields([
          [
            "业务单元设计",
            "新建或复制知识卡，编排规则，在执行测试中输入合成用例。草稿按部署共享，测试仅在内存运行。",
          ],
          [
            "业务知识图谱",
            "按 JAR、MCP 工具、业务知识单元和数据模型查找依赖。选择候选工具可创建业务单元。",
          ],
          ["通道候选关系", "点选图中的节点可查看候选表、知识卡或待核规则。虚线只表示候选关联。"],
          ["证据核验", "按清单查阅六类取证要求。查阅进度不等同于验收，不能开通直调。"],
          [
            "样本对拍",
            "可选择内置合成样本，或选择两份本地 S07 JSON 快照。导出文件含比对值，请保存在授权目录。",
          ],
          ["快捷键", "⌘ K 或 Ctrl K 搜索，Esc 关闭对话框。"],
        ]),
      );
      break;
    case "search":
      search();
      break;
    case "expand":
      modal("知识关联图", graph(), true);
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
        else notify("已复制表名");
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
      notify("已选择缺省项，保存后生效");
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
  if (e.target.type === "checkbox") {
    if (e.target.checked) checked.add(e.target.value);
    else checked.delete(e.target.value);
    $("#progress").textContent = `已查阅 ${checked.size} / ${unit.required_evidence.length}`;
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") document.body.classList.remove("menu");
  if (unit && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    search();
  }
});

async function init() {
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
    $(".local").innerHTML = "<b></b>" + html(settings?.environment || "环境未知");
    $("#version").textContent = "v" + unit.version;
    window.addEventListener("hashchange", navigate);
    navigate();
  } catch {
    $("#main").innerHTML = '<p role="alert">无法加载工作区。请确认服务可用后刷新页面。</p>';
  }
}

let settings;

function servicePanel(kind, title, symbol, rows) {
  const options = rows.map((row) => {
    const label =
      kind === "llm" && row.model && row.label !== row.model ? row.model + " · " + row.label : row.label;
    return `<option value="${html(row.id)}" ${row.id === settings.selection[kind] ? "selected" : ""}>
      ${html(label)}${row.id === settings.defaults[kind] ? "（缺省）" : ""}${row.available ? "" : " · 缺配置"}</option>`;
  });
  return `<section class="panel">
    <div class="panel-title"><h2>${icon(symbol)}${title}</h2><span class="unit">${rows.length} 个预设</span></div>
    <div class="form">
      <label>选择${title}<select id="${kind}">${options.join("")}</select></label>
      <div id="${kind}-info"></div>
      <div class="actions">${button("probe-" + kind, "link", "检查连接")}<span id="${kind}-result" role="status"></span></div>
    </div></section>`;
}
function serviceSettings() {
  if (!settings) return '<p role="alert">服务配置读取失败，请刷新页面。</p>';
  return (
    title(
      "服务配置",
      settings.environment + " · " + settings.release + " · 选择仅保存在当前部署中。",
      button("defaults", "compare", "恢复缺省") + button("apply", "check", "保存配置", "primary"),
    ) +
    `<div class="services">${servicePanel("gateway", "数据网关", "db", settings.gateways)}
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
  $("#" + kind + "-info").innerHTML = fields([
    ["预设标识", entry.id],
    ["服务地址", entry.url || "未设置"],
    ...extra,
    ["配置状态", entry.available ? "已配置 · 待检查" : "缺少地址、模型名或服务端凭据"],
  ]);
  $("#" + kind + "-result").textContent = "";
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
    status.textContent = reasons[r.reason] || "检查失败";
    status.className = r.ok ? "success" : "failure";
  } catch {
    status.textContent = "无法完成检查";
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
    notify("已保存当前部署的服务选择");
  } catch {
    submit.disabled = false;
    notify("保存失败，请核对配置和目录权限");
  }
}

init();
