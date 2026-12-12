"use strict";

const knowledgeGraph = (() => {
  const columns = {
    jar: ["box", "JAR 制品"],
    tool: ["bolt", "MCP 工具"],
    unit: ["layers", "业务知识单元"],
    model: ["db", "数据模型"],
  };
  const scopes = { all: "全部", fixture: "合成示例", knowledge: "知识契约", draft: "草稿" };
  const relations = {
    static: "静态调用",
    describe: "知识查阅",
    propose: "工具关联",
    mapping: "字段映射",
    candidate: "候选来源",
  };
  let graph, selected, resize, visible, edges;
  const btn = (key, label, symbol, style = "btn") =>
    `<button class="${style}" data-graph="${key}">${icon(symbol)}${label}</button>`;
  function render() {
    return (
      title(
        "业务知识图谱",
        "从应用制品追踪工具和业务逻辑，按数据模型反查关联单元。",
        btn("import", "导入工具候选", "upload") + btn("new", "新建业务单元", "plus", "btn primary"),
      ) +
      `<section id="atlas" class="panel"><div class="tools">
        <div class="graph-scope">${Object.entries(scopes)
          .map(
            ([key, label]) =>
              `<button data-graph="scope:${key}" aria-pressed="${key === "all"}">${label}</button>`,
          )
          .join("")}</div>
        <label class="field">${icon("search")}<input type="search" id="find-node" maxlength="256" aria-label="筛选图谱" placeholder="搜索单元、工具、表或字段"></label>
        </div>
        <div id="graph-results"></div><div id="graph-bar"></div><div id="model-filter"></div>
        <div id="topology" role="region" aria-label="业务知识图谱节点"><p class="empty">读取关系中…</p></div>
        <div class="graph-key"><span>静态路径与显式关联</span><span>待核候选</span><span id="graph-count"></span></div>
        <div id="scope-count"></div></section><div id="inspect" aria-live="polite"></div>`
    );
  }
  function catalog() {
    const descriptions = {
      jar: "按制品摘要定位静态调用路径和相关工具。",
      tool: "从工具进入业务单元设计。静态候选与本地契约均不代表已在线发布。",
      unit: "查看单元定义、Logic IR 和取证状态。",
      model: "按数据模型或字段反查输入输出、引用单元和候选来源。",
    };
    const action =
      page === "unit"
        ? btn("new", "新建业务单元", "plus", "btn primary")
        : page === "jar" || page === "tool"
          ? btn("import", "导入工具候选", "upload", "btn primary")
          : "";
    return (
      title(columns[page][1], descriptions[page], action) +
      `<section id="catalog" class="panel"><div class="tools"><h2 id="found">正在读取…</h2><label class="field">${icon("search")}<input type="search" id="find-node" maxlength="256" aria-label="筛选目录" placeholder="按名称、标识或字段筛选"></label></div><div id="topology"></div><div id="catalog-pages"></div></section><div id="inspect" aria-live="polite"></div>`
    );
  }
  const blankFilters = () => ({ column: "", role: "", left: 0, right: 0 });
  const initial = () => ({
    ...blankFilters(),
    mode: "auto",
    scope: "all",
    focus: "",
    query: "",
    results: 0,
  });
  let state = initial(),
    history = [],
    requestId = 0,
    timer,
    fromCatalog = "";
  function pager(key, part) {
    if (!part || part.pages <= 1) return "";
    return `<span class="graph-pager">
      <button data-graph="prev:${key}" ${part.page === 0 ? "disabled" : ""} aria-label="上一组">‹</button>
      <label><input aria-label="跳转组号" data-jump="${key}" type="number" min="1" max="${part.pages}" value="${part.page + 1}"> / ${part.pages}</label>
      <button data-graph="next:${key}" ${part.page + 1 === part.pages ? "disabled" : ""} aria-label="下一组">›</button></span>`;
  }
  function resultsList() {
    const part = graph.matches;
    const entries = part.items
      .map((n) => {
        const info = n.kind === "unit" ? n.code + " · " + scopes[n.scope] + " · " + n.version : n.code;
        return `<button data-vertex="${n.id}" class="directory-item">${icon(columns[n.kind][0])}<span><strong>${html(n.label)}</strong><code>${html(info)} ${html(n.revision?.slice(0, 10) || "")}</code></span><span>${html(columns[n.kind][1])}</span>${icon("arrow")}</button>`;
      })
      .join("");
    if (page !== "graph") {
      $("#found").textContent = part.total + " 项";
      $("#topology").innerHTML = entries || '<p class="empty">没有匹配项</p>';
      $("#catalog-pages").innerHTML = pager("results", part);
    } else {
      $("#graph-results").innerHTML = state.query
        ? `<div class="result-title"><strong>匹配 ${part.total} 项</strong>${pager("results", part)}<button data-graph="clear" class="text">清空搜索</button></div><div class="graph-hits">${entries}</div>`
        : "";
    }
  }
  function onNavigate(pageName) {
    clearTimeout(timer);
    requestId++;
    resize?.disconnect();
    if (pageName !== "graph" && !Object.hasOwn(columns, pageName)) return;
    graph = null;
    history = [];
    state = initial();
    if (pageName === "graph" && fromCatalog) {
      state.focus = fromCatalog;
      state.mode = "focus";
    }
    fromCatalog = "";
    $("#find-node").oninput = (e) => {
      state = { ...state, ...blankFilters(), query: e.target.value.trim(), results: 0, focus: "" };
      history = [];
      clearTimeout(timer);
      requestId++;
      timer = setTimeout(loadView, 160);
    };
    if (pageName === "graph") {
      resize = new ResizeObserver(connect);
      resize.observe($("#topology"));
    }
    loadView();
  }
  async function loadView() {
    clearTimeout(timer);
    const id = ++requestId;
    const el = $("#topology");
    el.setAttribute("aria-busy", "true");
    try {
      const res = await fetch("/api/graph/view", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...state, kind: page === "graph" ? "" : page }),
      });
      if (!res.ok) throw Error();
      const payload = await res.json();
      if (id !== requestId || !el.isConnected) return;
      graph = payload;
      visible = graph.nodes;
      edges = graph.edges;
      selected = graph.center?.id || "";
      state.focus = selected;
      resultsList();
      if (page === "graph") draw();
      select(selected);
    } catch {
      if (id === requestId) {
        el.innerHTML = '<p class="empty">图谱加载失败，请检查服务与存储后重试。</p>';
        $("#inspect").replaceChildren();
      }
    } finally {
      if (id === requestId) el.removeAttribute("aria-busy");
    }
  }
  function visit(id) {
    if (!graph || !id) return;
    if (page === "graph") {
      if (selected && selected !== id) {
        history.push({ state: { ...state }, label: graph.center.label });
        history = history.slice(-30);
      }
      if (state.query) {
        $("#find-node").value = "";
        state.query = "";
        state.results = 0;
        state.mode = "focus";
      }
    }
    state = { ...state, ...blankFilters(), focus: id };
    loadView();
  }
  // Restrict traversal to one direction at a time. A shared model does not imply
  // that other units using it are also derived from the selected tool.
  function paths(ids, links) {
    const group = new Set(ids);
    for (const [from, to] of [
      ["source", "target"],
      ["target", "source"],
    ]) {
      const reached = new Set(ids);
      const next = new Map();
      for (const edge of links) {
        if (!next.has(edge[from])) next.set(edge[from], []);
        next.get(edge[from]).push(edge[to]);
      }
      for (const id of reached)
        for (const n of next.get(id) || []) {
          reached.add(n);
          group.add(n);
        }
    }
    return group;
  }
  function nodeView(n) {
    const [symbol] = columns[n.kind];
    const subtitle =
      n.kind === "jar"
        ? "静态调用路径"
        : n.kind === "unit"
          ? n.code + "  ·  " + scopes[n.scope]
          : n.kind === "tool"
            ? n.code +
              " · " +
              (n.contract ? "本地契约" : n.static || n.tool?.lineage ? "静态候选" : "草稿引用")
            : n.candidate
              ? n.code
              : "逻辑模型";
    const detail =
      n.kind === "unit"
        ? `<small>${n.fields !== undefined || n.logic_ir ? "Logic IR · " + (n.fields ?? n.logic_ir.mappings.length) + " 个字段映射" : "Logic IR 待提取"}</small>`
        : "";
    return `<button title="${html(n.label + " · " + subtitle)}" class="vertex v-${n.kind}" data-vertex="${n.id}" aria-label="${html(n.label + " · " + subtitle)}" aria-pressed="false">
       ${icon(symbol)}<span><strong>${html(n.label)}</strong><em>${html(subtitle)}</em>${detail}</span></button>`;
  }
  function draw() {
    const center = graph.center;
    const focus = graph.mode === "focus";
    const cols = Object.keys(columns);
    document
      .querySelectorAll("[data-graph^='scope:']")
      .forEach((el) => el.setAttribute("aria-pressed", el.dataset.graph === "scope:" + state.scope));
    const trail = history
      .slice(-3)
      .map(
        (step, i, items) =>
          `<button data-graph="back:${history.length - items.length + i}" title="${html(step.label)}">${html(step.label)}</button>${icon("arrow")}`,
      )
      .join("");
    $("#graph-bar").innerHTML = `<div class="graph-switch">
      <button data-graph="overview" aria-pressed="${!focus}" ${graph.small ? "" : "disabled title='当前范围较大，请缩小范围或使用聚焦脑图'"}>四列总览</button>
      <button data-graph="focus" aria-pressed="${focus}">聚焦脑图</button></div>
      <div class="graph-history">${trail ? `<span>访问记录</span>${trail}` : ""}<strong>${html(center?.label || "未选中")}</strong></div>
      ${history.length ? btn("reset", "回到起点", "home", "text") : ""}`;
    $("#model-filter").innerHTML = center ? mappingFilter(center) : "";
    $("#graph-count").textContent =
      `当前 ${visible.length} / ${graph.total} 个节点 · ${edges.length} / ${graph.relations} 条关系`;
    $("#scope-count").innerHTML = cols
      .map((k) => `<span>${columns[k][1]} <b>${graph.counts[k] || 0}</b></span>`)
      .join("");
    if (!center) {
      $("#topology").innerHTML = '<p class="empty">当前范围没有匹配节点</p>';
      return;
    }
    const column = (kind, label, nodes, part, side = "") => {
      const total = part?.total ?? nodes.length;
      return `<div class="v-column ${side}"><div class="v-heading"><h3>${icon(columns[kind][0])}${label}<b>${total}</b></h3>${pager(side, part)}</div><div class="vertices">${nodes.map(nodeView).join("") || '<span class="graph-gap">暂无关联</span>'}</div></div>`;
    };
    let board;
    if (focus) {
      const k = cols.indexOf(center.kind);
      const wing = (side, i) => {
        const part = graph[side];
        if (!columns[cols[i]]) return "";
        const nodes = part.items.map((id) => visible.find((n) => n.id === id));
        return column(cols[i], columns[cols[i]][1], nodes, part, side);
      };
      board =
        wing("left", k - 1) +
        column(center.kind, "当前焦点", [center], null, "center") +
        wing("right", k + 1);
    } else
      board = cols
        .map((k) =>
          column(
            k,
            columns[k][1],
            visible.filter((n) => n.kind === k),
          ),
        )
        .join("");
    $("#topology").innerHTML =
      `<div id="v-board" class="${focus ? "focus-board" : ""}"><svg aria-hidden="true"></svg>${board}</div>`;
    $("#topology").scrollTop = 0;
    const pane = $("#topology");
    if (focus && pane.scrollWidth > pane.clientWidth) {
      const c = $("#v-board .center").getBoundingClientRect();
      pane.scrollLeft += c.left + c.width / 2 - (pane.getBoundingClientRect().left + pane.clientWidth / 2);
    }
  }
  function mappingFilter(n) {
    if (n.kind !== "model" || n.candidate) return "";
    return `<div class="mapping-filter"><label>模型字段<input id="column-filter" placeholder="精确字段名" maxlength="128" value="${html(state.column)}"></label>
      <label>单元使用方式<select id="role-filter">${[
        ["", "全部方向"],
        ["input", "作为输入"],
        ["output", "作为输出"],
      ]
        .map(
          ([key, label]) =>
            `<option value="${key}" ${state.role === key ? "selected" : ""}>${label}</option>`,
        )
        .join("")}</select></label>
      ${btn("filter", "反查单元", "search")}${btn("unfilter", "清除", "close", "text")}</div>`;
  }
  function connect() {
    const board = $("#v-board");
    if (!board) return;
    const box = board.getBoundingClientRect();
    const boxes = new Map(
      [...board.querySelectorAll("[data-vertex]")].map((el) => [
        el.dataset.vertex,
        el.getBoundingClientRect(),
      ]),
    );
    const highlight = paths([selected], edges);
    const drawn = new Set();
    const directions = new Map();
    for (const edge of edges) {
      const key = edge.source + edge.target;
      if (!directions.has(key)) directions.set(key, new Set());
      directions.get(key).add(edge.mapping?.role || "output");
    }
    board.querySelector("svg").innerHTML = edges
      .map((e) => {
        const key = e.source + e.target;
        if (drawn.has(key)) return "";
        drawn.add(key);
        const a = boxes.get(e.source),
          b = boxes.get(e.target);
        const x = a.right - box.left,
          y = a.top + a.height / 2 - box.top,
          u = b.left - box.left,
          v = b.top + b.height / 2 - box.top,
          m = (x + u) / 2;
        const active = highlight.has(e.source) && highlight.has(e.target);
        const roles = directions.get(key);
        const left = roles.has("input")
          ? `<path d="M${x + 6} ${y - 4} l-5 4 5 4"/>`
          : `<circle cx="${x}" cy="${y}" r="3"/>`;
        const right = roles.has("output") ? `<path d="M${u - 6} ${v - 4} l5 4 -5 4"/>` : "";
        return `<g class="${active ? "is-path" : ""}"><path d="M${x} ${y} C${m} ${y} ${m} ${v} ${u} ${v}" ${e.relation === "candidate" ? 'stroke-dasharray="5 4"' : ""}/>${left}${right}</g>`;
      })
      .join("");
  }
  function lineage(l) {
    return `<details class="lineage"><summary>静态调用路径 · ${l.calls.length} 处调用 · 跳过 ${l.skipped} 项</summary>${fields(
      [
        ["JAR 摘要", l.jar_sha256],
        ...l.calls.flatMap((site, i) => [
          ["调用点 " + (i + 1), site.caller + " @ " + site.offset + " → " + site.callee],
          ["类摘要", site.class_sha256],
        ]),
      ],
    )}</details>`;
  }
  const mapping = (m) =>
    m.role === "input"
      ? m.model + "." + m.column + " → " + m.field
      : m.field + " → " + m.model + "." + m.column;
  const specs = (ir) => [
    ["取数规约", ir.access || "待提取"],
    ["修补规约", ir.repair || "待提取"],
    ["计算与组装", ir.assembly || "待提取"],
    ["工具关联", ir.tools.map((t) => t.provider + " / " + t.name).join("、") || "待关联"],
    ["字段映射", ir.mappings.map(mapping).join("\n") || "待映射"],
  ];
  function select(id) {
    selected = id;
    const n = graph.center;
    if (!n) {
      $("#inspect").replaceChildren();
      return;
    }
    const related = paths([id], edges);
    document.querySelectorAll("[data-vertex]").forEach((el) => {
      el.setAttribute("aria-pressed", el.dataset.vertex === id);
      el.classList.toggle("related", related.has(el.dataset.vertex));
    });
    connect();
    const links = edges.filter((e) => e.source === id || e.target === id);
    const peers = links
      .map((e) => {
        const other = visible.find((p) => p.id === (e.source === id ? e.target : e.source));
        return `<button data-graph="peer:${other.id}" class="peer">${icon(columns[other.kind][0])}<span><strong>${html(other.label)}</strong><small>${relations[e.relation]}${e.mapping ? " · " + html(mapping(e.mapping)) : e.caution ? " · " + html(e.caution) : ""}</small></span>${icon("arrow")}</button>`;
      })
      .join("");
    let info = [],
      extra = "",
      actions = "";
    if (n.kind === "unit") {
      const ir = n.logic_ir;
      info = [
        ["业务定义", n.question || "待补充"],
        ["定义版本", n.version + " · " + scopes[n.scope] + " · " + n.revision.slice(0, 10)],
        ...(ir
          ? specs(ir)
          : [["Logic IR", "待提取应用制品、调用路径与判定逻辑。三张候选表尚无字段映射。"]]),
        ["待核问题", n.unknowns.join("、") || "未登记"],
      ];
      if (ir)
        extra = ir.tools
          .filter((t) => t.lineage)
          .map((t) => lineage(t.lineage))
          .join("");
      actions = ir
        ? btn("open", n.draft ? "编辑业务单元" : "查看示例 IR", "edit")
        : '<a class="btn" href="#s07">查看取证试点</a>' + btn("fork", "复制为草稿", "copy");
    } else if (n.kind === "tool") {
      info = [
        ["提供方", n.code],
        [n.tool.lineage ? "静态路径摘要" : "契约指纹或修订", n.tool.revision],
        [
          "用途",
          n.contract
            ? "本地注册契约仅供查阅 S07，未检查当前网关的发布状态。"
            : "候选或草稿引用，未授予业务执行权。",
        ],
      ];
      if (n.tool.lineage) extra = lineage(n.tool.lineage);
      actions = btn("promote", "升格为业务单元", "plus", "btn primary");
    } else if (n.kind === "jar") {
      info = [
        ["制品摘要", n.code],
        ["覆盖范围", "显式 JVM 调用指令，仅证明静态引用。"],
      ];
      extra = graph.lineages.map(lineage).join("");
    } else {
      info = [
        ["模型标识", n.code],
        [
          "关联类型",
          n.candidate ? "候选表，待核实数据读取与加工逻辑。" : "逻辑字段映射，需独立核验实现依据。",
        ],
        ["关联业务单元", graph.left.total],
      ];
    }
    if (page !== "graph") actions = btn("locate:" + id, "在图谱中定位", "graph") + actions;
    $("#inspect").innerHTML =
      `<section class="panel"><div class="panel-title"><h2>${icon(columns[n.kind][0])}${html(n.label)}${n.kind === "unit" ? " · Logic IR" : ""}</h2><div class="actions">${actions}</div></div>
    ${page === "graph" ? "" : mappingFilter(n)}
    <div class="inspector"><div>${fields(info)}${extra}</div><div class="peers"><h3>本页直接关系 · ${links.length}</h3>${page !== "graph" ? pager("left", graph.left) + pager("right", graph.right) : ""}${peers || "<p>尚未关联工具或模型</p>"}</div></div></section>`;
  }
  function jump(param, number) {
    const part = param === "results" ? graph.matches : graph[param];
    state[param] = Math.max(0, Math.min(part.pages - 1, number));
    if (param === "results") {
      state = { ...state, ...blankFilters(), focus: "" };
      history = [];
      if (page !== "graph") $("#topology").scrollTop = 0;
    }
    loadView();
  }
  document.addEventListener("change", (e) => {
    const key = e.target.dataset.jump;
    if (key && e.target.value && e.target.validity.valid) jump(key, Number(e.target.value) - 1);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.dataset.jump) e.target.blur();
    if (e.key === "Enter" && e.target.id === "column-filter") $('[data-graph="filter"]').click();
  });
  document.addEventListener("click", async (event) => {
    const vertex = event.target.closest("[data-vertex]");
    if (vertex) {
      visit(vertex.dataset.vertex);
      return;
    }
    const key = event.target.closest("[data-graph]")?.dataset.graph;
    if (!key) return;
    const [op, param] = key.split(":");
    if (op === "scope") {
      state = { ...initial(), scope: param, mode: state.mode };
      $("#find-node").value = "";
      history = [];
      return loadView();
    }
    if (op === "prev" || op === "next") {
      const part = param === "results" ? graph.matches : graph[param];
      return jump(param, part.page + (op === "next" ? 1 : -1));
    }
    if (key === "overview" || key === "focus" || key === "clear") {
      state = {
        ...state,
        ...blankFilters(),
        results: 0,
        query: "",
        mode: key === "clear" ? state.mode : key,
      };
      $("#find-node").value = "";
      return loadView();
    }
    if (op === "back" || key === "reset") {
      const index = key === "reset" ? 0 : Number(param);
      state = history[index].state;
      history = history.slice(0, index);
      $("#find-node").value = state.query;
      return loadView();
    }
    if (key === "filter" || key === "unfilter") {
      state = { ...state, ...blankFilters(), mode: "focus" };
      if (key === "filter") {
        state.role = $("#role-filter").value;
        state.column = $("#column-filter").value.trim();
      }
      return loadView();
    }
    if (op === "peer" || op === "locate") {
      const id = key.slice(key.indexOf(":") + 1);
      if (page === "graph") visit(id);
      else {
        fromCatalog = id;
        location.hash = "graph";
      }
      return;
    }
    if (key === "new") studio.create();
    if (key === "fork") studio.fork();
    if (key === "promote") studio.create(structuredClone(graph.center.tool));
    if (key === "open") {
      try {
        await studio.open(graph.center);
      } catch (e) {
        notify(e.message);
      }
    }
    if (key === "import") {
      modal(
        "导入 JAR 静态工具候选",
        `<p>在授权离线环境运行 <code>python -m analyzer.candidate</code>，仅选择获准在当前部署共享的候选 JSON。文件包含方法签名与摘要。原始 JAR 留在离线环境。</p>
        <div class="form"><label>akg.tool-candidate/1<input id="proposal" type="file" accept=".json"></label><p role="alert" id="import-error"></p>${btn("read", "校验并创建业务单元", "upload", "btn primary")}</div>`,
      );
    }
    if (key === "read") {
      const input = $("#proposal"),
        file = input.files[0],
        box = $("#import-error");
      try {
        if (!file || file.size > 131072) throw Error("请选择不超过 128 KiB 的工具候选 JSON。");
        const parsed = JSON.parse(await file.text());
        const res = await fetch("/api/tool-candidate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(parsed),
        });
        const value = await res.json();
        if (!res.ok) throw Error(value.message || "工具候选结构无效");
        if (input.isConnected && dialog.open && input.files[0] === file) studio.create(value);
      } catch (e) {
        box.textContent = e instanceof SyntaxError ? "无法解析候选 JSON" : e.message;
      }
    }
  });
  return { render, catalog, onNavigate, lineage, specs };
})();
