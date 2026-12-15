"use strict";

// One working copy survives navigation. Only explicit saves write to the deployment.
const studio = (() => {
  const tabs = [
    ["ir", "Logic IR", "branch", false],
    ["meta", "业务定义", "book", false],
    ["rules", "判定规则", "list", false],
    ["json", "JSON 源码", "file", false],
    ["preview", "知识卡预览", "layers", true],
    ["test", "执行测试", "play", true],
    ["ast", "表达式 AST", "branch", false],
    ["checks", "证据核验", "check", false],
  ];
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
    expressions,
    id,
    revision,
    cases,
    result,
    raw,
    dirty,
    dirtyBeforeJson,
    current = 0,
    companionMode = "preview",
    companionOpen = true,
    staleResultNotice = false,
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
    const fieldsList = doc.logic_ir.rules
      .flatMap((rule) => rule.conditions.map((c) => c.field))
      .filter(Boolean);
    return {
      input: JSON.stringify(Object.fromEntries(fieldsList.map((name) => [name, null]))),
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
      k.unknowns = ["核实算子输入输出与业务口径", "核实权限范围与数据模型"];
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
    expressions = saved?.expressions ?? null;
    if (expressions?.derived) expressions = { ...expressions, binding: scanBinding() };
    id = saved?.id ?? null;
    revision = saved?.revision ?? null;
    cases = kind === "demo" ? fixtureCases() : [];
    result = raw = null;
    dirty = false;
    staleResultNotice = false;
    current = kind === "blank" && !binding ? 1 : 0;
  }

  const tool = (key, label, symbol, style = "btn") =>
    `<button type="button" class="${style}" data-studio="${key}" aria-label="${label}" title="${label}">${
      symbol ? icon(symbol) : ""
    }${style === "plain" ? "" : label}</button>`;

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

  function recoveredPanel() {
    const proof = boundExpressions()?.derived;
    if (!proof) return "";
    const formulas = proof.formulas.map(f =>
      `<div class="ast-formula"><b>@${f.offset}</b> ${html(f.formula)}</div>`).join("");
    return section("扫描恢复的逻辑", "branch",
      `<div class="form">${knowledgeGraph.setPanel(proof)}${knowledgeGraph.functionPanel(proof)}${knowledgeGraph.statePanel(proof)}${knowledgeGraph.observationPanel(proof)}${knowledgeGraph.catalogPanel(proof)}${knowledgeGraph.queryPanel(proof.query)}${formulas || "该入口的返回值尚未恢复。"}
        <p>报告 ${html(proof.report.slice(0,12))} · 只读静态证据。需核对分支、输入契约和业务口径。</p></div>`,
      tool("tab:7", "证据核验", "check", "text") + tool("tab:6", "查看表达式 AST", "arrow", "text"));
  }

  function irEditor() {
    const ir = doc.logic_ir;
    const tools = ir.tools
      .map((t, i) => {
        const key = "logic_ir.tools." + i + ".";
        return `<div class="binding">${
          t.lineage
            ? fields([
                ["静态调用候选", t.provider + " / " + t.name],
                ["路径摘要", t.revision],
              ]) + knowledgeGraph.lineage(t.lineage)
            : `<div class="studio-row rule-meta">${control("提供方 ID", key + "provider", t.provider)}${control("工具名", key + "name", t.name)}${control("契约修订", key + "revision", t.revision)}</div>`
        }
        ${tool("remove:tools:" + i, "移除关联", "close", "text")}</div>`;
      })
      .join("");
    const map = ir.mappings
      .map((m, i) => {
        const key = "logic_ir.mappings." + i + ".";
        return `<div class="studio-row model-map">${control("数据模型", key + "model", m.model, "", "来源.实体")}${control("模型字段", key + "column", m.column)}${control("业务字段", key + "field", m.field)}${control("方向", key + "role", m.role, { input: "输入", output: "输出" })}${tool("remove:mappings:" + i, "移除映射", "close", "plain")}</div>`;
      })
      .join("");
    return (
      recoveredPanel() +
      section(
        "静态调用与契约引用",
        "box",
        `<div class="form">${tools || "<p>尚未关联调用或契约。可从业务知识图谱导入静态候选，或在这里引用已有契约。</p>"}</div>`,
        tool("add:tools", "引用契约", "plus", "text"),
      ) +
      section(
        "逻辑规约",
        "branch",
        `<div class="form">${control("业务分组", "logic_ir.group", ir.group || "", "", "选填，留空则归入默认平铺列表（如 现货交易域 / 清分结算域）")}${control("取数规约", "logic_ir.access", ir.access, 2, "读取契约、模板引用、参数和行级可见范围")}${control("修补规约", "logic_ir.repair", ir.repair, 2, "空值处理、回退顺序、未决条件")}${control("计算与组装", "logic_ir.assembly", ir.assembly, 2, "过滤、去重、单位、业务键与输出结构")}<p>以上规约用于审查。执行测试只解释判定规则。</p></div>`,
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
              return `<div class="studio-row condition">${control("字段名", p + ".field", c.field, "", "例如 status")}${control("运算符", p + ".op", c.op, operators)}${
                ["missing", "present"].includes(c.op)
                  ? "<span></span>"
                  : control("比较值", p + ".value", c.value)
              }${r.conditions.length > 1 ? tool(`remove:condition:${i}:${j}`, "删除条件", "close", "plain") : ""}</div>`;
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

  const checkStates = { pass: "本项已核", fail: "不匹配", unknown: "待核", unsupported: "暂不支持", truncated: "已截断" };
  const checkLayers = { static: "代码证据", model: "数据目录", synthetic: "合成验证", experiment: "运行时对照", production: "现场验收" };
  const checkOrder = [
    "replay", "access", "dependency", "repair", "return", "coverage", "catalog", "catalog_review", "query_labels",
    "synthetic_metrics", "synthetic_fields", "synthetic_trial", "runtime_synthetic", "runtime_sqlite", "business_definition", "effective_window", "return_contract",
    "independent_verification", "permission_equivalence", "business_approval",
  ];

  function ruleLine(rule, origins) {
    const origin = origins[rule.source.method];
    const route = rule.source.path?.length ? " · 调用点 " + rule.source.path.map(i => "#" + i).join(" → ") : "";
    return `<details class="review-rule"><summary><b>${html(rule.section)} · @${rule.source.offset}</b>
      ${html(rule.text)}</summary>
      <code>${html(rule.source.method)}</code>
      <p>${html(origin.jar)} · 制品 ${html(origin.jar_sha256.slice(0,12))} · 类 ${html(origin.class_sha256.slice(0,12))}</p>
      <p>规则 ${html(rule.id)}${html(route)}</p></details>`;
  }

  function reviewPreview() {
    const review = boundExpressions()?.review;
    if (!review) return "";
    const { card, checks, origins } = review;
    const main = card.rules.filter(rule => ["access","return","dependency"].includes(rule.kind));
    const trial = checks.records.find(r => r.key === "synthetic_trial")?.counts;
    const result = trial ? `合成对拍 ${trial.matched}/${trial.total} · ` : "";
    return section("扫描恢复的规则", "branch",
      `<div class="recovered-rules"><p>${result}报告 ${html(card.report.slice(0,12))} · 只读，未获执行权</p>
        ${main.map(r => ruleLine(r, origins)).join("") || "<p>本层没有可定位的入口规则。</p>"}
        ${card.gaps.length ? `<p>本层有 ${card.gaps.length} 处证据缺口。</p>` : ""}</div>`,
      tool("tab:7","核对全部依据","arrow","text"));
  }

  function checkView() {
    const review = boundExpressions()?.review;
    if (!review) return section("证据核验", "check",
      "<p>当前草稿没有匹配的逻辑扫描证据。请核对报告、工具修订和原始草稿引用。</p>");
    const { card, checks, origins } = review;
    const groups = Object.entries(checkLayers).map(([layer,title]) => {
      const rows = checks.records.filter(r => r.layer === layer)
        .sort((a, b) => checkOrder.indexOf(a.key) - checkOrder.indexOf(b.key));
      return `<section class="check-layer" data-layer="${layer}"><h3>${title}</h3>
        ${rows.map(row => {
          const stats = row.counts ? ` · ${row.counts.matched}/${row.counts.total} 匹配` : "";
          const matched = card.rules.filter(r => row.rule_ids.includes(r.id));
          const note = row.counts ? `<p>样例 ${html(row.counts.fixture)} · 输入集 ${html(row.counts.suite.slice(0,12))} · ${row.counts.different} 项差异</p>` : "";
          return `<details class="check-item" data-check="${html(row.key)}" data-state="${html(row.status)}">
            <summary><span class="check-state">${html(checkStates[row.status])}</span> ${html(row.label)}${stats}</summary>
            ${note}<p>${html(row.next_check)}</p>
            ${row.codes?.length ? `<p>${html(row.codes.join("、"))}</p>` : ""}
            ${matched.map(rule => ruleLine(rule, origins)).join("")}
            <small>核验项 ${html(row.id.slice(0,12))} · 依据 ${html(row.evidence.map(v => v.slice(0,12)).join("、"))}</small>
          </details>`;
        }).join("")}</section>`;
    }).join("");
    const gaps = card.gaps.map(g => `<li>${html(g.kind)} · <code>${html(g.method)}</code>${g.offset != null ? " @" + g.offset : ""}</li>`).join("");
    const summary = `<div class="check-summary">
      <p>核对范围为当前草稿所引用的扫描版本。合成样例只覆盖列出的输入，不能确认现场业务口径或授予执行权。</p>
      <small>报告 ${html(card.report.slice(0,12))} · 本层规则 ${html(card.observed.slice(0,12))} · 核验记录 ${html(checks.revision.slice(0,12))}</small>
      ${gaps ? `<details class="review-gaps"><summary>本层证据缺口 · ${card.gaps.length}</summary><ul>${gaps}</ul></details>` : ""}
      ${boundExpressions()?.derived?.ordered_candidate ? knowledgeGraph.functionPanel(boundExpressions().derived) : ""}
      ${knowledgeGraph.discoveryPanel(boundExpressions()?.derived)}${knowledgeGraph.readerPanel(boundExpressions()?.derived)}${knowledgeGraph.statePanel(boundExpressions()?.derived)}${knowledgeGraph.observationPanel(boundExpressions()?.derived)}${knowledgeGraph.catalogPanel(boundExpressions()?.derived)}
      ${groups}</div>`;
    return section("证据核验","check",summary,tool("tab:6","查看表达式 AST","arrow","text")) +
      section("本层规则与实现位置","branch",
        `<div class="recovered-rules">${card.rules.map(r => ruleLine(r, origins)).join("") || "<p>未恢复本层规则。</p>"}</div>`);
  }

  function preview() {
    const k = doc.knowledge;
    const info = [
      ["业务编号", k.unit],
      ["业务分组", doc.logic_ir.group || "未划分分组（平铺展示）"],
      ["定义版本", k.version],
      ["业务问题", k.question],
      ...knowledgeGraph.specs(doc.logic_ir, Boolean(boundExpressions()?.review)),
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
        epistemicBadge("synthetic", "草稿 · 不可直调"),
      ) +
      reviewPreview() +
      section(
        "规则说明",
        "branch",
        doc.logic_ir.rules.length
          ? fields(
              doc.logic_ir.rules.map((r, i) => [
                i + 1 + ". " + (r.name || "未命名规则"),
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

  const astLabels = {
    set_sorted: "同键覆盖后按键排序", text_equals: "文本相同", text_differs: "文本不同", state_code: "码表序号",
    jump_if: "条件成立时跳转至", return_bool: "返回布尔值", on_number_format: "数字解析异常时回退",
    mul: "乘法", abs: "取绝对值", literal: "常量", unknown: "来源待核",
    parse_int: "解析整数", array_index: "数组索引", return_value: "返回值", choose: "条件选择",
    subtract: "减法", add: "加法", multiply: "乘法", negate: "取相反数", field: "读取成员",
    static_field: "静态字段", parameter: "参数", this: "当前实例", opaque_string: "字符串（内容未导出）",
    comma: "逗号", semicolon: "分号", split: "拆分", is_empty: "为空", is_null: "为空引用",
    not_null: "非空引用", null: "空引用", unbox_int: "整数拆箱", cast: "类型转换",
    call: "调用结果", static_call: "静态调用结果",
    select_set: "满足条件时加入返回集合", row_column: "当前行下标",
    append_rows: "按条件依序追加，保留重复项",
    select_keys: "按条件收集并去重", merge_keys: "多源筛选后排序去重", list_sources: "逐路遍历",
    receiver: "调用实例", and: "条件全部成立", contains: "集合包含", not_contains: "集合不包含",
    callback: "函数绑定", current_row: "当前行", filter_rows: "逐行筛选", map_rows: "逐行映射",
    concat_text: "拼接文本", join_text: "连接多行", colon: "冒号", group_sorted: "分组后按键排序",
    as_double: "转双精度", divide_double: "双精度除法", decimal: "双精度常量",
    reduce_sum: "求和", reduce_min: "取较小值", reduce_max: "取较大值",
    fold_add: "从零逐行累加", fold_subtract: "从零逐行累减",
  };
  const astRoles = { entry: "本单元入口", helper: "返回值使用的辅助方法", downstream: "下游方法", possible: "可能实现 · 分派待核" };

  function astLabel(node) {
    const parts = [astLabels[node.op] || operators[node.op] || node.op, node.value];
    if (node.op === "state_code" && node.code_label) parts.push("合成码表 · " + node.code_label);
    if (node.callee) parts.push(node.callee.split(":")[0].split("/").pop());
    if (node.unit != null) parts.push("依赖候选 #" + node.unit);
    if (node.path?.length) parts.push("总线调用点 " + node.path.join(" → "));
    else if (node.site != null) parts.push("调用点 " + node.site);
    if (node.objects?.length) parts.push("候选对象 " + node.objects.join("、"));
    if (node.attributes?.length) parts.push("合成字段核对 · " + node.attributes.map(s => s.field + " " + s.code).join("、"));
    if (node.metric) parts.push(`合成核对 · ${node.metric.field}（${node.metric.unit}） ${node.metric.code}`);
    if (node.offset != null && !["parameter", "this"].includes(node.op)) parts.push("@" + node.offset);
    return parts.filter((v) => v != null).join(" ");
  }

  function fieldOptions(source) {
    return source.catalog.flatMap(h => h.term && h.catalog ? h.fields.map(field => ({
      project: "AKG-Operand", item: source.review_id, ref: h.catalog,
      scope: h.term + " · " + field,
    })) : []);
  }

  function sourceTrace(variable, source, index) {
    const options = fieldOptions(source);
    const choice = doc.knowledge.evidence.find(e => e.project === "AKG-Operand" && e.item === source.review_id);
    const review = options.length ? `<label>人工复核意见
      <select data-operand="${index}:${variable}">
        <option value="">未确认字段</option>
        ${options.map((e, i) => `<option value="${i}" ${choice?.ref === e.ref && choice.scope === e.scope ? "selected" : ""}>${html(e.scope)}</option>`).join("")}
      </select></label><p>选择后写入草稿证据。仅显式导出复核意见时用于推测。</p>` : "";
    const chain = source.calls.map((call, i) =>
      `<li>调用点 #${source.path[i]} · @${call.offset}<br><code>${html(call.callee)}</code></li>`
    ).join("");
    const hints = source.catalog.map(h =>
      `<p><b>${html(h.label)}</b> · ${html(h.fields.join("、") || "无字段说明")}</p>`
    ).join("");
    const metric = source.metric;
    const check = metric ? `<div class="ast-metric"><b>合成契约核对 · ${html(metric.field)}（${html(metric.unit)}）</b>
      <p><code>${html(metric.code)}</code> · ${html(metric.quantity)} · 行 [${metric.column}]</p>
      <small>列契约 ${html(metric.rows.slice(0,12))} · 指标字典 ${html(metric.dictionary.slice(0,12))}</small>
      <p>仅核对合成列序、关联键和量纲。未确认生产指标或运行分支。</p></div>`
      : "<p>缺少一致的返回列契约与指标字典，不能按目录顺序绑定。</p>";
    const guard = source.unbox != null
      ? `同键后写覆盖前值。@${source.unbox} 直接拆箱，未见空值保护。`
      : `查值为空或非正时在 @${source.throw_if_null_or_nonpositive} 抛错，未进入比较。`;
    const lookup = source.helper ? `<p>@${source.invoke} 调用 <code>${html(source.helper)}</code>，传入列号 ${source.column}。
      在该方法 @${source.put} 写入 Map，回到当前方法 @${source.get} 查值。${guard}</p>` : "";
    return `<details class="ast-trace"><summary>追踪 ${html(variable)} · 取值 [${source.column}] · 关联键 [${source.key}]</summary>
      <p>来源调用 @${source.source} · 行数组从 0 开始编号</p>${lookup}
      <b>候选总线路径</b>${chain ? `<ol>${chain}</ol>` : "<p>未找到唯一可追踪的调用路径。</p>"}
      <b>目录候选</b>${hints || "<p>未附带匹配的目录证据。</p>"}
      ${check}${review}</details>`;
  }

  function astBranch(node, index, sources, path = "0", prefix = "") {
    const source = node.op === "unknown" && sources?.[node.value];
    const title = html(prefix + (source ? "操作数 " + node.value : astLabel(node)));
    if (!node.children)
      return `<div class="ast-leaf">${title} ${tool("review-ast:" + index + ":" + path, "待核此项", "plus", "text")}</div>${source ? sourceTrace(node.value, source, index) : ""}`;
    return `<details open><summary>${title}</summary>${node.children.map((child, i) => {
      const named = { select_set: ["条件", "加入值"], on_number_format: ["主路径", "回退路径"], choose: ["条件", "成立", "否则"],
        select_keys: ["输入", "条件", "加入值"], merge_keys: ["来源", "条件", "加入值"],
        filter_rows: ["输入", "保留条件"], map_rows: ["输入", "逐行操作"],
        group_sorted: ["来源", "分组键", "取值", "同键处理"], join_text: ["来源", "分隔符"],
        divide_double: ["被除数", "除数"],
        contains: ["筛选集合", "检索键"], not_contains: ["筛选集合", "检索键"],
        split: ["输入", "分隔符", "拆分上限"], array_index: ["数组", "下标"], subtract: ["被减数", "减数"] };
      const role = node.op === "call" ? (i ? "参数 " + (i - 1) : "实例")
        : ["static_call", "callback"].includes(node.op) ? "参数 " + i
        : (named[node.op]?.[i] || (node.children.length === 2 ? ["左", "右"][i] : ""));
      return astBranch(child, index, sources, path + "." + i, role ? role + " · " : "");
    }).join("")}</details>`;
  }

  function expressionView() {
    const view = boundExpressions();
    const message = !view ? "当前草稿没有匹配的扫描证据。请打开保留原始证据引用的导入草稿。"
      : !view.has_facts ? "该扫描未采集表达式证据。可使用 FACTS=1 重新扫描并导入新版本。"
      : !view.trees.length ? "证据范围内未识别出支持的表达式。未覆盖的逻辑仍需人工核查。" : "";
    const scope = view ? `<p>报告 <code>${html(view.report.slice(0, 12))}</code> · ${view.methods} 个证据方法 · ${view.trees.length} 棵局部树</p>` : "";
    const reasons = { cycle: "含循环", exception_handler: "含异常处理", budget: "超出分析上限",
      unsupported: "指令暂不支持", control_flow: "控制流不完整", stack: "栈值不完整",
      unresolved_call: "调用效果待核", no_code: "无方法体", unverified_projection: "构表方式未核实", unverified_callback: "函数体仍有未恢复的操作", unverified_collection: "筛选方法未核实" };
    const gaps = view?.gaps?.length ? `<details class="ast-gaps"><summary>未恢复的返回值 · ${view.gaps.length}</summary>
      ${view.gaps.map(g => `<p>${astRoles[g.role]} · ${html(reasons[g.gap] || g.gap)} @${g.offset} <code>${html(g.method)}</code></p>`).join("")}</details>` : "";
    const content = message ? `<p>${message}</p>` : view.trees.map((tree, i) =>
      `<article class="ast-tree" tabindex="-1"><header><b>${astRoles[tree.role]} · @${tree.offset}</b>
        ${tool("review-ast:" + i, "加入待核问题", "plus")}</header>
        <code>${html(tree.method)}</code>
        ${tree.formula ? `<div class="ast-formula"><b>静态表达式</b> ${html(tree.formula)}</div>` : ""}
        ${astBranch(tree.root, i, tree.sources)}
        <small>静态匹配 · ${html(tree.kind)}</small></article>`
    ).join("");
    return section("表达式 AST", "branch", `<div class="ast-view">${scope}
      <p>从 JVM 字节码重建局部表达式。@ 表示方法内偏移。变量仅在单棵树内有效，实际分支以对应运行轨迹为准。</p>${knowledgeGraph.discoveryPanel(view?.derived)}${knowledgeGraph.readerPanel(view?.derived)}${knowledgeGraph.setPanel(view?.derived)}${knowledgeGraph.functionPanel(view?.derived, true)}${knowledgeGraph.statePanel(view?.derived)}${knowledgeGraph.observationPanel(view?.derived)}${knowledgeGraph.catalogPanel(view?.derived)}${knowledgeGraph.queryPanel(view?.derived?.query)}${gaps}${content}</div>`);
  }

  function scanBinding() {
    return JSON.stringify([doc.knowledge.unit, doc.logic_ir.tools, doc.knowledge.evidence.filter(e =>
      ["AKG-Catalog", "AKG-LLM"].includes(e.project))]);
  }

  function boundExpressions() {
    if (expressions?.derived && expressions.binding !== scanBinding()) return null;
    return expressions && doc.knowledge.evidence.some((e) =>
      e.ref === expressions.report && e.item === expressions.entry && e.project === expressions.project
    ) ? expressions : null;
  }

  function source() {
    return section(
      "草稿 JSON",
      "file",
      `<div class="form"><p>可粘贴导出的草稿。离开本页、保存或测试时校验并应用更改。正式知识卡可从「S07 业务知识卡」复制。</p>
      <textarea aria-label="草稿 JSON" spellcheck="false" data-bind="raw" rows="24">${html(raw ?? JSON.stringify(doc, null, 2))}</textarea></div>`,
      `<div class="actions">${tool("format", "格式化", "list", "text")}${tool("undo", "撤销本页更改", "compare", "text")}</div>`,
    );
  }

  function test() {
    if (!cases.length) cases = [emptyCase()];
    return (
      section(
        "合成用例",
        "bolt",
        `<div class="form"><p>使用当前草稿的 ${doc.logic_ir.rules.length} 条规则。输入扁平 JSON 对象，新增用例自动列出规则字段。请勿提交现场数据。</p>
      ${cases
        .map(
          (c, i) =>
            `<div class="studio-row testcase">${control("用例 " + (i + 1) + " · 输入", "case." + i + ".input", c.input, 2)}${control("预期结果", "case." + i + ".expected", c.expected, decisions)}${
              cases.length > 1 ? tool("remove:case:" + i, "删除用例", "close", "plain") : ""
            }</div>`,
        )
        .join("")}
      <div class="actions">${tool("add:case", "添加用例", "plus", "text")}${tool("run", "运行测试", "play", "btn primary")}</div></div>`,
        tool("fixtures", "载入方向示例", "file", "text"),
      ) + `<div id="test-output" aria-live="polite">${reportView()}</div>`
    );
  }

  function reportView() {
    if (!result) {
      return staleResultNotice
        ? `<div class="stale-notice">${icon("alert")}<span>规则或测试输入已变更，旧试运行结果已失效，请重新运行测试。</span></div>`
        : "";
    }
    const count = result.results.filter((r) => r.passed).length;
    const allPassed = count === cases.length;
    return section(
      `${count} / ${cases.length} 符合预期`,
      allPassed ? "check" : "compare",
      table(
        ["用例", "预期", "实际", "判定依据", "结果"],
        result.results.map((r, i) => [
          String(i + 1),
          decisions[cases[i].expected],
          decisions[r.decision],
          `<details><summary>${html(r.reason)}</summary>${r.trace
            .map((t) => {
              const rule = doc.logic_ir.rules[t.rule - 1];
              return `<p>${t.rule}. ${html(rule.name)} · ${t.checks
                .map((v, j) => html(expression(rule.conditions[j])) + " " + (v === null ? "未知" : v ? "✓" : "✗"))
                .join("　")}</p>`;
            })
            .join("")}</details>`,
          r.passed
            ? epistemicBadge("verified", "符合")
            : epistemicBadge("blocked", "差异"),
        ]),
      ) + `<p class="studio-note">草稿摘要 <code>${html(result.revision)}</code> · 测试仅内存运行，不授予执行权</p>`,
      tool("report", "导出测试报告", "download", "text"),
    );
  }

  function statusBadgeHtml() {
    if (dirty) return epistemicBadge("gap", "未保存更改");
    if (revision) return epistemicBadge("verified", "已保存 · " + revision.slice(0, 8));
    return epistemicBadge("synthetic", "未保存草稿");
  }

  function render() {
    if (!doc) reset("demo");
    const k = doc.knowledge;
    const editors = [irEditor, edit, rules, source, preview, test, expressionView, checkView];
    const isNarrow = window.innerWidth < 1200;
    const showCompanion = companionOpen && !isNarrow;
    if (showCompanion && tabs[current][3]) current = 2;

    const returnCtx = typeof knowledgeGraph !== "undefined" ? knowledgeGraph.getReturnContext() : null;
    const returnBtn = `<button type="button" class="btn kg-return-btn" data-graph-return>${icon("chevron-left")}<span>${returnCtx ? `返回 · ${html(returnCtx.originLabel)}` : "返回业务知识图谱"}</span></button>`;

    return `<div id="studio" ${pending ? "inert" : ""}>
      ${title(
        "业务单元设计",
        "草稿在当前部署内共享。仅填写可共享的定义与引用，测试不访问外部服务。",
        returnBtn +
          tool("library", "草稿库", "layers") +
          tool("new", "新建业务单元", "plus") +
          tool("save", "保存草稿 (⌘S)", "check", "btn primary"),
      )}
      <section class="panel studio-bar">
        <div class="panel-title">
          <div class="heading">
            <code id="doc-unit" class="unit">${html(k.unit || "草稿")}</code>
            <h2 id="doc-title">${html(k.title || "未命名业务单元")}</h2>
            <span id="draft-status" role="status">${statusBadgeHtml()}</span>
          </div>
          <div class="actions">
            ${id ? tool("copy", "另存为", "copy", "text") : ""}
            ${tool("export", "导出草稿", "download", "text")}
            <button type="button" class="btn" id="companion-toggle" data-studio="toggle-companion" aria-pressed="${companionOpen}">
              ${icon("split")}<span>${companionOpen ? "收起联动面板" : "分屏联动"}</span>
            </button>
          </div>
        </div>
        <div class="studio-tabs${showCompanion ? "" : " is-single"}">${tabs
          .map(([, label, symbol, responsiveOnly], i) => {
            const countBadge = i === 2 ? `<b id="rules-count">${doc.logic_ir.rules.length}</b>` : "";
            return `<button type="button" class="${responsiveOnly ? "studio-tab-responsive" : ""}" data-studio="tab:${i}" aria-pressed="${i === current}">${icon(symbol)}${label}${countBadge}</button>`;
          })
          .join("")}</div>
      </section>
      <p id="studio-error" role="alert"></p>
      <div class="studio-layout ${showCompanion ? "" : "is-single"}" id="studio-layout">
        <div class="studio-editor" id="studio-editor">${editors[current]()}</div>
        <aside class="panel studio-companion" aria-label="实时预览与执行测试">
          <div class="studio-companion-head">
            <div class="segmented" role="tablist">
              <button type="button" role="tab" data-studio="companion:preview" aria-pressed="${companionMode === "preview"}">知识卡预览</button>
              <button type="button" role="tab" data-studio="companion:test" aria-pressed="${companionMode === "test"}">${icon("play")}执行测试</button>
            </div>
            ${epistemicBadge("synthetic", "内存模拟")}
          </div>
          <div class="studio-companion-body" id="studio-companion-body">
            ${companionMode === "preview" ? preview() : test()}
          </div>
        </aside>
      </div>
    </div>`;
  }

  function syncEvidenceLink() {
    if (page !== "studio" || !/^#studio(?:\?|$)/.test(location.hash)) return;
    const tab = tabs[current][0];
    const link = id && (tab === "ast" || tab === "checks")
      ? "#studio?" + tab + "=" + encodeURIComponent(id) : "#studio";
    if (location.hash !== link) history.replaceState(null, "", link);
  }

  function redraw(preserveScroll = false) {
    if (page !== "studio") return;
    const y = preserveScroll ? window.scrollY : 0;
    $("#main").innerHTML = render();
    syncEvidenceLink();
    if (preserveScroll) window.scrollTo(0, y);
    syncNavDirty();
  }

  function onNavigate() {
    setCrumb([
      { label: "工作台", href: "#graph" },
      { label: "业务单元设计", href: "#studio" },
      { label: doc?.knowledge?.title || "草稿", current: true },
    ]);
    syncNavDirty();
  }

  function refreshCompanionOnly() {
    const body = $("#studio-companion-body");
    if (!body) return;
    if (companionMode === "preview") {
      body.innerHTML = preview();
    } else if ($("#test-output")) {
      $("#test-output").innerHTML = reportView();
    }
  }

  function invalidate(markStale = false) {
    if (result) staleResultNotice = markStale;
    result = null;
    if ($("#test-output")) $("#test-output").innerHTML = reportView();
    if ($("#studio-error")) $("#studio-error").textContent = "";
  }

  function mark(updateCompanion = true) {
    dirty = true;
    invalidate(true);
    if ($("#draft-status")) $("#draft-status").innerHTML = statusBadgeHtml();
    if ($("#doc-title")) $("#doc-title").textContent = doc.knowledge.title || "未命名业务单元";
    if ($("#doc-unit")) $("#doc-unit").textContent = doc.knowledge.unit || "草稿";
    if ($("#rules-count")) $("#rules-count").textContent = String(doc.logic_ir.rules.length);
    if (updateCompanion) refreshCompanionOnly();
    syncNavDirty();
  }

  document.addEventListener("change", (event) => {
    const select = event.target;
    if (!select.dataset.operand) return;
    const [index, variable] = select.dataset.operand.split(":");
    const source = boundExpressions()?.trees[index]?.sources?.[variable];
    if (!source) return;
    const keep = doc.knowledge.evidence.filter(e => e.project !== "AKG-Operand" || e.item !== source.review_id);
    if (select.value !== "") {
      if (keep.length >= 50) {
        select.value = "";
        notify("证据条数已达上限，请先整理业务定义。", "error");
        return;
      }
      keep.push(fieldOptions(source)[Number(select.value)]);
    }
    doc.knowledge.evidence = keep;
    mark();
  });

  document.addEventListener("input", (e) => {
    const path = e.target.dataset.bind;
    if (!path) return;
    const value = e.target.value;
    if (path === "raw") {
      if (raw === null) dirtyBeforeJson = dirty;
      raw = value;
      mark(false);
      return;
    }
    const parts = path.split(".");
    const prop = parts.pop();
    const isCase = parts[0] === "case";
    const obj = parts.reduce((a, p) => a[p], isCase ? { case: cases } : doc);
    if (path === "logic_ir.group") {
      if (value.trim()) obj[prop] = value;
      else delete obj[prop];
      mark(true);
      return;
    }
    obj[prop] = Array.isArray(obj[prop])
      ? value
          .split("\n")
          .map((s) => s.trim())
          .filter(Boolean)
      : value;
    if (isCase) {
      staleResultNotice = Boolean(result);
      invalidate(Boolean(result));
      return;
    }
    if (prop === "op") {
      if (["missing", "present"].includes(value)) obj.value = "";
      dirty = true;
      invalidate(true);
      redraw(true);
      document.querySelector(`[data-bind="${path}"]`)?.focus();
      return;
    }
    mark(true);
  });

  window.addEventListener("beforeunload", (e) => {
    if (dirty) {
      e.preventDefault();
      e.returnValue = true;
    }
  });

  document.addEventListener("keydown", (e) => {
    if (page === "studio" && (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      $('[data-studio="save"]')?.click();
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
    if (response.status === 409) throw Error("草稿已有新修订。可点击「另存为」保存为新草稿，或从草稿库重新打开。");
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

  async function replace(kind, saved, binding) {
    if (dirty) {
      const ok = await confirmModal({
        title: "放弃未保存更改？",
        message: "当前业务单元存在尚未保存的修改，切换后这些修改将丢失。",
        confirmLabel: "放弃并切换",
        cancelLabel: "继续编辑",
        tone: "danger",
      });
      if (!ok) return;
    }
    reset(kind, saved, binding);
    if (dialog.open) dialog.close();
    if (page !== "studio") location.hash = "studio";
    else {
      redraw(false);
      onNavigate();
    }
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
    if (op === "callback") {
      const view = boundExpressions();
      const fn = view?.derived?.functions?.find(f => f.offset === Number(key) && f.status === "consumed");
      const n = fn ? view.trees.findIndex(t => t.method === fn.target && t.role === "helper" && t.kind === "return_expression") : -1;
      const tree = document.querySelectorAll("#studio-editor .ast-tree")[n];
      if (!tree) throw Error("当前草稿缺少该函数的表达式。");
      requestAnimationFrame(() => {
        tree.querySelector("details")?.setAttribute("open", "");
        tree.focus({ preventScroll: true });
        tree.scrollIntoView({ block: "center" });
      });
      return;
    }
    if (op === "toggle-companion") {
      companionOpen = !companionOpen;
      redraw(true);
      return;
    }
    if (op === "companion") {
      companionMode = key;
      const body = $("#studio-companion-body");
      if (body) {
        document.querySelectorAll('[data-studio^="companion:"]').forEach((el) => {
          el.setAttribute("aria-pressed", el.dataset.studio === "companion:" + key);
        });
        body.innerHTML = companionMode === "preview" ? preview() : test();
      }
      return;
    }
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
              `<button type="button" class="hit" data-studio="start:${kind}">${name}<small>${hint}</small></button>`,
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
              `<button type="button" class="hit" data-studio="open:${html(d.id)}">${html(d.unit)} · ${html(d.title)}<small>${html(d.version)} · ${html(new Date(d.updated).toLocaleString())} · ${html(d.revision.slice(0, 8))}</small></button>`,
          )
          .join("") || '<p class="empty">尚无草稿。编辑后点击「保存草稿」。</p>',
      );
      return;
    }
    if (op === "open") return replace("saved", await request("drafts/" + key));
    if (op === "format") {
      const sourceText = raw ?? JSON.stringify(doc, null, 2);
      const parsed = parse(sourceText, "草稿");
      raw = JSON.stringify(parsed, null, 2);
      redraw(true);
      notify("已格式化 JSON", "info");
      return;
    }
    if (op === "undo") {
      if (raw !== null) dirty = dirtyBeforeJson;
      raw = null;
      redraw(true);
      return;
    }
    if (raw !== null) {
      const parsed = parse(raw, "草稿");
      await request("validate", parsed);
      doc = normalize(parsed);
      raw = null;
      redraw(true);
      if ($("#studio")) $("#studio").inert = true;
    }
    if (op === "save" || op === "copy") {
      const saved = await request("drafts", {
        document: doc,
        id: op === "copy" ? null : id,
        revision: op === "copy" ? null : revision,
      });
      if (op === "copy") expressions = null;
      id = saved.id;
      revision = saved.revision;
      dirty = false;
      redraw(true);
      onNavigate();
      notify(op === "copy" ? "已另存为新草稿" : "草稿已保存到当前部署", "success");
      return;
    }
    if (op === "export") {
      await request("validate", doc);
      return download("draft", doc, "AKG");
    }
    if (op === "report" && result)
      return download("test", { ...result, document: doc, cases: caseData() }, "AKG");
    if (op === "run") {
      staleResultNotice = false;
      invalidate(false);
      result = await request("simulate", { document: doc, cases: caseData() });
      if ($("#test-output")) {
        $("#test-output").innerHTML = reportView();
        $("#test-output").scrollIntoView({ block: "nearest" });
      }
      return;
    }
    if (op === "review-ast") {
      const view = boundExpressions();
      const tree = view?.trees[Number(key)];
      if (!tree) throw Error("扫描引用已变更，请重新核对。");
      const path = index || "0";
      const node = path.split(".").slice(1).reduce((n, step) => n.children[step], tree.root);
      const source = node.op === "unknown" && tree.sources?.[node.value];
      const label = source ? `${node.value} 取值 [${source.column}] 关联键 [${source.key}] 来源 @${source.source}` : astLabel(node);
      const question = `核对「${label}」的输入来源和业务含义 · ${tree.method} @${tree.offset} · 节点 ${path} · ${view.report.slice(0, 12)}`;
      const questions = doc.knowledge.unknowns;
      if (questions.includes(question)) return notify("已在待核问题中", "info");
      if (questions.length >= 50 || question.length > 512) throw Error("待核问题超出长度或条数限制。");
      questions.push(question);
      mark();
      notify("已加入业务定义的待核问题，保存草稿后生效", "success");
      return;
    }
    if (op === "tab") {
      current = Number(key);
      if (current === 5 && !cases.length) cases = [emptyCase()];
      redraw(false);
      return;
    }
    if (op === "fixtures") {
      const ok = await confirmModal({
        title: "载入合成方向示例？",
        message: "使用四组内置方向用例替换当前测试输入，此操作仅影响测试区。",
        confirmLabel: "确认替换",
        cancelLabel: "取消",
      });
      if (!ok) return;
      cases = fixtureCases();
      staleResultNotice = false;
      invalidate(false);
      if ($("#studio-companion-body") && companionMode === "test") {
        $("#studio-companion-body").innerHTML = test();
      } else {
        redraw(true);
      }
      return;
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
      if (key === "case") {
        staleResultNotice = Boolean(result);
        invalidate(Boolean(result));
        if ($("#studio-companion-body") && companionMode === "test") {
          $("#studio-companion-body").innerHTML = test();
          return;
        }
      } else {
        dirty = true;
        invalidate(true);
      }
    }
    if (op === "up" || op === "down") {
      const src = Number(key),
        dest = src + (op === "up" ? -1 : 1);
      doc.logic_ir.rules.splice(dest, 0, ...doc.logic_ir.rules.splice(src, 1));
      dirty = true;
      invalidate(true);
    }
    redraw(true);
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
    if (panel) panel.inert = true;
    try {
      await act(action);
    } catch (e) {
      if (dialog.open) dialog.close();
      const box = $("#studio-error");
      if (box) {
        box.textContent = e.message;
        box.scrollIntoView({ block: "nearest" });
      } else notify(e.message, "error");
    } finally {
      if ($("#studio")) $("#studio").inert = false;
      busy = false;
    }
  });

  return {
    render,
    onNavigate,
    async openAst(key, target = "ast") {
      if (dirty || busy) {
        syncEvidenceLink();
        notify(dirty ? "已保留未保存的编辑，请先保存草稿再打开链接。" : "正在处理当前草稿，请稍后再打开链接。", "info");
        return;
      }
      const route = location.hash;
      const navigation = generation;
      const active = () => page === "studio" && generation === navigation && location.hash === route;
      const setState = (label, role) => {
        setCrumb([
          { label: "工作台", href: "#graph" },
          { label: "业务单元设计", href: "#studio" },
          { label, current: true },
        ]);
        $("#main").innerHTML = `<section class="panel"><p role="${role}">${html(label)}</p>
          <a href="#graph">返回业务知识图谱</a></section>`;
      };
      setState("正在读取草稿证据…", "status");
      try {
        if (!/^[a-f0-9]{32}$/.test(key)) throw Error();
        const saved = await fetchStudio("drafts/" + key);
        if (!active()) return;
        if (saved.id !== key) throw Error();
        reset("saved", saved);
        current = tabs.findIndex(([name]) => name === target);
        redraw();
        onNavigate();
      } catch {
        if (active()) setState("无法打开该草稿，请检查部署与草稿标识。", "alert");
      }
    },
    isDirty: () => Boolean(dirty),
    create: (binding) => {
      if (!busy) void replace("blank", null, binding);
    },
    open: async (node) => {
      if (busy) return;
      const saved = node.draft
        ? await request("drafts/" + node.draft)
        : { document: await request("tool-example") };
      if (page === "graph" || page === "unit") await replace("saved", saved);
    },
    fork: () => {
      if (!busy) void replace("fork");
    },
  };
})();
