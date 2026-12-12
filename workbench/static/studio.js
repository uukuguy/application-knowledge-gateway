"use strict";

// One working copy survives navigation. Only explicit saves write to the deployment.
const studio = (() => {
  const tabs = ["Logic IR", "业务定义", "判定规则", "知识卡预览", "JSON 表示", "执行测试"];
  const decisions = { include: "纳入", exclude: "排除", unresolved: "待核" };
  const operators = {
    eq: "等于",
    ne: "不等于",
    gt: "大于",
    ge: "大于等于",
    lt: "小于",
    le: "小于等于",
    missing: "为空",
    present: "有值",
  };
  const rows = {
    candidates: ["候选数据源", "db", { object: "业务对象", table: "候选表名", caution: "核查要点" }],
    evidence: [
      "证据引用",
      "link",
      { project: "来源项目", ref: "引用路径", item: "条目", scope: "适用范围" },
    ],
  };
  let doc,
    id,
    revision,
    cases,
    result,
    raw,
    dirty,
    dirtyBeforeJson,
    current,
    pending = false,
    busy = false;
  const condition = (field = "", value = "") => ({ field, op: "eq", value });
  const example = () => [
    {
      name: "停用对象",
      conditions: [condition("status", "off")],
      decision: "exclude",
      source: "合成示例 · 状态",
    },
    {
      name: "正向通道",
      conditions: [condition("status", "on"), condition("sender", "A"), condition("receiver", "B")],
      decision: "include",
      source: "合成示例 · 方向",
    },
    {
      name: "反向通道",
      conditions: [condition("status", "on"), condition("sender", "B"), condition("receiver", "A")],
      decision: "exclude",
      source: "合成示例 · 方向",
    },
  ];
  const fixtureCases = () => [
    { input: '{"status":"on","sender":"A","receiver":"B"}', expected: "include" },
    { input: '{"status":"on","sender":"B","receiver":"A"}', expected: "exclude" },
    { input: '{"status":"off"}', expected: "exclude" },
    { input: '{"status":"on","sender":"A"}', expected: "unresolved" },
  ];
  function emptyCase() {
    const fields = doc.logic_ir.rules
      .flatMap((rule) => rule.conditions.map((c) => c.field))
      .filter(Boolean);
    return {
      input: JSON.stringify(Object.fromEntries(fields.map((name) => [name, null]))),
      expected: "unresolved",
    };
  }
  function normalize(value) {
    if (value.logic_ir) return value;
    return {
      knowledge: value.knowledge,
      logic_ir: {
        schema: "akg.logic-ir/1",
        tools: [],
        access: "",
        repair: "",
        assembly: "",
        mappings: [],
        rules: value.rules,
      },
    };
  }
  function reset(kind, saved, binding) {
    const k = JSON.parse(JSON.stringify(unit));
    if (kind === "blank")
      Object.assign(k, {
        unit: "",
        title: "",
        version: "0.1.0",
        terms: [],
        inputs: [],
        question: "",
        guidance: "",
        unknowns: [],
        evidence: [],
        candidates: [],
      });
    if (kind === "demo")
      Object.assign(k, {
        unit: "DEMO-01",
        title: "通道方向判定 · 合成示例",
        question: "在合成样本中，哪些启用的通道从 A 送往 B？",
        inputs: ["status", "sender", "receiver"],
        terms: ["送端", "受端", "启用状态"],
        candidates: [],
        evidence: [
          { project: "AKG", ref: "verification/input.json", item: "X1、X2", scope: "仅借用合成输入字段" },
        ],
        unknowns: ["有效期及访问范围未参与演示"],
        guidance: "仅演示状态与方向判断。规则为人工构造，不代表 S07 应用口径。",
      });
    doc = normalize(saved?.document ?? { knowledge: k, rules: kind === "demo" ? example() : [] });
    if (binding) {
      k.title = binding.name;
      k.unit = binding.name.slice(0, 64);
      doc.logic_ir.tools.push(binding);
      k.unknowns = ["核实工具输入输出与业务口径", "核实权限范围与数据模型"];
    }
    if (kind === "demo")
      Object.assign(doc.logic_ir, {
        access: "仅接收合成测试行。",
        repair: "关键字段缺失时保留待核。",
        assembly: "按判定规则顺序输出方向分类。",
        mappings: k.inputs.map((field) => ({
          model: "fixture.Channel",
          column: field,
          field,
          role: "input",
        })),
      });
    id = saved?.id ?? null;
    revision = saved?.revision ?? null;
    cases = kind === "demo" ? fixtureCases() : [];
    result = raw = null;
    dirty = false;
    current = kind === "blank" && !binding ? 1 : 0;
  }
  const tool = (key, label, symbol, style = "btn") =>
    `<button type="button" class="${style}" data-studio="${key}" aria-label="${label}" title="${label}">${symbol ? icon(symbol) : ""}${style === "plain" ? "" : label}</button>`;
  const section = (name, symbol, body, actions = "") =>
    `<section class="panel"><div class="panel-title"><h2>${icon(symbol)}${name}</h2>${actions}</div>${body}</section>`;
  const control = (label, key, value, kind = "", hint = "") => {
    const attr = `data-bind="${key}" placeholder="${html(hint)}" autocomplete="off"`;
    const input =
      typeof kind === "object"
        ? `<select ${attr}>${Object.entries(kind)
            .map(([v, name]) => `<option value="${v}" ${v === value ? "selected" : ""}>${name}</option>`)
            .join("")}</select>`
        : kind
          ? `<textarea ${attr} rows="${kind}" spellcheck="false">\n${html(value)}</textarea>`
          : `<input ${attr} value="${html(value)}">`;
    return `<label>${label}${input}</label>`;
  };
  function repeat(key) {
    const [name, symbol, labels] = rows[key];
    const values = doc.knowledge[key];
    const body = values
      .map(
        (r, i) =>
          `<div class="studio-row ${key}">${Object.entries(labels)
            .map(([prop, label]) => control(label, `knowledge.${key}.${i}.${prop}`, r[prop]))
            .join("")}${tool(`remove:${key}:${i}`, "删除" + name, "close", "plain")}</div>`,
      )
      .join("");
    return section(
      name,
      symbol,
      `<div class="form">${body || "<p>暂无记录</p>"}</div>`,
      tool("add:" + key, "添加" + name, "plus", "text"),
    );
  }
  function edit() {
    const k = doc.knowledge;
    const field = (key, label, kind, hint) =>
      control(label, "knowledge." + key, Array.isArray(k[key]) ? k[key].join("\n") : k[key], kind, hint);
    return `<div class="studio-grid">${section(
      "基本信息",
      "layers",
      `<div class="form">
      <div class="studio-pair">${field("unit", "业务编号 *", "", "例如 S08")}${field("version", "定义版本 *")}</div>
      ${field("title", "业务单元名称 *", "", "为业务定义命名")}${field("question", "业务问题", 2, "需要回答什么问题？")}${field("guidance", "使用边界", 3, "适用范围、限制与例外")}</div>`,
    )}
      ${section("业务定义", "book", `<div class="form">${field("inputs", "输入条件", 3, "参数或字段名")}${field("terms", "相关术语", 3)}${field("unknowns", "待核问题", 3)}</div>`, "<span>每行一项</span>")}</div>
      ${repeat("candidates")}${repeat("evidence")}`;
  }
  function irEditor() {
    const ir = doc.logic_ir;
    const tools = ir.tools
      .map((t, i) => {
        const key = "logic_ir.tools." + i + ".";
        return `<div class="binding">${
          t.lineage
            ? fields([
                ["候选工具", t.provider + " / " + t.name],
                ["路径摘要", t.revision],
              ]) + knowledgeGraph.lineage(t.lineage)
            : `<div class="studio-row rule-meta">${control("提供方 ID", key + "provider", t.provider)}${control("工具名", key + "name", t.name)}${control("契约修订", key + "revision", t.revision)}</div>`
        }
        ${tool("remove:tools:" + i, "移除工具", "close", "text")}</div>`;
      })
      .join("");
    const map = ir.mappings
      .map((m, i) => {
        const key = "logic_ir.mappings." + i + ".";
        return `<div class="studio-row model-map">${control("数据模型", key + "model", m.model, "", "来源.实体")}${control("模型字段", key + "column", m.column)}${control("业务字段", key + "field", m.field)}${control("方向", key + "role", m.role, { input: "输入", output: "输出" })}${tool("remove:mappings:" + i, "移除映射", "close", "plain")}</div>`;
      })
      .join("");
    return (
      section(
        "MCP 工具与源码血缘",
        "box",
        `<div class="form">${tools || "<p>尚未关联工具。可从业务知识图谱导入静态候选，或在这里引用已有契约。</p>"}</div>`,
        tool("add:tools", "关联工具", "plus", "text"),
      ) +
      section(
        "逻辑规约",
        "branch",
        `<div class="form">${control("取数规约", "logic_ir.access", ir.access, 2, "读取契约、模板引用、参数和行级可见范围")}${control("修补规约", "logic_ir.repair", ir.repair, 2, "空值处理、回退顺序、未决条件")}${control("计算与组装", "logic_ir.assembly", ir.assembly, 2, "过滤、去重、单位、业务键与输出结构")}<p>以上规约用于审查。执行测试只解释判定规则。</p></div>`,
        tool("tab:2", "判定规则 · " + ir.rules.length, "arrow", "text"),
      ) +
      section(
        "数据模型映射",
        "db",
        `<div class="form">${map || "<p>尚未映射。引用带来源限定的模型名，避免同名实体被错误合并。</p>"}</div>`,
        tool("add:mappings", "添加映射", "plus", "text"),
      )
    );
  }
  function rules() {
    return (
      section(
        "判定顺序",
        "branch",
        '<p class="studio-note">从上到下取首个命中。规则内所有条件均需满足。缺值导致无法判定或没有命中时返回待核。等于和不等于按文本比较，大小关系按数值比较。</p>',
        tool("add:rules", "添加规则", "plus", "text"),
      ) +
      doc.logic_ir.rules
        .map((r, i) => {
          const path = "logic_ir.rules." + i;
          const moves =
            (i ? tool("up:" + i, "上移", "up", "plain") : "") +
            (i + 1 < doc.logic_ir.rules.length ? tool("down:" + i, "下移", "down", "plain") : "") +
            tool("remove:rules:" + i, "删除规则", "close", "plain");
          return section(
            "规则 " + (i + 1),
            "line",
            `<div class="form"><div class="studio-row rule-meta">${control("规则名称", path + ".name", r.name)}${control("判定结果", path + ".decision", r.decision, decisions)}${control("依据或假设", path + ".source", r.source)}</div>
          ${r.conditions
            .map((c, j) => {
              const p = path + ".conditions." + j;
              return `<div class="studio-row condition">${control("字段名", p + ".field", c.field, "", "例如 status")}${control("运算符", p + ".op", c.op, operators)}${["missing", "present"].includes(c.op) ? "<span></span>" : control("比较值", p + ".value", c.value)}${r.conditions.length > 1 ? tool(`remove:condition:${i}:${j}`, "删除条件", "close", "plain") : ""}</div>`;
            })
            .join("")}
          ${tool("add:condition:" + i, "并且", "plus", "text")}</div>`,
            `<div class="actions">${moves}</div>`,
          );
        })
        .join("")
    );
  }
  const expression = (c) =>
    [c.field, operators[c.op], ["missing", "present"].includes(c.op) ? "" : c.value].join(" ").trim();
  function preview() {
    const k = doc.knowledge;
    const info = [
      ["业务编号", k.unit],
      ["定义版本", k.version],
      ["业务问题", k.question],
      ...knowledgeGraph.specs(doc.logic_ir),
      ["输入条件", k.inputs.join("、")],
      ["相关术语", k.terms.join("、")],
      ["使用边界", k.guidance],
      ["待核问题", k.unknowns.join("\n")],
    ];
    return (
      section(
        html(k.title || "未命名业务单元"),
        "layers",
        fields(info.map(([name, v]) => [name, v || "—"])),
        '<span class="tag">草稿 · 不可直调</span>',
      ) +
      section(
        "规则说明",
        "branch",
        doc.logic_ir.rules.length
          ? fields(
              doc.logic_ir.rules.map((r, i) => [
                i + 1 + ". " + r.name,
                r.conditions.map(expression).join(" 且 ") +
                  " → " +
                  decisions[r.decision] +
                  "\n依据 · " +
                  (r.source || "待补"),
              ]),
            )
          : '<p class="studio-note">尚未编排规则</p>',
      ) +
      Object.entries(rows)
        .map(([key, [name, symbol, labels]]) =>
          section(
            name,
            symbol,
            k[key].length
              ? table(
                  Object.values(labels),
                  k[key].map((row) => Object.keys(labels).map((prop) => html(row[prop]))),
                )
              : '<p class="studio-note">暂无记录</p>',
          ),
        )
        .join("") +
      section("取证要求", "shield", fields(k.required_evidence.map((key) => requirements[key])))
    );
  }
  function source() {
    return section(
      "草稿 JSON",
      "file",
      `<div class="form"><p>可粘贴导出的草稿。离开本页、保存或测试时校验并应用更改。正式知识卡可从「业务知识卡」复制。</p>
      <textarea aria-label="草稿 JSON" spellcheck="false" data-bind="raw" rows="24">${html(raw ?? JSON.stringify(doc, null, 2))}</textarea></div>`,
      tool("undo", "撤销本页更改", "compare", "text"),
    );
  }
  function test() {
    return (
      section(
        "合成用例",
        "bolt",
        `<div class="form"><p>使用当前草稿的 ${doc.logic_ir.rules.length} 条规则。输入扁平 JSON 对象，新增用例自动列出规则字段。切换草稿或刷新后清除用例和结果。请勿提交现场数据。</p>
      ${cases.map((c, i) => `<div class="studio-row testcase">${control("用例 " + (i + 1) + " · 输入", "case." + i + ".input", c.input, 2)}${control("预期结果", "case." + i + ".expected", c.expected, decisions)}${cases.length > 1 ? tool("remove:case:" + i, "删除用例", "close", "plain") : ""}</div>`).join("")}
      <div class="actions">${tool("add:case", "添加用例", "plus", "text")}${tool("run", "运行测试", "play", "btn primary")}</div></div>`,
        tool("fixtures", "载入方向示例", "file", "text"),
      ) + `<div id="test-output" aria-live="polite">${reportView()}</div>`
    );
  }
  function reportView() {
    if (!result) return "";
    const count = result.results.filter((r) => r.passed).length;
    return section(
      `${count} / ${cases.length} 符合预期`,
      count === cases.length ? "check" : "compare",
      table(
        ["用例", "预期", "实际", "判定依据", "结果"],
        result.results.map((r, i) => [
          String(i + 1),
          decisions[cases[i].expected],
          decisions[r.decision],
          `<details><summary>${html(r.reason)}</summary>${r.trace
            .map((t) => {
              const rule = doc.logic_ir.rules[t.rule - 1];
              return `<p>${t.rule}. ${html(rule.name)} · ${t.checks.map((v, j) => html(expression(rule.conditions[j])) + " " + (v === null ? "未知" : v ? "✓" : "✗")).join("　")}</p>`;
            })
            .join("")}</details>`,
          r.passed ? '<b class="success">符合</b>' : '<b class="failure">差异</b>',
        ]),
      ) + `<p class="studio-note">草稿摘要 <code>${html(result.revision)}</code> · 测试不授予执行权</p>`,
      tool("report", "导出测试报告", "download", "text"),
    );
  }
  function status() {
    return dirty ? "未保存更改" : revision ? "已保存 · " + revision.slice(0, 8) : "未保存草稿";
  }
  function render() {
    if (!doc) reset("demo");
    const k = doc.knowledge;
    return `<div id="studio" ${pending ? "inert" : ""}>
      ${title(
        "业务单元设计",
        "草稿在当前部署内共享。仅填写可共享的定义与引用，测试不访问外部服务。",
        tool("library", "草稿库", "layers") +
          tool("new", "新建业务单元", "plus") +
          tool("save", "保存草稿", "check", "btn primary"),
      )}
      <section class="panel studio-bar">
      <div class="panel-title"><div class="heading"><code id="doc-unit" class="unit">${html(k.unit || "草稿")}</code>
      <h2 id="doc-title">${html(k.title || "未命名业务单元")}</h2><span id="draft-status" role="status">${status()}</span></div>
      <div class="actions">${id ? tool("copy", "另存为", "copy", "text") : ""}${tool("export", "导出草稿", "download", "text")}</div></div>
      <div class="studio-tabs">${tabs.map((label, i) => `<button data-studio="tab:${i}" aria-pressed="${i === current}">${i === 5 ? icon("play") : ""}${label}</button>`).join("")}</div></section>
      <p id="studio-error" role="alert"></p>
      ${[irEditor, edit, rules, preview, source, test][current]()}</div>`;
  }
  function redraw() {
    if (page === "studio") $("#main").innerHTML = render();
  }
  function invalidate() {
    result = null;
    if ($("#test-output")) $("#test-output").replaceChildren();
    if ($("#studio-error")) $("#studio-error").textContent = "";
  }
  function mark() {
    dirty = true;
    invalidate();
    $("#draft-status").textContent = status();
    $("#doc-title").textContent = doc.knowledge.title || "未命名业务单元";
    $("#doc-unit").textContent = doc.knowledge.unit || "草稿";
  }
  document.addEventListener("input", (e) => {
    const path = e.target.dataset.bind;
    if (!path) return;
    const value = e.target.value;
    if (path === "raw") {
      if (raw === null) dirtyBeforeJson = dirty;
      raw = value;
    } else {
      const parts = path.split(".");
      const prop = parts.pop();
      const isCase = parts[0] === "case";
      const obj = parts.reduce((a, p) => a[p], isCase ? { case: cases } : doc);
      obj[prop] = Array.isArray(obj[prop])
        ? value
            .split("\n")
            .map((s) => s.trim())
            .filter(Boolean)
        : value;
      if (isCase) return invalidate();
      if (prop === "op") {
        if (["missing", "present"].includes(value)) obj.value = "";
        redraw();
        document.querySelector(`[data-bind="${path}"]`)?.focus();
      }
    }
    mark();
  });
  window.addEventListener("beforeunload", (e) => {
    if (dirty) {
      e.preventDefault();
      e.returnValue = true;
    }
  });
  async function request(route, body) {
    pending = true;
    try {
      return await fetchStudio(route, body);
    } finally {
      pending = false;
    }
  }
  async function fetchStudio(route, body) {
    const response = await fetch(
      "/api/" + route,
      body === undefined
        ? {}
        : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
    );
    const value = await response.json();
    if (response.status === 409) throw Error("草稿已有新修订。可另存为新草稿，或从草稿库重新打开。");
    if (!response.ok)
      throw Error(
        value.message ||
          (response.status === 413
            ? "内容过大，请缩小到 2 MiB 以内。"
            : "请求失败，请检查内容与部署存储。"),
      );
    return value;
  }
  function parse(value, label) {
    try {
      return JSON.parse(value);
    } catch {
      throw Error(label + " 的 JSON 格式有误，请检查引号与逗号。");
    }
  }
  function replace(kind, saved, binding) {
    if (dirty && !confirm("放弃当前未保存的更改并切换业务单元？")) return;
    reset(kind, saved, binding);
    if (dialog.open) dialog.close();
    if (page !== "studio") location.hash = "studio";
    else redraw();
    window.scrollTo(0, 0);
  }
  function collection(key, i) {
    if (key === "condition") return doc.logic_ir.rules[i].conditions;
    if (["rules", "tools", "mappings"].includes(key)) return doc.logic_ir[key];
    if (key === "case") return cases;
    return doc.knowledge[key];
  }
  async function act(action) {
    const [op, key, index, sub] = action.split(":");
    const i = Number(index);
    if (op === "new") {
      modal(
        "新建业务单元",
        `<div class="studio-choices">${[
          ["blank", "空白业务单元", "自定义业务问题、数据源与判定规则"],
          ["fork", "复制 S07", "保留候选数据源和未决项，不带执行规则"],
          ["demo", "通道方向示例", "用三条合成规则和四组用例体验执行测试"],
        ]
          .map(
            ([kind, name, hint]) =>
              `<button class="hit" data-studio="start:${kind}">${name}<small>${hint}</small></button>`,
          )
          .join("")}</div>`,
      );
      return;
    }
    if (op === "start") return replace(key);
    if (op === "library") {
      const entries = await request("drafts");
      if (page !== "studio") return;
      modal(
        "草稿库 · " + entries.length,
        entries
          .map(
            (d) =>
              `<button class="hit" data-studio="open:${html(d.id)}">${html(d.unit)} · ${html(d.title)}<small>${html(d.version)} · ${html(new Date(d.updated).toLocaleString())} · ${html(d.revision.slice(0, 8))}</small></button>`,
          )
          .join("") || '<p class="empty">尚无草稿。编辑后点击「保存草稿」。</p>',
      );
      return;
    }
    if (op === "open") return replace("saved", await request("drafts/" + key));
    if (op === "undo") {
      if (raw !== null) dirty = dirtyBeforeJson;
      raw = null;
      redraw();
      return;
    }
    if (raw !== null) {
      const parsed = parse(raw, "草稿");
      await request("validate", parsed);
      doc = normalize(parsed);
      raw = null;
      redraw();
      if ($("#studio")) $("#studio").inert = true;
    }
    if (op === "save" || op === "copy") {
      const saved = await request("drafts", {
        document: doc,
        id: op === "copy" ? null : id,
        revision: op === "copy" ? null : revision,
      });
      id = saved.id;
      revision = saved.revision;
      dirty = false;
      redraw();
      notify("草稿已保存到当前部署");
      return;
    }
    if (op === "export") {
      await request("validate", doc);
      return download("draft", doc, "AKG");
    }
    if (op === "report" && result)
      return download("test", { ...result, document: doc, cases: caseData() }, "AKG");
    if (op === "run") {
      invalidate();
      result = await request("simulate", { document: doc, cases: caseData() });
      if ($("#test-output")) {
        $("#test-output").innerHTML = reportView();
        $("#test-output").scrollIntoView({ block: "nearest" });
      }
      return;
    }
    if (op === "tab") {
      current = Number(key);
      if (current === 5 && !cases.length) cases = [emptyCase()];
      redraw();
      return;
    }
    if (op === "fixtures") {
      if (!confirm("使用四组合成方向用例替换当前测试输入？")) return;
      cases = fixtureCases();
      invalidate();
    }
    if (op === "add" || op === "remove") {
      const list = collection(key, i);
      if (op === "remove") list.splice(key === "condition" ? Number(sub) : i, 1);
      else if (key === "case") list.push(emptyCase());
      else if (key === "tools") list.push({ provider: "", name: "", revision: "", lineage: null });
      else if (key === "mappings") list.push({ model: "", column: "", field: "", role: "input" });
      else if (key === "rules")
        list.push({ name: "", source: "", conditions: [condition()], decision: "include" });
      else if (key === "condition") list.push(condition());
      else list.push(Object.fromEntries(Object.keys(rows[key][2]).map((k) => [k, ""])));
      if (key === "case") invalidate();
      else mark();
    }
    if (op === "up" || op === "down") {
      const src = Number(key),
        dest = src + (op === "up" ? -1 : 1);
      doc.logic_ir.rules.splice(dest, 0, ...doc.logic_ir.rules.splice(src, 1));
      mark();
    }
    redraw();
    if (op === "add") {
      const target =
        key === "condition"
          ? `logic_ir.rules.${i}.conditions`
          : ["rules", "tools", "mappings"].includes(key)
            ? "logic_ir." + key
            : key === "case"
              ? key
              : "knowledge." + key;
      const n = collection(key, i).length - 1;
      document.querySelector(`[data-bind^="${target}.${n}."]`)?.focus();
    }
  }
  const caseData = () =>
    cases.map((c, i) => ({ input: parse(c.input, "用例 " + (i + 1)), expected: c.expected }));
  document.addEventListener("click", async (event) => {
    const action = event.target.closest("[data-studio]")?.dataset.studio;
    if (!action || busy) return;
    busy = true;
    const panel = $("#studio");
    panel.inert = true;
    try {
      await act(action);
    } catch (e) {
      if (dialog.open) dialog.close();
      const box = $("#studio-error");
      if (box) {
        box.textContent = e.message;
        box.scrollIntoView({ block: "nearest" });
      } else notify(e.message);
    } finally {
      if ($("#studio")) $("#studio").inert = false;
      busy = false;
    }
  });
  return {
    render,
    create: (binding) => {
      if (!busy) replace("blank", null, binding);
    },
    open: async (node) => {
      if (busy) return;
      const saved = node.draft
        ? await request("drafts/" + node.draft)
        : { document: await request("tool-example") };
      if (page === "graph" || page === "unit") replace("saved", saved);
    },
    fork: () => {
      if (!busy) replace("fork");
    },
  };
})();
