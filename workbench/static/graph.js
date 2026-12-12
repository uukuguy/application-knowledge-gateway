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
        <label class="field">${icon("search")}<input type="search" id="find-node" aria-label="筛选图谱" placeholder="搜索单元、工具、表或字段"></label>
        </div>
        <div id="topology" role="region" aria-label="业务知识图谱节点"><p class="empty">读取关系中…</p></div>
        <div class="graph-key"><span>静态路径与显式关联</span><span>待核候选</span><span id="graph-count"></span></div>
      </section><div id="inspect" aria-live="polite"></div>`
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
      `<section id="catalog" class="panel"><div class="tools"><h2 id="found">正在读取…</h2><label class="field">${icon("search")}<input type="search" id="find-node" aria-label="筛选目录" placeholder="按名称、标识或字段筛选"></label></div><div id="topology"></div></section><div id="inspect" aria-live="polite"></div>`
    );
  }
  function list() {
    visible = graph.nodes;
    edges = graph.edges;
    const q = $("#find-node").value.toLowerCase().trim();
    const entries = visible
      .filter((n) => n.kind === page)
      .map((n) => {
        const related = edges.filter((e) => e.source === n.id || e.target === n.id);
        const label =
          n.kind === "unit"
            ? scopes[n.scope]
            : n.kind === "jar"
              ? "静态引用"
              : n.kind === "tool"
                ? n.contract
                  ? "本地契约"
                  : n.tool.lineage
                    ? "静态候选"
                    : "草稿引用"
                : n.candidate
                  ? "候选表"
                  : "逻辑模型";
        const info =
          n.kind === "unit"
            ? n.code + " · " + n.version + " · " + n.revision.slice(0, 10)
            : n.kind === "tool"
              ? n.code + " · " + n.tool.revision
              : n.code;
        const mapped = related
          .filter((e) => e.mapping)
          .map((e) => mapping(e.mapping))
          .join("、");
        if (![n.label, info, mapped, label].join(" ").toLowerCase().includes(q)) return "";
        return `<button data-vertex="${n.id}" class="directory-item">${icon(columns[page][0])}<span><strong>${html(n.label)}</strong><code>${html(info)}</code>${mapped ? `<small>${html(mapped)}</small>` : ""}</span><span>${label}</span>${icon("arrow")}</button>`;
      })
      .filter(Boolean);
    $("#found").textContent = entries.length + " 项";
    $("#topology").innerHTML = entries.join("") || '<p class="empty">没有匹配项</p>';
    select($("#topology [data-vertex]")?.dataset.vertex);
  }
  async function onNavigate(pageName) {
    resize?.disconnect();
    if (pageName !== "graph" && !Object.hasOwn(columns, pageName)) return;
    const el = $("#topology");
    graph = null;
    try {
      const res = await fetch("/api/graph");
      if (!res.ok) throw Error();
      const payload = await res.json();
      if (!el.isConnected) return;
      graph = payload;
      if (pageName !== "graph") {
        $("#find-node").oninput = list;
        list();
        return;
      }
      $("#find-node").oninput = draw;
      draw();
      $('[data-vertex][aria-pressed="true"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
      resize = new ResizeObserver(connect);
      resize.observe(el);
    } catch {
      el.innerHTML = '<p class="empty">图谱加载失败，请检查草稿目录权限后刷新。</p>';
    }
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
            ? n.code + " · " + (n.contract ? "本地契约" : n.tool.lineage ? "静态候选" : "草稿引用")
            : n.candidate
              ? n.code
              : "逻辑模型";
    const detail =
      n.kind === "unit"
        ? `<small>${n.logic_ir ? "Logic IR · " + n.logic_ir.mappings.length + " 个字段映射" : "Logic IR 待提取"}</small>`
        : "";
    return `<button class="vertex v-${n.kind}" data-vertex="${n.id}" aria-label="${html(n.label + " · " + subtitle)}" aria-pressed="false">
       ${icon(symbol)}<span><strong>${html(n.label)}</strong><em>${html(subtitle)}</em>${detail}</span></button>`;
  }
  function draw() {
    const query = $("#find-node").value.trim().toLowerCase();
    const scope = $(".graph-scope [aria-pressed=true]").dataset.graph.split(":")[1];
    const units = graph.nodes.filter((n) => n.kind === "unit" && (scope === "all" || n.scope === scope));
    let allowed = paths(
      units.map((n) => n.id),
      graph.edges,
    );
    const subset = graph.edges.filter((e) => allowed.has(e.source) && allowed.has(e.target));
    if (query) {
      const hits = graph.nodes
        .filter(
          (n) =>
            allowed.has(n.id) &&
            [
              n.label,
              n.code,
              n.question,
              n.tool?.revision,
              n.tool?.lineage?.anchor,
              ...(n.logic_ir?.rules || []).map((r) => r.name),
            ].some((s) => s?.toLowerCase().includes(query)),
        )
        .map((n) => n.id);
      for (const e of subset)
        if (e.mapping && Object.values(e.mapping).some((v) => v.toLowerCase().includes(query)))
          hits.push(e.target);
      allowed = paths(hits, subset);
    }
    visible = graph.nodes.filter((n) => allowed.has(n.id));
    edges = subset.filter((e) => allowed.has(e.source) && allowed.has(e.target));
    const cols = Object.entries(columns).map(([kind, [sym, label]]) => {
      const list = visible.filter((n) => n.kind === kind);
      return `<div class="v-column"><h3>${icon(sym)}${label}<b>${list.length}</b></h3><div class="vertices">${list.map(nodeView).join("") || '<span class="graph-gap">暂无关联</span>'}</div></div>`;
    });
    $("#topology").innerHTML = visible.length
      ? `<div id="v-board"><svg aria-hidden="true"></svg>${cols.join("")}</div>`
      : '<p class="empty">未找到匹配的业务单元或关系</p>';
    $("#graph-count").textContent = visible.length + " 个节点 · " + edges.length + " 条关系";
    const active = visible.find((n) => n.id === selected) || visible.find((n) => n.kind === "unit");
    select(active?.id);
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
        return `<g class="${active ? "is-path" : ""}"><path d="M${x} ${y} C${m} ${y} ${m} ${v} ${u} ${v}" ${e.relation === "candidate" ? 'stroke-dasharray="5 4"' : ""}/><circle cx="${x}" cy="${y}" r="3"/><path d="M${u - 6} ${v - 4} l5 4 -5 4"/></g>`;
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
    const n = visible.find((n) => n.id === id);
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
      extra = links.map((e) => lineage(visible.find((p) => p.id === e.target).tool.lineage)).join("");
    } else {
      info = [
        ["模型标识", n.code],
        [
          "关联类型",
          n.candidate ? "候选表，待核实数据读取与加工逻辑。" : "逻辑字段映射，需独立核验实现依据。",
        ],
        ["关联业务单元", new Set(links.map((e) => e.source)).size],
      ];
    }
    $("#inspect").innerHTML =
      `<section class="panel"><div class="panel-title"><h2>${icon(columns[n.kind][0])}${html(n.label)}${n.kind === "unit" ? " · Logic IR" : ""}</h2><div class="actions">${actions}</div></div>
    <div class="inspector"><div>${fields(info)}${extra}</div><div class="peers"><h3>直接关联 · ${links.length}</h3>${peers || "<p>尚未关联工具或模型</p>"}</div></div></section>`;
  }
  document.addEventListener("click", async (event) => {
    const vertex = event.target.closest("[data-vertex]");
    if (vertex) {
      select(vertex.dataset.vertex);
      $("#inspect .panel-title").scrollIntoView({ block: "nearest" });
      return;
    }
    const key = event.target.closest("[data-graph]")?.dataset.graph;
    if (!key) return;
    if (key.startsWith("scope:")) {
      $(".graph-scope [aria-pressed=true]").setAttribute("aria-pressed", "false");
      event.target.closest("[data-graph]").setAttribute("aria-pressed", "true");
      if (graph) draw();
    }
    if (key.startsWith("peer:")) {
      selected = key.slice(5);
      if (page === "graph") select(selected);
      else location.hash = "graph";
    }
    if (key === "new") studio.create();
    if (key === "fork") studio.fork();
    if (key === "promote") studio.create(structuredClone(visible.find((n) => n.id === selected).tool));
    if (key === "open") {
      try {
        await studio.open(visible.find((n) => n.id === selected));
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
