"use strict";

const knowledgeGraph = (() => {
  const columns = {
    jar: ["box", "JAR 制品", "v-jar"],
    tool: ["bolt", "算子与调用", "v-tool"],
    unit: ["layers", "业务知识单元", "v-unit"],
    model: ["db", "数据模型", "v-model"],
  };
  const catalogOrder = ["unit", "jar", "tool", "model"];
  const scopes = { all: "全部", fixture: "合成示例", knowledge: "知识契约", draft: "草稿" };
  const viewModes = { lineage: "四列血缘", catalog: "目录脑图", ego: "关系透视" };
  const originLabels = { distilled: "JAR 识别", authored: "手工编写", contract: "知识契约" };
  const relations = {
    static: "静态调用",
    describe: "知识查阅",
    propose: "引用调用",
    mapping: "字段映射",
    candidate: "候选来源",
    returns_to: "返回值输入",
  };

  const fieldRole = { predicate: "条件", filter_key: "筛选键", membership: "检索键", result: "返回列",
    condition: "筛选列", projection: "输出列", group_key: "分组键", measure: "取值列",
    text_condition: "文本条件", numeric_condition: "数值条件" };

  function reviewSheet(sheet) {
    const sections = [["业务判断", sheet.business], ["MCP 转换参考", sheet.design]];
    const note = "内置模型推测 · 待审，未发布";
    const text = [note, ...sections.flatMap(([title, rows]) =>
      ["", title, ...rows.map(([key, value]) => key + " · " + value)]), "", sheet.source].join("\n");
    return `<section class="kg-insp-sec kg-review-sheet">
      <h3>业务判断</h3><p class="kg-question-box">${note}</p>
      ${sections.map(([title, rows], i) => `${i ? "<h3>MCP 转换参考</h3>" : ""}
        <div class="kg-ir-list">${rows.map(([key,value]) =>
          `<div class="kg-ir-item"><span>${html(key)}</span><p>${html(value)}</p></div>`).join("")}</div>`).join("")}
      <button type="button" class="kg-btn-compact" data-graph="copy-review">复制判断与转换参考</button>
      <pre hidden>${html(text)}</pre></section>`;
  }

  function discoveryPanel(proof) {
    const d = proof?.discovery_review;
    if (!d) return "";
    const labels = ["输入来源", "对象与字段", "计算过程", "分支与例外", "下层依赖", "输出粒度"];
    const role = {unit:"独立业务候选", support:"辅助逻辑待核", review:"边界待核"};
    const decision = {duplicate:"疑似重复", distinct:"有差异", review:"需复核"};
    const r = d.latest;
    const peers = d.comparison.map(c => `<p><b>候选 #${html(c.peer)} · ${html(decision[c.decision])}</b> ${html(c.basis)}</p>`).join("");
    return `<section class="query-panel discovery-panel">
      <h4>Logic IR 完整度 · ${html(d.grade)}</h4>
      <p>${html(role[r.role])} · 内置模型初评${d.review_required ? " · 需复核" : ""}</p>
      ${proof.discovery_model ? `<p><b>推断模型</b> ${html(proof.discovery_model)} · 审计 ${html(String(d.audit).slice(0, 12))}</p>` : ""}
      <div class="discovery-axes">${labels.map((label,i) => `<div><span>${label}</span><b>${html(r.axes[i])}</b></div>`).join("")}</div>
      <p><b>模型解释</b> ${html(r.basis)}</p><p class="query-gap"><b>待核</b> ${html(r.gap)}</p>
      ${d.facts ? `<p><b>合成实测</b> 正常返回 ${d.facts.正常返回次数} 次 · 不同返回值 ${d.facts.不同返回值组数} 组${d.facts.异常.length ? " · " + html(d.facts.异常.join("、")) : ""}</p>` : ""}
      <small>静态条款 ${d.clauses} 条 · 合成运行 ${d.cases} 组 · ${d.available ? "已观察分支方向 " + d.directions + "/" + d.available : "本项未提取可计数的分支条款"}</small>
      ${d.window ? `<p><b>国调网关 · 实验应用整窗对拍</b> 量测请求 ${html(d.window.source_calls)} 次 · ${html(d.window.points)} 点 · ${html(d.window.matched)} 个输出一致。单位与业务质量待核。</p>
        <p><b>合成样本列关系</b> ${(d.frame_evidence || []).map(c => `[${html(c.column)}] ${html(c.function)}`).join(" · ")}。留出 ${html(d.frame_evidence?.[0]?.held_out || 0)} 组，仅适用于实验适配器。</p>` : ""}
      ${d.boundaries ? `<details class="query-read"><summary>算子边界复核 · ${d.boundaries.length} 项</summary>
        <small>模型审计 ${html((d.boundary_audit || d.audit).slice(0,12))}</small>
        ${d.boundaries.map(b => `<p><b>${b.call == null ? "入口" : "辅助调用 @" + b.call} · ${html(b.name)}</b>
          · ${html(({rule:"规则",composite:"组合",support:"辅助",review:"待核"})[b.kind])} · ${html(b.basis)}</p>
          <p>${html(b.formula)}</p><p class="query-gap">${html(b.gap)}</p>`).join("")}
        ${(proof.boundary_gaps || []).map(b => `<p class="query-gap">暂缓展示 · ${html(b.name)} · ${html(b.reason)}</p>`).join("")}
        </details>` : ""}
      ${!d.boundaries && r.operator ? `<p><b>可复用片段建议</b> ${html(r.operator)} · 未发布</p>` : ""}
      <details class="query-read"><summary>查看静态初评和补充判断</summary>
        <p>静态 · ${html(d.prior.grade)} · ${html(d.prior.hypothesis)}</p><p>${html(d.prior.basis)}</p>
        <p>补充后 · ${html(r.grade)} · ${html(r.hypothesis)}</p>
        <p>取数路径不同但结果相同 ${d.contrasts.filter(k=>k==="same_output_different_reads").length} 对 · 仅一个实参变化且结果不同 ${d.contrasts.filter(k=>k==="single_argument_difference").length} 对</p>
        <small>审计 ${html(d.audit.slice(0,12))} · 观察 ${html(d.snapshot.slice(0,12))}</small>
      </details>
      ${peers ? `<details class="query-read"><summary>相近单元判重 · ${d.comparison.length} 对</summary>${peers}</details>` : ""}
      <small>合成应用 · 推断未提供人工列契约 · 目录字段待核 · 未授权执行</small>
    </section>`;
  }

  function readerPanel(proof) {
    const review = proof?.reader_usage;
    if (!review || review.report !== proof.report || review.executable !== false) return "";
    const roles = { ...fieldRole, lookup_key: "匹配键", operand: "计算输入", read: "读取", projection: "输出" };
    const comparison = { eq: "等于", ne: "不等于", ge: "大于等于", gt: "大于", le: "小于等于", lt: "小于" };
    const encoding = { rows: "逐行读取", comma_keep_empty: "逗号分列，保留末尾空列", scalar: "单值" };
    const gaps = { no_direct_column: "本入口未定位到直接读列。请核对下层单元的返回值。",
      unresolved_source: "部分取数路径未能绑定到具体列。", unresolved_return_or_dispatch: "返回值或动态调用尚未定位。" };
    const name = method => method.split(":")[0].split("/").pop();
    const path = use => use.path.map(i => "#" + i).join(" → ");
    const useLine = (u, peer) => {
      const width = u.parse === "int32" ? " · 32 位整数" : u.parse === "int64" ? " · 64 位整数" : "";
      const where = u.offset != null ? "读取 @" + u.offset : "运算 @" + u.operation_offset;
      const owner = u.offset != null && u.helper ? name(u.helper) : name(u.entry);
      return `<div class="reader-use">${peer ? "<b>" + html(name(u.entry)) + " · </b>" : ""}${html((roles[u.role] || u.role) + width)}
        <small>${html(path(u) + " · " + owner + " " + where)}</small></div>`;
    };
    const column = c => {
      const others = c.related.length ? `<details class="reader-peers">
        <summary>反查同列 · 其他入口 ${c.related.length + c.more} 处</summary>
        ${c.related.map(u => useLine(u, true)).join("")}
        ${c.more ? '<small>另有 ' + html(c.more) + ' 处，详见扫描报告。</small>' : ""}</details>` : "";
      return `<li data-position="${html(c.position)}"><span>列 ${html(c.position)}</span>
        <div>${c.own.map(u => useLine(u, false)).join("")}${others}</div></li>`;
    };
    const group = r => `<div class="query-read reader-group">
      <b>${html(name(r.method))}</b> · ${html(encoding[r.encoding])}
      <ol>${r.columns.map(column).join("")}</ol>
      ${r.other_positions.length ? "<small>仅在其他入口见到的列位置 · " + html(r.other_positions.join("、")) + "</small>" : ""}
      <details class="reader-signatures"><summary>取数方法与总线签名</summary>
        <code>${html(r.method)}</code><code>${html(r.anchor)}</code>
        <small>同版路径 ${html(r.ref.slice(0,12))}</small></details></div>`;
    const count = review.readers.reduce((n, r) => n + r.columns.length, 0);
    const subtitle = count ? count + " 个列位置" : "直接来源待核";
    const trial = review.trial;
    const warning = trial?.conflicting_assignments
      ? `<b class="reader-conflict">同一输入输出关系有 ${html(trial.conflicting_assignments)} 种字段解释，尚未选定映射</b>` : "";
    const trialPanel = trial ? `<div class="query-read reader-trial">
      <b>合成样本候选 · ${html(trial.label)}</b>
      <p>条件列 ${html(trial.condition.position)} 可能是${html(trial.condition.field)}，输出列 ${html(trial.projection.position)} 可能是${html(trial.projection.field)}。</p>
      <small>首批 ${html(trial.batches[0])} 行 · 复核 ${html(trial.batches[1])} 行 · ${html(trial.checks)} 次筛选 · 试验 ${html(trial.revision.slice(0,12))}</small>
      <small>仅核对本份合成参照，现场列序、对象身份和单位待核。</small></div>` : "";
    return `<details class="query-panel reader-usage"><summary>取数列与调用链 · ${html(subtitle)}${warning}</summary>
      <p>按字节码定位，列从 0 开始。# 是调用点，@ 是方法内偏移。这里只说明代码如何用列，字段含义和实际执行仍需另行核对。</p>
      ${review.shapes.map(s => `<div class="reader-shape">筛选片段 · 列 ${html(s.condition)} ${html(comparison[s.predicate])}入参 0 时，按原序输出列 ${html(s.projection)}，保留重复项。</div>`).join("")}
      ${trialPanel}${review.readers.map(group).join("")}
      ${review.gaps.map(g => '<p class="query-gap">' + html(gaps[g] || "缺少列依据。") + "</p>").join("")}
      <small>同版扫描 ${html(review.report.slice(0,12))} · 未使用行契约或指标字典</small></details>`;
  }

  function catalogPanel(proof) {
    const review = proof?.catalog_review;
    if (!review) return "";
    const names = { missing: "所选对象中无同名候选", ambiguous: "多个对象同名，待辨别",
      name_conflict: "对象代码相同，名称待核", candidate: "对象候选" };
    const types = { text: "文本", integer: "整数", decimal: "数值", date: "日期", other: "类型待核" };
    const cases = { absent: "本表未找到同名列", ambiguous: "有多个同名列", incomplete: "字段标签不全",
      unit_unknown: "单位待核", type_unknown: "类型待核", reference: "引用关系待核", candidate: "字段候选" };
    const title = review.origin === "sqlite_snapshot" ? "电科院目录核对 · 历史副本" : "合成目录对照";
    const fieldRow = (f) => {
      const unit = f.unit ? " · " + f.unit : "";
      const name = fieldRole[f.role] ? fieldRole[f.role] + " · " : "";
      const hint = f.status === "code" ? "编码引用" + (f.unit ? "，不能直接当作 " + f.unit : "，需核对字典") : cases[f.status];
      const choices = f.matches.map(m => m.label + "（" + types[m.type] + (m.primary ? "主键" : "") + "）");
      return `<li data-field-status="${html(f.status)}"><span>${html(name + f.field + unit)}</span>
        ${choices.length ? "候选列 " + html(choices.join("、")) : ""}
        <b>${html(hint)}</b><small>${html(f.code)}</small></li>`;
    };
    const groupRow = (g) => {
      const items = g.alternatives.map(obj =>
        `<div><b>${html(obj.label)}</b> · ${html(obj.basis === "name" ? "同名" : obj.basis === "qualifier" ? "名称含限定词" : "仅代码相同")}
          ${obj.fields.length ? "<ol>" + obj.fields.map(fieldRow).join("") + "</ol>" : ""}</div>`).join("");
      return `<div class="query-read"><small>合成对象 ${html(g.label)} · ${html(names[g.status])}</small>
        ${items || html(g.used.join("、"))}</div>`;
    };
    return `<section class="query-panel catalog-review"><h4>${title}</h4>
      ${review.groups.map(groupRow).join("")}
      <small>本次核对 ${review.objects} 类对象 · 来源版本 ${html(review.snapshot.slice(0,12))} · 投影 ${html(review.projection.slice(0,12))}</small>
      <p>只核对合成规则用到的列。候选不能确认指标、单位换算或现场权限。</p></section>`;
  }

  function scopeLimit(limit) {
    if (limit?.unlinked_scalar) {
      const r = limit.unlinked_scalar;
      return `<p class="scalar-gap"><b>标量归属待核</b> · ${html(r.objects.join("、"))}（${html(r.fields.join("、"))}）缺少与${html(r.contributors.join("、"))}关联的标识。仅凭累加明细无法确定限额归属。</p>`;
    }
    const boundary = limit?.boundary, t = boundary?.below_example;
    if (!t) return "";
    return `<p class="boundary-gap"><b>按公式构造</b> · ${html(boundary.fields[0])}为 ${html(t.x)} ${html(boundary.unit)}，低于${html(boundary.fields[1])} ${html(t.y)} ${html(boundary.unit)} 时也能入选。不能据此断定越限。</p>`;
  }

  function predicateInputs(inputs, review) {
    const title = review?.origin === "sqlite_snapshot" ? "电科院历史目录" : review ? "合成目录" : "目录待核";
    const gaps = {missing:"未找到对象候选", ambiguous:"存在多个候选", name_conflict:"对象名称有冲突",
      absent:"未找到同名列", incomplete:"字段标签不全", code:"编码换算待核", reference:"字段引用待核",
      unit_unknown:"单位待核", type_unknown:"类型待核", candidate:"同名列待核"};
    const lines = inputs.map(input => {
      const groups = (review?.groups || []).filter(g => g.term === input.term && g.used.includes(input.code)
        && g.sites.some(i => input.path.includes(i)));
      const group = groups.length === 1 ? groups[0] : null;
      const fields = group?.alternatives.flatMap(a => a.fields).filter(f =>
        f.code === input.code && f.unit === input.unit && f.field === input.field) || [];
      const status = group?.status === "candidate" ? (fields.length === 1 ? fields[0].status : null) : group?.status;
      return `<small data-operand="${input.name}">${input.name} · ${html(input.field)}（${html(input.unit)}） · ${html(gaps[status] || "未绑定同版目录证据")}</small>`;
    });
    return `<div class="predicate-inputs"><b>${title}</b>${lines.join("")}
      <small>样本取自合成应用，实际指标与对象关联待核。</small></div>`;
  }

  function predicateUsage(usage) {
    if (!usage?.cases?.length) return "";
    const {cases, binding} = usage;
    const hidden = cases.filter(c => c.hidden_failure).length;
    const [shared] = binding.narrower;
    const route = sites => sites.map(s => "#" + html(s)).join(" → ");
    const stage = {before:"进入集合处理前停止", producer:"集合处理中停止", after:"计算后续实参时停止", none:"已进入判定方法"};
    const titles = {
      empty:"空输入", miss:"只有未命中行", first:"首行命中", last:"末行命中", repeat:"命中行重复",
      absent_after_hit:"命中后缺参照", zero_after_hit:"后写入的参照为零",
      zero_replaced:"后写入的正数覆盖零值", guard_first:"首行缺参照",
      unused_invalid:"未引用的参照超出整数范围", narrow_input:"数值超出 32 位，在 64 位内",
      invalid_input:"第二行数值超出 64 位", prior_failure:"同时超出 32 位且缺参照",
      early_decision:"首个条件可决定结果", guard_before_decision:"首个条件成立但缺参照",
      late_argument:"首个条件成立但末项越界"
    };
    const rows = cases.map(c => {
      const outcome = c.producer === "guard" ? "参照缺失或非正" : c.producer === "number" ? "整数解析失败" : c.presence ? "非空" : "空集";
      return `<li data-stop="${html(c.stop)}" data-hidden-error="${c.hidden_failure ? "yes" : "no"}">
        <b>${html(titles[c.key] || c.key)}</b><span>单独运行 · 比较 ${c.compared} 次，${outcome}${c.hidden_failure ? "，提前结束会漏错" : ""}</span>
        <span>从调用方运行 · 比较 ${c.consumer_compared} 次，${html(stage[c.stop])}</span></li>`;
    }).join("");
    return `<section class="predicate-usage">
      <b>调用方只用非空标记，仍需检查后续行</b>
      <p>合成对照中，首行命中就返回会漏掉 ${hidden} 组错误。若第一行命中，第二行缺参照，集合处理仍会停止，判定方法不会收到实参。</p>
      <small>调用点 #${html(binding.site)} · 判定方法的第 ${binding.parameter + 1} 个实参 · <code>${html(binding.consumer)}</code></small>
      <div class="predicate-paths">
        <b>同一读列的两种整数范围</b>
        <p>${html(shared.field)}（${html(shared.unit)}）在前一个实参中按 32 位读取，在集合处理中按 64 位读取。合成值 2147483648 能单独比较，经过调用方会提前报错。</p>
        <small>32 位 · <code>${route(shared.integer_path)}</code></small>
        <small>64 位 · <code>${route(shared.long_path)}</code></small>
      </div>
      <details><summary>对照两种运行入口 · ${cases.length} 组</summary>
        <p>调用方先计算前一项，再处理集合，最后计算后一项。全部成功后才执行判定方法的条件分支。</p>
        <ol aria-label="集合和调用方的求值顺序">${rows}</ol>
        <small>合成回执 ${html(usage.revision.slice(0,12))} · 不支持用首项命中替代完整求值</small>
      </details>
    </section>`;
  }

  function predicatePanel(proof, review) {
    if (!proof?.cases?.length) return "";
    const exact = proof.cases.filter(c => c.outcome === "exact").length;
    const different = proof.cases.filter(c => c.selected !== c.unbounded).length;
    const answer = value => value ? "成立" : "不成立";
    const rows = proof.cases.map(c => {
      const result = c.outcome === "exact" ? `Java 与 Python 均${answer(c.selected)}`
        : c.outcome === "overflow" ? `Java ${answer(c.selected)} · 无限精度${answer(c.unbounded)} · 乘积溢出，拒绝复用`
        : c.stop === "missing" ? "未找到参照值，未解析 x"
        : c.stop === "nonpositive" ? "参照值非正，未解析 x"
        : c.stop === "reference_range" ? "参照值超出 32 位，建表时停止" : "x 超出 64 位，解析时停止";
      return `<li data-outcome="${html(c.outcome)}"><code>x = ${html(c.x)} · y = ${html(c.y ?? "缺失")}</code><span>${html(result)}</span></li>`;
    }).join("");
    return `<details class="predicate-proof">
      <summary>判定片段 · ${exact} 组一致，${proof.cases.length - exact} 组拒绝复用</summary>
      <p>只提取两个数值的比较，返回真或假。调用方负责取数、按标识关联和去重。未发布为工具。</p>
      ${predicateInputs(proof.inputs, review)}
      ${predicateUsage(proof.usage)}
      <p>精确计算范围为 <code>|x| ≤ ${html(proof.max_magnitude)}</code> 且 <code>1 ≤ y ≤ ${html(proof.max_reference)}</code>。这是整数运算边界，不代表业务限额。</p>
      <p class="predicate-warning">Java 使用 64 位有符号乘法。直接按无限精度复算时，${different} 组合成输入判断相反。</p>
      <ol aria-label="判定片段的整数边界">${rows}</ol>
      <small>片段 ${html(proof.candidate.slice(0,12))} · 模块 ${html(proof.module.slice(0,12))} · 回执 ${html(proof.revision.slice(0,12))}</small>
    </details>`;
  }

  function thresholdPanel(plan) {
    if (!plan?.cases?.length) return "";
    const sign = {ge: "≥", gt: ">", le: "≤", lt: "<"}[plan.comparison];
    const [a,b] = plan.factors, [x,y] = plan.equality;
    const example = plan.cases.find(t => t.selected && 0 < t.x && t.x < t.y);
    const rows = plan.cases.map(t => {
      const equal = Math.abs(t.x) === x && t.y === y;
      return `<tr data-x="${html(t.x)}" data-equal="${equal}"><td>${html(t.x)}</td><td>${html(t.y)}</td>
        <td>${html(Math.abs(t.x)*a)} ${equal ? "=" : Math.abs(t.x)*a < t.y*b ? "&lt;" : "&gt;"} ${html(t.y*b)}</td>
        <td>${t.selected ? "入选" : "未入选"}</td></tr>`;
    }).join("");
    return `<div class="threshold-proof">
      <b>合成边界对照 · ${plan.cases.length} 组</b>
      <p><code>|x| × ${html(a)} ${html(sign)} y × ${html(b)}</code> · 取等${plan.includes_equality ? "入选" : "未入选"}</p>
      <small>x 为${html(plan.fields[0])}，y 为${html(plan.fields[1])}，单位均为 ${html(plan.unit)}。</small>
      ${example ? `<p>x = ${html(example.x)} 时已入选，仍低于参照值 ${html(example.y)}。入选不能证明越限。</p>` : ""}
      <details><summary>查看输入、比较和结果</summary>
        <table aria-label="合成边界对照"><thead><tr><th>x</th><th>y</th><th>两侧取值</th><th>结果</th></tr></thead>
          <tbody>${rows}</tbody></table>
        <small>原始 Java、观测 Java 与恢复表达式的结果一致，跳转 @${html(plan.offset)} 已核对。仅覆盖表中样本。</small>
        <small>边界回执 ${html(plan.revision.slice(0,12))}</small>
      </details></div>`;
  }

  function decisionPanel(plan, flow) {
    if (!plan?.cases?.length) return "";
    const signs = {ge: "≥", gt: ">", le: "≤", lt: "<", eq: "=", ne: "≠"};
    const guards = plan.guards.map(g => {
      const label = g.transform === "value" ? (g.absolute ? "绝对值" : "原值")
        : g.transform === "empty" ? "为空标记" : "非空标记";
      const seen = plan.cases.filter(c => c.path.some(([pc]) => pc === g.offset)).length;
      const origin = g.fields?.length ? "涉及 " + g.fields.join("、") : "集合判空";
      const source = flow?.inputs?.[g.parameter]?.producers?.find(p => p.candidate === g.candidate && p.site === g.site);
      const expressions = source?.formulas?.map(f => f.formula).join("、");
      const relative = g.transform === "value" ? "" : (g.transform === "nonempty") === (g.comparison === "eq") ? "（集合为空）" : "（集合非空）";
      return `<li data-guard="${html(g.parameter)}"><b>参数 ${html(g.parameter)} · ${html(label)} ${html(signs[g.comparison])} ${html(g.constant)}${g.unit ? " " + html(g.unit) : relative}</b>
        <small>候选 #${html(g.candidate)} · ${html(origin)} · @${html(g.offset)}</small>
        <small>比较 ${seen} 组 · 短路跳过 ${plan.cases.length - seen} 组</small>
        ${expressions ? `<details class="decision-producer"><summary>查看参数 ${html(g.parameter)} 的来源公式</summary><code>${html(expressions)}</code></details>` : ""}</li>`;
    }).join("");
    const header = plan.guards.map((_,i) => `<th>参数 ${i}</th>`).join("");
    const paths = plan.paths.map(leaf => {
      const code = plan.codes[leaf.result];
      const steps = leaf.path.map(([pc, flag]) => `@${pc} ${flag ? "真" : "假"}`).join(" → ");
      const cases = plan.cases.filter(c => c.path.length === leaf.path.length &&
        c.path.every(([pc, flag],i) => pc === leaf.path[i][0] && flag === leaf.path[i][1]));
      const rows = cases.map(t => `<tr>${t.arguments.map(a => `<td>${html(a)}</td>`).join("")}</tr>`).join("");
      return `<details class="decision-path"><summary>${html(code)} · ${cases.length} 组 · ${html(steps)}</summary>
        <table aria-label="${html(code)} 合成实参"><thead><tr>${header}</tr></thead><tbody>${rows}</tbody></table></details>`;
    }).join("");
    const min = plan.guards.some(g => g.absolute && plan.cases.some(c => c.arguments[g.parameter] === -2147483648));
    return `<div class="decision-proof">
      <b>短路与阈值归属 · ${plan.cases.length} 组合成对照</b>
      <p>调用 @${html(plan.call)} 时已传入全部实参。前面的条件决定后续比较是否执行。标记 1 表示真，0 表示假。</p>
      <ol>${guards}</ol><b>按实际比较路径查看实参</b>
      ${new Set(plan.paths.map(p => p.result)).size < plan.paths.length ? "<small>相同返回码可以经过不同路径。展开查看传入值。</small>" : ""}${paths}
      ${min ? "<small>Java int 的最小值 −2147483648 取绝对值仍为原值。该样本只验证整数边界。</small>" : ""}
      <small>合成码仅用于核对返回路径。回执 ${html(plan.revision.slice(0,12))}</small></div>`;
  }

  function observationPanel(proof) {
    const records = proof?.observations;
    if (!records?.length) return "";
    const names = { baseline: "基线", sample: "历史样本", duplicate_id: "重复标识", hit: "命中", miss: "未命中",
      absent: "样本外参数", duplicates: "重复标识", empty: "空集", zero: "零值", quality_skip: "质量条件短路",
      invalid_value: "无效数值", replace: "同键覆盖", equal_negative: "负向临界值", below: "低于阈值",
      guard: "缺失保护", reverse: "反向", forward: "正向", endpoint: "区间端点", fallback: "回退",
      primary: "主值", invalid_primary: "主值无效", negative: "负值", no_heavy: "空集合", imbalance: "差值变化",
      no_backup: "主值可用" };
    const result = { number: "数值格式异常", index: "缺少列", null: "空引用", guard: "保护条件触发" };
    const verdict = x => x == null ? "仅观测" : x ? "一致" : "有差异";
    const method = key => key.split(":")[0].split("/").pop();
    const short = ref => html(ref.slice(0, 12));
    const caseLabel = c => names[c.case] || (c.case.startsWith("hit_") ? "样本内参数 " + c.case.slice(4) : c.case);
    const renderContrasts = row => {
      const tests = row.argument_contrasts;
      const flow = proof.argument_flow;
      if (!tests || !flow) return "";
      const renderPair = comparison => {
        const [a,b] = comparison.cases.map(i => row.cases[i]);
        return `<li><div>${html(caseLabel(a))} → ${html(caseLabel(b))}</div>
          <small>${a.reads.length} 次取数 → ${b.reads.length} 次取数</small>
          <code>${html(a.synthetic_result)} → ${html(b.synthetic_result)}</code>
          <small>${comparison.result_changed ? "返回码变化" : "返回码相同"}</small></li>`;
      };
      const controls = flow.inputs.map(input => {
        const comparisons = tests.single_changes.filter(x => x.parameter === input.parameter);
        if (!comparisons.length) return "";
        const changed = comparisons.filter(x => x.result_changed).length;
        return `<details data-contrast="${input.parameter}"><summary>仅参数 ${input.parameter} 不同 · ${changed}/${comparisons.length} 对返回码变化</summary>
          <ol>${comparisons.map(renderPair).join("")}</ol></details>`;
      }).join("");
      const same = tests.same_arguments;
      if (!controls && !same.length) return "";
      return `<div class="argument-contrasts"><b>判定实参对照 · 调用 @${flow.call}</b>
        <small>按实际传值配对。只比较本次合成运行中传入判定方法的参数。</small>
        ${controls}
        ${same.length ? `<details data-contrast="same"><summary>取数路径不同，实参相同 · ${same.length} 对</summary>
          <ol>${same.map(renderPair).join("")}</ol></details>` : ""}</div>`;
    };
    const renderCase = (c, display) => {
      const title = caseLabel(c);
      const outcome = result[c.outcome] || (c.result_rows != null ? "返回 " + c.result_rows + " 项" : "已返回");
      const params = c.params?.length ? "（" + c.params.join("，") + "）" : "";
      const calls = c.reads.map((r,i) => {
        const route = r.path.map(id => "#" + id).join(" → ");
        return `<li><span>${i+1}</span> <b>${html(r.key)}</b> · ${html(r.rows)} 行
          <small>${html(route)} · ${html(method(r.anchor))}</small></li>`;
      }).join("");
      const callbacks = c.callbacks.map(f =>
        `<li>${f.role === "filter" ? "筛选" : "提取"} @${html(f.offset)} · 调用 ${html(f.calls)} 次 · 返回 ${html(f.returns)} 次${f.calls ? " · " + verdict(f.verified) : ""}</li>`).join("");
      const argumentsSeen = c.arguments.map(a =>
        `<li>${html(method(a.method))} @${html(a.call)} · 参数 ${html(a.parameter)} · ${verdict(a.matched)}</li>`).join("");
      const branches = c.branches.map(b =>
        `<li>${html(method(b.method))} <b>@${html(b.offset)}</b> · ${verdict(b.verified)}
         <small>跳至 @${html(b.target)} 共 ${html(b.jumped)} 次 · 顺行至 @${html(b.next)} 共 ${html(b.fell_through)} 次</small></li>`).join("");
      const steps = (c.comparisons || []).map(t => {
        const functionSite = (proof.functions || []).find(x => x.consumer === t.offset && x.caller === t.method);
        const stage = {filter: "筛选", map: "映射"}[functionSite?.role] || "流处理";
        const label = {merge: "分组键、输入值与合并结果", fold: "逐行累计值", pipeline: stage + "阶段与回调创建位置"}[t.kind];
        if (!label) return "";
        return `<li data-step="${html(t.kind)}"><b>${html(label)}</b> · ${verdict(t.match)}
          <small>${html(method(t.method))} @${html(t.offset)} · 预计 ${html(t.expected_count)} 次 · 实际 ${html(t.observed_count)} 次</small></li>`;
      }).join("");
      const uses = c.operations.map(o =>
        `<li>${html(method(o.method))} @${html(o.offset)} · ${html(o.operation)} × ${html(o.count)}</li>`).join("");
      return `<details class="probe-case" data-case="${html(c.case)}">
        <summary>${html(title + params + " · " + outcome)} · ${c.status === "match" ? "一致" : "有差异"}</summary>
        <small>对照恢复逻辑 · 原始 Java ${verdict(c.original_matches)} · 观测 Java ${verdict(c.observed_matches)}
          · ${c.path_matches == null ? "路径未独立核对" : "可比路径" + verdict(c.path_matches)}</small>
        ${c.synthetic_result != null ? "<p>IR 结果 <code>" + html(display || c.synthetic_result || "空串") + "</code></p>" : ""}
        ${display ? "<details class='probe-bits'><summary>浮点位模式</summary><code>" + html(c.synthetic_result) + "</code></details>" : ""}
        ${c.operator_matches != null ? "<p>独立算子 · " + verdict(c.operator_matches) + "</p>" : ""}
        ${c.projection_matches != null ? '<p class="probe-projection">拼接前逐项核对 · ' + verdict(c.projection_matches) + '</p>' : ""}
        <ol class="probe-paths">${calls}</ol>
        ${callbacks || argumentsSeen ? "<ol class='probe-callbacks'>" + callbacks + argumentsSeen + "</ol>" : ""}
        ${steps ? "<ol class='probe-steps'>" + steps + "</ol>" : ""}
        <details class="probe-branches"><summary>分支与操作 · ${c.branches.length} 处跳转</summary>
          <ol>${branches}${uses}</ol></details></details>`;
    };
    const validated = records.filter(row => row.operator && records.every(other =>
      other.operator?.revision !== row.operator.revision ||
        (other.operator.archive === row.operator.archive && other.operator.candidate === row.operator.candidate &&
          other.cases.every(c => c.status === "match" && c.path_matches === true))));
    const preview = validated.find(row => row.operator.reuse?.loops)?.operator || validated[0]?.operator;
    const review = proof.operator_review;
    const reasons = {
      requires_other_units: "依赖其他单元提供的返回值。",
      unresolved_dispatch: "动态实现尚未确定。",
      unresolved_return: "返回逻辑仍有未恢复的步骤。",
      aggregation: "涉及聚合或归约，需要单独核实分组、量纲和缺值处理。",
      set_membership: "涉及集合筛选，需核实成员身份、去重及取数范围。",
      keyed_update: "按键写入状态，需核实质量条件和同键覆盖。",
      outside_selected_signature: "入参和返回值不符合本次单参数筛选范围。",
      formatting: "只发现显示格式拼接，缺少筛选条件。",
      missing_filter: "未发现由输入参数控制的筛选条件。",
      missing_fields: "条件列或返回列缺少同版字段依据。",
      eligible: "符合筛选和标识投影条件，尚无独立算子验证回执。"
    };
    const reuse = preview?.reuse, diff = reuse?.differences;
    const loops = reuse?.loops, controls = loops?.differences;
    const decision = review && !preview ? `<div class="query-read operator-decision" data-reason="${html(review.reason)}">
      <b>${records.some(row => row.predicate_examples) ? "数值比较已单独核对，集合处理待核" : "本次未提取算子"}</b><p>${records.some(row => row.operator) ? "归档、修订或运行结果有差异，暂缓展示。" : html(reasons[review.reason] || "未通过本次筛选和标识投影核验。")}</p></div>` : "";
    const sections = records.map(row => {
      const source = row.source, local = source.kind === "sqlite_snapshot";
      const sample = row.operator?.sample_reuse, prior = row.prior_comparison;
      const direct = row.operator?.backend_check;
      const limit = source.receipts?.[0]?.limit;
      const replay = direct && /^[0-9a-f]{64}$/.test(row.backend_check_sha256) &&
        Number.isInteger(limit) && limit >= 1 && limit <= 32 ? `<details class="selector-replay">
          <summary>复核这份直测摘要</summary>
          <p>在 AKG 仓库根目录运行。先核对下方两个发行包的 SHA-256，可用环境变量 BACKEND_RELEASE 指向已核准的目录。默认从本机服务源码构建。</p>
          <code class="selector-command">make probe-operator-local LIMIT=${limit} EXPECTED_CHECK=${html(row.backend_check_sha256)}</code>
          <small>目录服务包</small><code>${html(direct.wheels["epri-catalog-mcp"])}</code>
          <small>查询服务包</small><code>${html(direct.wheels["epri-query-mcp"])}</code>
          <p>命令在本机只读复跑。摘要包含来源、模块和各组计数，不含行标识。摘要相同也无法证明两次取回的每一行相同。</p>
        </details>` : "";
      const directNote = direct ? `<details class="selector-direct">
        <summary>Python 算子直测 · ${direct.matched_rows.length} 组与编码反查一致</summary>
        <p>目录与查询后端在本机读取线路和电压字典。Python 函数按千伏值筛选，对照按字典反查对应编码，再逐项核对标识和顺序。此步骤无网关或 MCP 通信。</p>
        <small>各组命中行数 · ${direct.matched_rows.map(html).join("、")} · 最后一组参数在样本外</small>
        <small>模块 ${short(direct.module_sha256)} · 验证 ${direct.accepted} 行${direct.all_sample_rows_checked ? "" : " · 另有跳过行"}${direct.source_truncated ? " · 主表已截断" : ""}</small>
        <p>两种算法共用同一份字典，未验证现场字典含义或应用分支。</p>
        ${replay}
      </details>` : "";
      const projection = row.projection_examples;
      const boundary = row.operator?.boundary;
      const rendering = projection && boundary ? `<details class="projection-boundary">
        <summary>算子边界 · 相同文本对应 ${projection.length} 份不同列表</summary>
        <p>算子按原顺序返回标识。应用再选择分隔符。下面三组合成输入都得到同一段显示文本，逐项核对能发现差别。</p>
        <table><thead><tr><th>拼接前的标识列表</th><th>项数</th><th>显示文本</th></tr></thead>
          <tbody>${projection.map(e => `<tr><td><code>${html(JSON.stringify(e.ids))}</code></td>
            <td>${e.ids.length}</td><td><code>${html(e.rendered)}</code></td></tr>`).join("")}</tbody></table>
        <p>逗号、冒号和分号各 ${boundary.variants.comma.rows.length} 组，拼接前的列表均一致。交换列表后检出 ${boundary.variants.colon.detected} 组差异。未知格式保留为未恢复。</p>
        <small>工具修订 ${short(row.operator.revision)} · 三份候选 ${["comma","colon","semicolon"].map(k => short(boundary.variants[k].candidate)).join("、")}</small>
      </details>` : "";
      const history = prior ? `<details class="previous-probe"><summary>另一次同源 MCP 对照 · 历史回执</summary>
        <small>旧回执 ${short(prior.revision)} · 接受 ${html(prior.accepted)} 行 · ${prior.backend_changed ? "后端代码版本有变化" : "后端代码版本相同"}</small>
        <small>当时的目录后端 ${short(prior.backends["epri-catalog-mcp"])} · 查询后端 ${short(prior.backends["epri-query-mcp"])}</small>
        ${prior.references.map((ref,i) => `<small>${i ? "字典" : "主表"} · 直接查询 ${short(ref)} · 网关对照 ${short(prior.paired_references[i])}</small>`).join("")}
        <p>此记录仅说明当时两路取样一致。本次直接取数没有调用网关工具。</p>
      </details>` : "";
      const transfer = sample ? `<div class="sample-callers">
        <b>同批输入 · ${sample.entries.reduce((a,b) => a+b,0)} 个合成入口和 1 个隔离算子</b>
        <p>原程序按行核对。另两组入口与算子使用本批替代标识和整数千伏值，输出顺序与重复项一致。</p>
        <small>各组命中行数 · ${sample.counts.map(html).join("、")} · 最后一组参数在样本外</small>
        <small>入口报告 ${sample.reports.map(short).join("、")} · 算子修订 ${short(sample.revision)}</small>
      </div>` : "";
      const note = local ? `<small>进程内只读后端 · ${source.accepted}/${source.receipts[0].rows} 行可用${source.receipts[0].truncated ? " · 截断样本" : ""}
        ${source.paired_contract ? " · 与同源 MCP 取样一致" : ""} · 版本 ${short(source.snapshot)}</small>
        <details class="probe-receipts"><summary>取样依据 · 历史副本</summary>
          <small>目录后端 ${short(source.backends["epri-catalog-mcp"])} · 查询后端 ${short(source.backends["epri-query-mcp"])}</small>
          ${source.receipts.map((r,i) => `<small>${i ? "字典" : "主表"} ${html(r.fields.join("、"))} · ${r.rows} 行 · 直接查询 ${short(r.reference)}
            ${source.paired_references ? " · 网关对照 " + short(source.paired_references[i]) : ""}</small>`).join("")}
          <p>各次查询使用本实例的预检编号。未验证跨查询事务一致性和业务日有效性。</p></details>` : "";
      return `<div class="query-read" data-runtime="${html(source.kind)}">
        <b>${local ? "SQLite 历史样本" : row.predicate_examples ? "完整入口的合成输入" : "合成输入"} · ${row.cases.length} 组</b>${note}
        ${history}${directNote}${transfer}${rendering}
        ${thresholdPanel(row.threshold_examples)}
        ${predicatePanel(row.predicate_examples, proof.catalog_review)}
        ${decisionPanel(row.decision_examples, proof.argument_flow)}
        ${renderContrasts(row)}
        ${row.cases.map(c => renderCase(c, row.grouped_results?.[c.case])).join("")}
        <small>观测记录 ${short(row.revision)} · 探针 ${short(row.observer)}</small></div>`;
    }).join("");
    return `<section class="query-panel observation-panel"><h4>运行轨迹 · 合成 Java 应用</h4>
      <p>仅展示本次运行。调用点和跳转位置对应原始字节码。未连接现场总线。</p>
      ${scopeLimit(proof)}
      ${decision}
      ${preview && review && reuse ? `<details class="query-read operator-preview"><summary>候选算子 · 仅隔离 MCP 验证</summary>
        <code>${html(preview.name)}</code><p>按整数 kV 筛选，返回有序标识并保留重复项。字典换算由输入方负责。</p>
        <small>条件列 ${html(review.roles.condition.field)} → 返回列 ${html(review.roles.projection.field)}
          · 算子 ${short(preview.operator)}</small>
        ${preview.code?.["selector_template.py"] ? `<p class="operator-template">独立模板已核对字段角色。条件编码 ${html(review.roles.condition.code)}，返回编码 ${html(review.roles.projection.code)}。</p>` : ""}
        <p class="operator-reuse">另一个合成应用有 ${reuse.selected} 个入口复用同一算子，${reuse.cases} 组输入均一致。两应用共用读取层。</p>
        <small>与原算子结果不同的组数 · 改比较条件 ${diff.comparison} · 换指标 ${diff.quantity}
          · 取备用标识 ${diff.projection} · 去重 ${diff.distinct}</small>
        ${loops ? `<details class="loop-reuse"><summary>普通循环 · ${html(loops.candidates.length)} 个入口复用 · 各 ${html(loops.cases)} 组一致</summary>
          <p>循环按输入顺序向新列表追加标识。交换比较两侧后，仍按同一字段和单位核对。三个合成应用共用读取层。</p>
          <small>与原算子结果不同的组数 · 改比较条件 ${html(controls.comparison)} · 换指标 ${html(controls.quantity)} · 取备用标识 ${html(controls.projection)}</small>
          <small>未恢复的三种写法也有差异 · 去重 ${html(controls.distinct)} · 提前结束 ${html(controls.break)} · 排序 ${html(controls.sort)}</small>
          <small>扫描包 ${short(loops.package)} · 报告 ${short(loops.report)} · 候选修订 ${loops.candidates.map(short).join("、")}</small>
        </details>` : ""}
        <small>${preview.validation.cases} 组合成对照 · 检出同值异路径 · 工具修订 ${short(preview.revision)} · 未发布</small></details>` : ""}
      ${sections}</section>`;
  }

  function statePanel(proof) {
    const state = proof?.state_decisions;
    if (!state) return "";
    const mapped = state.decisions.some(d => d.kind === "map");
    const flow = proof.argument_flow;
    const transform = {value: "直接传值", empty: "取空标记", nonempty: "取非空标记", expression: "按表达式转换"};
    const renderProducer = (p, direct) => {
      const text = p.formulas.map(f => f.formula).join("、") || "返回表达式待核实";
      return `<div class="arg-producer" data-direct="${direct}">
        <small>${direct ? "直接来源" : "间接来源"} · 候选 #${html(p.candidate)} · 调用点 #${html(p.site)}</small>
        <code>${html(text)}</code></div>`;
    };
    const args = state.arguments.map(a => {
      const input = flow?.call === a.call && flow.inputs.find(i => i.parameter === a.parameter);
      const producers = input && input.producers.map(p => renderProducer(p, true)
        + (p.upstream || []).map(u => renderProducer(u, false)).join("")
        + scopeLimit(proof.input_limits?.find(t => t.parameter === a.parameter && t.candidate === p.candidate))).join("");
      const source = a.sources.map(s => "候选 #" + s.candidate + " · 调用点 #" + s.site).join("、");
      return `<li data-parameter="${html(a.parameter)}"><span>参数 ${html(a.parameter)}</span> ${html(a.formula)}
        <small>${html(source || "未定位到其他单元的返回值")} → 调用 @${html(a.call)}</small>
        ${producers ? `<details class="argument-source"><summary>${html(transform[input.transform])} · 查看来源公式</summary>${producers}</details>` : ""}</li>`;
    }).join("");
    const reads = proof.pipeline?.kind === "set_sorted" ? proof.pipeline.reads.map(r =>
      `<li><span>${html(fieldRole[r.role])}</span> ${html(r.field)}[${html(r.column)}]${r.unit ? " · " + html(r.unit) : ""} · ${html(r.code)}</li>`
    ).join("") : "";
    const gaps = (proof.missing_links || []).map(link => `<div class="query-read input-gap">
      <b>尚无共同的对象标识</b>
      <p>参数 ${html(link.marker)} 只传递${html(link.contributors.join("、"))}集合的判空结果。参数 ${html(link.scalar)} 使用${html(link.objects.join("、"))}标量，未携带集合成员标识。</p>
      <small>共同参与判定无法证明标量归属于集合成员。相关字段为${html(link.fields.join("、"))}。</small>
    </div>`).join("");
    const tokens = state.decisions.map(d => {
      const labels = d.codes.map(t => {
        const label = t.label ?? (t.index == null ? "文本未导出" : "序号 " + t.index + " 待核");
        return `<li><span>@${html(t.offset)}</span> <b>${html(label)}</b></li>`;
      }).join("");
      return `<div class="query-read"><small>${html(d.method)}</small><ol class="decision-codes">${labels}</ol></div>`;
    }).join("");
    const note = state.complete ? "仅按本次合成码表核对文本，正式含义待核。" : "没有完整的同版码表，不能确认所有分支文本。";
    return `<section class="query-panel state-panel"><h4>${mapped ? "按键写入状态" : "分支判定与状态码"}</h4>
      ${mapped ? "<p>条件按顺序判断，同键后值覆盖前值，结果按键排序。</p>" : ""}
      ${args ? '<div class="query-read"><b>判定方法的实参</b><ol>' + args + "</ol></div>" : ""}
      ${gaps}
      ${reads ? '<div class="query-read"><b>合成输入列</b><ol>' + reads + "</ol></div>" : ""}
      ${tokens}<small>码表 ${html(state.book.slice(0, 12))} · ${html(note)}</small></section>`;
  }

  function functionPanel(proof, navigate = false) {
    if (!proof?.functions?.length && !proof?.ordered_candidate) return "";
    const roles = { filter: "筛选", map: "逐行映射", sum: "同键求和", min: "同键取最小值", max: "同键取最大值" };
    const gaps = { bootstrap: "引导方法不支持", target: "目标未核实", adapter: "参数适配未知", descriptor: "签名不支持" };
    const pipeline = proof.pipeline;
    const conversion = pipeline?.conversion;
    const fields = (pipeline?.reads || []).map(r =>
      `<li><span>${html(fieldRole[r.role])}</span> ${html(r.field)}[${r.column}]${r.unit ? " · " + html(r.unit) : ""} · ${html(r.code)}</li>`).join("");
    if (proof.ordered_candidate && pipeline?.kind === "append_rows") {
      const candidate = proof.ordered_candidate;
      const op = {eq: "=", ne: "≠", le: "≤", ge: "≥", gt: ">", lt: "<"}[candidate.definition.operation];
      return `<section class="query-panel ordered-candidate"><h4>普通循环 · 有序列表</h4>
        <div class="query-read"><b>${html(candidate.roles.condition.field)} ${html(op)} 参数 0 → 追加${html(candidate.roles.projection.field)}</b>
          <ol>${fields}</ol>
          <small>保留原顺序和重复项 · 追加 @${html(pipeline.offset)}</small>
          <small>逻辑标识 ${html(candidate.operator.slice(0,12))} · 候选修订 ${html(candidate.candidate.slice(0,12))}</small>
        </div><p>合成字段与静态表达式可对照。尚未授权或发布。</p></section>`;
    }
    const sites = proof.functions.map(f => {
      const name = roles[f.role] || gaps[f.gap] || "作用未核实";
      const consumed = f.status === "consumed";
      const used = consumed ? " → 使用 @" + f.consumer : f.status === "bound_only" ? " · 与返回值的联系待核" : "";
      const captured = f.captures?.length ? " · 捕获入口参数 " + f.captures.join("、") : "";
      const button = navigate && consumed && ["map", "filter"].includes(f.role)
        ? `<button type="button" class="text" data-studio="callback:${f.offset}">定位函数表达式</button>` : "";
      return `<details class="query-read function-link">
        <summary>${html(name)} @${f.offset}${html(used + captured)}</summary>
        ${f.target ? `<code>${html(f.target)}</code>` : ""}
        <small>常量池 #${f.pool} · 引导方法表 #${f.bootstrap}</small>${button}</details>`;
    }).join("");
    return `<section class="query-panel function-panel"><h4>动态函数与返回值</h4>
      ${fields ? `<div class="query-read"><b>合成字段核对</b><ol>${fields}</ol>
        ${conversion ? `<p>逐行除以 ${html(conversion.divisor)}，输出单位为 ${html(conversion.output || "待核")}</p>` : ""}
      </div>` : "<p>当前版本没有可核对的字段契约。</p>"}
      ${sites}<small>位置来自字节码。目标绑定不能证明运行时执行。</small></section>`;
  }

  function setPanel(proof) {
    if (!proof?.filter) return "";
    const conditions = proof.attributes.filter(a => a.role === "predicate");
    const scope = proof.result_scope;
    const roles = scope ? `<div class="set-sources">
      ${scope.filters.length ? `<p><b>筛选依据</b> ${html(scope.filters.join("、"))}</p>` : ""}
      <p><b>返回来源</b> ${html(scope.outputs.join("、"))}</p>
      ${scope.decision === "abstain" ? "<small>多路结果的业务含义待核，未采用业务名称。</small>" : ""}
    </div>` : "";
    return `<section class="query-panel set-panel"><h4>按入口实参还原筛选条件</h4>
      <p>${html(proof.filter)}</p>
      ${roles}
      <details class="query-read"><summary>辅助方法与入口参数对应</summary>
        ${conditions.map(a => `<p>${html(a.field)}[${a.column}] · 辅助参数 ${a.helper_parameter} ← 入口参数 ${a.parameter} · @${a.offset}</p>`).join("")}
        <small>参数从 0 计。字段名称和标识体系只按本版合成契约核对。</small>
      </details></section>`;
  }

  function queryPanel(query) {
    if (!query) return "";
    const symbols = { eq: "=", ne: "≠", le: "≤", lt: "<", gt: ">", ge: "≥" };
    const gaps = {
      no_value_path: "无法从返回值定位查询",
      nonconstant_query: "查询不是可核对的常量",
      unsupported_query: "查询结构超出支持范围",
      not_allowlisted: "数据源或字段未获准导出",
      bind_count: "占位符与入参数量不符",
      ambiguous_value: "查询值有多个来源",
      unknown_parameter: "占位符无法追溯到入口参数",
      query_cycle: "调用链出现环路",
      query_budget: "超出查询分析上限",
      query_depth: "调用层数超出上限",
      unmatched_table: "目录未收录该来源",
      ambiguous_table: "多个目录对象匹配该来源",
      missing_query_field: "目录字段不完整",
      no_bound_catalog: "缺少同一修订的目录证据",
      mismatched_catalog: "目录证据与查询路径不符",
    };
    const issue = key => key ? `<p class="query-gap">待核 · ${html(gaps[key] || key)}</p>` : "";
    const fields = row => (row.columns || []).map((col, i) =>
      `[${i}] ${html(row.fields?.[i] || col)}`).join("、");
    const predicates = row => (row.predicates || []).map(p =>
      `<li><span>?${p.bind}</span> ${html(p.field || p.column)} ${html(symbols[p.op])} ${p.parameter == null ? "来源待核" : "入口参数 " + p.parameter}</li>`).join("");
    const reads = query.reads.map(row =>
      `<article class="query-read">
        <b>${html(row.label || row.table || "查询来源待核")}</b>
        <small>调用点 ${html(row.path.map(s => "#" + s).join(" → "))} · @${row.offset}</small>
        ${row.columns ? `<p>选取列 · ${fields(row)}</p><ol>${predicates(row)}</ol>` : ""}
        ${issue(row.gap || row.label_gap)}
        <details><summary>核对来源</summary>
          <code>${html(row.method)}</code>
          ${row.table ? `<p>常量 @${row.literal} · ${html(row.table)}</p>
            <p>选取列 · ${html(row.columns.join("、"))}</p>
            <p>条件列 · ${html(row.predicates.map(p => "?" + p.bind + " " + p.column).join("、"))}</p>` : ""}
        </details></article>`
    ).join("");
    return `<section class="query-panel"><h4>取数条件与参数</h4>
      <p>入口参数和选取列从 0 计，?1 表示第一个占位符。各条件需同时成立。</p>
      ${reads}${query.gaps.map(issue).join("")}
      <small>导出策略 ${html(query.policy.slice(0, 12))} · 静态查询列序，返回格式和单位待核。</small></section>`;
  }

  const ZOOM_PRESETS = [0.5, 0.75, 1, 1.25, 1.5, 2];
  const ZOOM_STOPS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
  const MAX_VISIBLE_CHILDREN = 6;
  const MAX_VISIBLE_JUMPS = 5;

  let graph,
    selected = "",
    resize,
    inspectorOpen = true,
    outlineOpen = false,
    outlineToggled = false,
    outlineFilter = "",
    stageW = 900,
    stageH = 560,
    zoom = 1,
    pan = { x: 0, y: 0 },
    cameraReady = false,
    pendingFit = true,
    lastViewMode = "",
    lastEgoCenter = "",
    zoomMenuOpen = false,
    tooltipTimer = null,
    tooltipNodeId = "",
    layoutData = null,
    lineageAnchor = null,
    savedLineage = null,
    dragState = null,
    pressedPointer = null,
    pendingUnitClick = null,
    suppressClick = false,
    pinnedIds = [],
    recentTrail = [],
    forwardStack = [],
    searchDropdownOpen = false,
    returnContext = null,
    lastClickId = "",
    lastClickAt = 0;

  // Directory Mind Map client state (CAPSTONE TheBrain-aligned)
  let catalogExpanded = new Set(["root:akg", "hub:units", "hub:artifacts", "hub:models"]),
    catalogCollapsed = new Set(),
    catalogMoreFilter = "",
    catalogMoreParent = "",
    nodeLookup = new Map(),
    edgeList = [];

  const btn = (key, label, symbol, style = "kg-btn-compact") =>
    `<button type="button" class="${style}" data-graph="${key}">${icon(symbol)}<span>${label}</span></button>`;

  const blankFilters = () => ({
    column: "",
    role: "",
    module: "",
    group: "",
    namespace: "",
    origin: "",
    focus_pages: {},
    jar_page: 0,
    tool_page: 0,
    unit_page: 0,
    model_page: 0,
  });

  const initial = () => ({
    ...blankFilters(),
    mode: "lineage",
    scope: "all",
    group_by: "domain",
    focus: "",
    egoCenter: "",
    hops: 1,
    unitView: "auto",
    only_linked: false,
    query: "",
    results: 0,
  });

  const groupByLabels = { domain: "业务单元", jar: "JAR 制品", model: "数据模型" };

  let state = initial(),
    historyTrail = [],
    requestId = 0,
    timer,
    fromCatalog = "";

  async function fetchJson(route, body) {
    const res = await fetch(
      route,
      body === undefined
        ? {}
        : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
    );
    const data = await res.json();
    if (!res.ok) throw Error(data.message || data.error || "请求失败");
    return data;
  }

  function loadPinned() {
    try {
      const saved = JSON.parse(localStorage.getItem("akg.graph.pinned") || "[]");
      if (Array.isArray(saved)) pinnedIds = saved.slice(0, 8);
    } catch {
      pinnedIds = [];
    }
  }

  function savePinned() {
    try {
      localStorage.setItem("akg.graph.pinned", JSON.stringify(pinnedIds));
    } catch {
      // Ignore storage restrictions
    }
  }

  function saveReturnStorage(ctx) {
    try {
      if (ctx) sessionStorage.setItem("akg.graph.return", JSON.stringify(ctx));
      else sessionStorage.removeItem("akg.graph.return");
    } catch {
      // Ignore storage errors
    }
  }

  function loadReturnStorage() {
    if (returnContext) return returnContext;
    try {
      const raw = sessionStorage.getItem("akg.graph.return");
      if (raw) returnContext = JSON.parse(raw);
    } catch {
      returnContext = null;
    }
    return returnContext;
  }

  function captureReturnContext(originLabel = "") {
    const modeLabel = viewModes[activeMode()] || "四列血缘";
    returnContext = {
      state: { ...state },
      selected,
      zoom,
      pan: { ...pan },
      inspectorOpen,
      outlineOpen,
      catalogExpanded: [...catalogExpanded],
      catalogCollapsed: [...catalogCollapsed],
      originLabel: originLabel || modeLabel,
    };
    saveReturnStorage(returnContext);
    return returnContext;
  }

  function getReturnContext() {
    return loadReturnStorage();
  }

  function returnToGraph() {
    const ctx = loadReturnStorage();
    if (!ctx) {
      location.hash = "#graph";
      return;
    }
    state = { ...initial(), ...(ctx.state || {}) };
    selected = ctx.selected || state.focus || "";
    zoom = Number.isFinite(ctx.zoom) ? ctx.zoom : 1;
    pan = ctx.pan && Number.isFinite(ctx.pan.x) ? { ...ctx.pan } : { x: 0, y: 0 };
    inspectorOpen = ctx.inspectorOpen !== false;
    outlineOpen = Boolean(ctx.outlineOpen);
    catalogExpanded = new Set(ctx.catalogExpanded || ["root:akg", "hub:units", "hub:artifacts", "hub:models"]);
    catalogCollapsed = new Set(ctx.catalogCollapsed || []);
    pendingFit = false;
    cameraReady = true;
    lastViewMode = activeMode();
    lastEgoCenter = state.egoCenter || "";
    returnContext = null;
    saveReturnStorage(null);

    const qs = new URLSearchParams();
    if (state.scope && state.scope !== "all") qs.set("scope", state.scope);
    if (state.mode && state.mode !== "lineage") qs.set("mode", state.mode);
    if (state.focus) qs.set("focus", state.focus);
    if (state.mode === "ego" && state.egoCenter) qs.set("ego", state.egoCenter);
    if (state.hops === 2) qs.set("hops", "2");
    if (state.only_linked) qs.set("linked", "1");
    location.hash = qs.toString() ? `#graph?${qs.toString()}` : "#graph";
  }

  function activeMode() {
    return Object.hasOwn(viewModes, state.mode) ? state.mode : "lineage";
  }

  function render() {
    loadPinned();
    return `<section class="kg-root ${inspectorOpen ? "" : "is-inspector-closed"} ${outlineOpen ? "is-outline-open" : ""}" id="kg-root" aria-label="业务知识图谱">
      <div class="kg-topbar">
        <div class="kg-nav-left">
          <button type="button" class="kg-icon-btn ${outlineOpen ? "is-active" : ""}" id="outline-toggle" data-graph="toggle-outline" aria-pressed="${outlineOpen}" title="切换导航大纲" aria-label="切换导航大纲">${icon("list")}</button>
          <div class="kg-history-group">
            <button type="button" class="kg-icon-btn" id="kg-back" data-graph="nav:back" title="后退" aria-label="后退" disabled>${icon("chevron-left")}</button>
            <button type="button" class="kg-icon-btn" id="kg-fwd" data-graph="nav:fwd" title="前进" aria-label="前进" disabled>${icon("arrow")}</button>
          </div>
          <div class="kg-breadcrumbs" id="kg-breadcrumbs"></div>
        </div>
        <div class="kg-tools">
          <div class="kg-search-wrap" id="kg-search-wrap">
            <span class="kg-search-icon">${icon("search")}</span>
            <input type="text" class="kg-search" id="find-node" maxlength="256" autocomplete="off" aria-label="搜索图谱节点、路径或字段" placeholder="搜索节点、JAR、表或字段…" />
            <button type="button" class="kg-search-clear" id="kg-search-clear" data-graph="clear" title="清空搜索" aria-label="清空搜索" hidden>${icon("close")}</button>
            <div class="kg-search-dropdown" id="graph-results" hidden></div>
          </div>
          <div class="kg-zoom-group" id="kg-zoom-wrap" aria-label="画布缩放控制">
            <button type="button" class="kg-icon-btn kg-zoom-step" data-graph="zoom:out" title="缩小 (-)" aria-label="缩小画布">${icon("minus")}</button>
            <button type="button" class="kg-zoom-trigger" id="kg-zoom-label" data-graph="zoom:menu" aria-haspopup="menu" aria-expanded="false" title="选择缩放比例"><span class="kg-zoom-val">100%</span><span class="kg-zoom-caret" aria-hidden="true">▾</span></button>
            <button type="button" class="kg-icon-btn kg-zoom-step" data-graph="zoom:in" title="放大 (+)" aria-label="放大画布">${icon("plus")}</button>
            <button type="button" class="kg-zoom-reset is-active" id="kg-zoom-100" data-graph="zoom:1" aria-pressed="true" title="直接缩放至 100% (1)" aria-label="直接缩放至 100%">100%</button>
            <button type="button" class="kg-icon-btn" data-graph="fit" title="适应画布 (0)" aria-label="适应画布并居中">${icon("full")}</button>
            <div class="kg-zoom-menu" id="kg-zoom-menu" role="menu" aria-label="定量缩放预设" hidden>${ZOOM_PRESETS.map(
              (v) =>
                `<button type="button" role="menuitemradio" aria-checked="${v === 1 ? "true" : "false"}" class="kg-zoom-option ${v === 1 ? "is-active" : ""}" data-graph="zoom:${v}"><span>${Math.round(v * 100)}%</span>${v === 1 ? "<kbd>1</kbd>" : ""}</button>`,
            ).join("")}<div class="kg-zoom-menu-sep" role="separator"></div><button type="button" role="menuitem" class="kg-zoom-option" data-graph="fit"><span>适应画布</span><kbd>0</kbd></button></div>
          </div>
          ${btn("import", "导入候选", "upload")}
          ${btn("new", "新建单元", "plus", "kg-btn-compact is-primary")}
          <button type="button" class="kg-icon-btn ${inspectorOpen ? "is-active" : ""}" id="inspector-toggle" data-graph="toggle-inspector" aria-pressed="${inspectorOpen}" title="切换检视器" aria-label="切换检视器">
            ${icon("split")}
          </button>
        </div>
      </div>

      <div class="kg-subbar">
        <div class="kg-lens-wrap">
          <div class="kg-lens-group" id="mode-switch" role="group" aria-label="图谱视角模式">${Object.entries(viewModes)
            .map(
              ([key, label]) =>
                `<button type="button" class="kg-lens-btn" data-graph="mode:${key}" aria-pressed="${key === activeMode()}">${label}</button>`,
            )
            .join("")}</div>
          <div class="kg-lens-group" role="group" aria-label="知识范围筛选">${Object.entries(scopes)
            .map(
              ([key, label]) =>
                `<button type="button" class="kg-lens-btn" data-graph="scope:${key}" aria-pressed="${key === state.scope}">${label}</button>`,
            )
            .join("")}</div>
        </div>
        <div class="kg-subtools">
          <div id="mode-subcontrols"></div>
          <div id="model-filter"></div>
          ${operatorReviewButton()}
          <span class="kg-stats-summary" id="graph-count">读取中…</span>
        </div>
      </div>

      <div class="kg-trail-bar" id="kg-trail-bar" hidden></div>

      <div class="kg-body">
        <aside id="kg-outline" class="kg-outline" aria-label="图谱导航大纲" ${outlineOpen ? "" : "hidden"}>
          <div class="kg-outline-head">
            <div class="kg-outline-tabs" id="kg-outline-tabs" role="tablist" aria-label="大纲分组维度">${Object.entries(groupByLabels)
              .map(
                ([k, label]) =>
                  `<button type="button" role="tab" class="kg-outline-tab" data-graph="groupby:${k}" aria-selected="${k === state.group_by}">${label}</button>`,
              )
              .join("")}</div>
            <button type="button" class="kg-icon-btn" data-graph="toggle-outline" title="收起大纲" aria-label="收起大纲">${icon("close")}</button>
          </div>
          <div class="kg-outline-search">
            <span class="kg-search-icon">${icon("search")}</span>
            <input type="text" id="outline-filter" maxlength="64" autocomplete="off" aria-label="筛选大纲节点" placeholder="筛选单元、JAR、模块或模型…" />
          </div>
          <div class="kg-outline-body" id="kg-outline-body"></div>
        </aside>
        <div class="kg-stage" id="topology" role="region" aria-label="业务知识图谱矢量画布">
          <div class="kg-overlay-stack">
            <div class="kg-legend" aria-hidden="true">
              <span class="kg-legend-item"><i class="kg-legend-line"></i>显式关联</span>
              <span class="kg-legend-item"><i class="kg-legend-line is-model"></i>模型映射</span>
              <span class="kg-legend-item"><i class="kg-legend-line is-candidate"></i>待核候选</span>
            </div>
            <div class="kg-ego-pill" id="kg-ego-pill" hidden></div>
          </div>
          <div class="kg-tooltip" id="kg-tooltip" aria-hidden="true"></div>
          <svg id="kg-svg" viewBox="0 0 900 560" aria-label="业务知识图谱关系画布"></svg>
        </div>
        <aside id="inspect" class="kg-inspector" aria-live="polite"></aside>
      </div>
    </section>`;
  }

  function catalog() {
    const descriptions = {
      jar: "按制品文件名与模块定位静态调用路径。",
      tool: "目录列出计算候选、静态调用与本地契约。打开蒸馏结果，按工具修订核对独立算子。",
      unit: "查看单元定义、来源形态、Logic IR 规约与取证状态。",
      model: "按数据模型或字段反查输入输出、引用单元与候选来源。",
    };
    const action =
      page === "unit"
        ? `<button type="button" class="btn primary" data-graph="new">${icon("plus")}新建业务单元</button>`
        : page === "jar" || page === "tool"
          ? `<button type="button" class="btn primary" data-graph="import">${icon("upload")}导入静态调用候选</button>`
          : "";
    return (
      title(columns[page][1], descriptions[page], page === "tool" ? operatorReviewButton() + action : action) +
      `<div class="catalog-bar"><div class="segmented" role="navigation" aria-label="资产分类">${catalogOrder
        .map(
          (k) =>
            `<a href="#${k}" ${page === k ? 'aria-current="page"' : ""}>${icon(columns[k][0])}${columns[k][1]}</a>`,
        )
        .join("")}</div></div>
      <div class="catalog-stage">
        <section id="catalog" class="panel">
          <div class="tools">
            <h2 id="found">正在读取…</h2>
            <label class="field">${icon("search")}<input type="search" id="find-node" maxlength="256" aria-label="筛选目录" placeholder="按名称、路径或字段筛选"></label>
          </div>
          <div id="catalog-list"></div>
          <div id="catalog-pages"></div>
        </section>
        <aside id="inspect" class="kg-inspector" aria-live="polite"></aside>
      </div>`
    );
  }

  function pager(key, part) {
    if (!part || part.pages <= 1) return "";
    return `<span class="graph-pager">
      <button type="button" data-graph="prev:${key}" ${part.page === 0 ? "disabled" : ""} aria-label="上一组">‹</button>
      <label><input aria-label="跳转组号" data-jump="${key}" type="number" min="1" max="${part.pages}" value="${part.page + 1}"> / ${part.pages}</label>
      <button type="button" data-graph="next:${key}" ${part.page + 1 === part.pages ? "disabled" : ""} aria-label="下一组">›</button></span>`;
  }

  function catalogAncestors(nodeId) {
    const tree = graph?.catalog_tree;
    if (!tree || !nodeId) return [];
    const parentOf = new Map();
    for (const [pid, cids] of Object.entries(tree.children || {})) {
      for (const cid of cids) {
        if (!parentOf.has(cid)) parentOf.set(cid, pid);
      }
    }
    const chain = [];
    const seen = new Set();
    let cur = nodeId;
    while (cur && !seen.has(cur)) {
      seen.add(cur);
      const n = tree.nodes[cur];
      if (n) chain.unshift(n);
      cur = parentOf.get(cur);
    }
    return chain;
  }

  function syncUrlAndCrumb() {
    if (page !== "graph" || !graph) return;
    const m = activeMode();
    const qs = new URLSearchParams();
    if (state.scope && state.scope !== "all") qs.set("scope", state.scope);
    if (m !== "lineage") qs.set("mode", m);
    if (state.group_by && state.group_by !== "domain") qs.set("gb", state.group_by);
    if (state.focus) qs.set("focus", state.focus);
    if (m === "ego" && state.egoCenter) qs.set("ego", state.egoCenter);
    if (m === "ego" && graph?.center?.kind === "unit") qs.set("unit_view", graph.unit_view || "auto");
    if (m === "ego" && state.hops === 2) qs.set("hops", "2");
    if (m === "lineage" && state.only_linked) qs.set("linked", "1");
    if (state.module) qs.set("mod", state.module);
    if (state.group) qs.set("grp", state.group);
    if (state.origin) qs.set("orig", state.origin);
    if (state.column) qs.set("column", state.column);
    if (state.role) qs.set("role", state.role);
    const nextHash = qs.toString() ? `#graph?${qs.toString()}` : "#graph";
    if (location.hash !== nextHash) history.replaceState(null, "", nextHash);

    const activeNode = nodeLookup.get(selected) || graph.center;
    if (activeNode) {
      setCrumb([
        { label: "工作台" },
        { label: "业务知识图谱", href: "#graph" },
        { label: `${viewModes[m]} · ${activeNode.label}`, current: true },
      ]);
    }
  }

  function resultsList() {
    const part = graph.matches;
    if (page !== "graph") {
      const entries = part.items
        .map((n) => {
          const info =
            n.kind === "unit"
              ? `${n.code} · ${originLabels[n.origin] || "业务单元"} · ${n.version}`
              : n.kind === "jar"
                ? `${n.module_count ?? 0} 模块 · ${n.tool_count || 0} 关联项`
                : n.code;
          return `<button type="button" data-vertex="${n.id}" class="directory-item" aria-pressed="${n.id === selected}">${icon(columns[n.kind][0])}<span><strong>${html(n.label)}</strong><code>${html(info)}</code></span><span>${html(columns[n.kind][1])}</span>${icon("arrow")}</button>`;
        })
        .join("");
      $("#found").textContent = `共 ${part.total} 项`;
      $("#catalog-list").innerHTML = entries || '<p class="empty">没有匹配项</p>';
      $("#catalog-pages").innerHTML = pager("results", part);
      return;
    }

    const box = $("#graph-results");
    if (!box) return;
    if (!state.query || !searchDropdownOpen) {
      box.hidden = true;
      box.innerHTML = "";
      return;
    }
    const items = part.items
      .map((n) => {
        const sub = n.kind === "jar" ? n.path || `${n.module_count ?? 0} 模块` : n.code || "";
        return `<button type="button" class="kg-search-item" data-vertex="${n.id}">
          <span class="kg-search-item-text"><strong>${html(n.label)}</strong><small>${html(sub)}</small></span>
          <span class="kg-search-tag is-${n.kind}">${html(columns[n.kind][1])}</span>
        </button>`;
      })
      .join("");
    box.hidden = false;
    box.innerHTML = `<div class="kg-search-head"><span>匹配 ${part.total} 项</span>${pager("results", part)}</div>
      ${items || '<p class="empty">没有找到匹配的节点或字段</p>'}`;
  }

  function onNavigate(pageName, params = new URLSearchParams()) {
    resize?.disconnect();
    resize = null;
    clearTimeout(timer);
    cancelUnitClick();
    releasePointer();
    hideTooltip();
    searchDropdownOpen = false;
    zoomMenuOpen = false;

    if (pageName === "graph" && returnContext && !params.toString()) {
      // Returned via #graph without explicit params -> keep last snapshot cleanly if explicitly triggered
      returnContext = null;
      saveReturnStorage(null);
    }

    if (pageName === "graph") {
      fromCatalog = "";
      const m = params.get("mode");
      state = {
        ...blankFilters(),
        mode: Object.hasOwn(viewModes, m) ? m : m === "focus" ? "ego" : m === "cluster" ? "catalog" : state.mode || "lineage",
        scope: Object.hasOwn(scopes, params.get("scope")) ? params.get("scope") : state.scope || "all",
        group_by: Object.hasOwn(groupByLabels, params.get("gb")) ? params.get("gb") : state.group_by || "domain",
        focus: params.get("focus") || state.focus || "",
        egoCenter: params.get("ego") || state.egoCenter || "",
        unitView: ["resources", "values", "combined", "center"].includes(params.get("unit_view")) ? params.get("unit_view") : "auto",
        hops: params.get("hops") === "2" ? 2 : state.hops || 1,
        only_linked: params.get("linked") === "1" || state.only_linked,
        module: params.get("mod") || "",
        group: params.get("grp") || "",
        origin: params.get("orig") || "",
        column: params.get("column") || "",
        role: params.get("role") || "",
        query: "",
        results: 0,
      };
      if (!outlineToggled) outlineOpen = false;
      lastViewMode = activeMode();
      lastEgoCenter = state.egoCenter;
    } else if (catalogOrder.includes(pageName)) {
      fromCatalog = pageName;
      state = { ...blankFilters(), mode: "lineage", scope: "all", group_by: "domain", focus: "", egoCenter: "", hops: 1, only_linked: false, query: "", results: 0 };
    } else {
      return;
    }

    if ($("#find-node")) $("#find-node").value = state.query;
    if ($("#kg-search-clear")) $("#kg-search-clear").hidden = !state.query;
    if ($("#outline-filter")) $("#outline-filter").value = outlineFilter;

    $("#find-node").oninput = (e) => {
      state = { ...state, ...blankFilters(), query: e.target.value.trim(), results: 0 };
      if ($("#kg-search-clear")) $("#kg-search-clear").hidden = !state.query;
      searchDropdownOpen = Boolean(state.query);
      clearTimeout(timer);
      cancelUnitClick();
      requestId++;
      timer = setTimeout(loadView, 160);
    };

    if (pageName === "graph") {
      const stage = $("#topology");
      const updateStageSize = () => {
        if (!stage?.isConnected) return;
        const rect = stage.getBoundingClientRect();
        if (rect.width > 80 && rect.height > 80) {
          stageW = rect.width;
          stageH = rect.height;
          const svg = $("#kg-svg");
          if (svg) svg.setAttribute("viewBox", `0 0 ${stageW.toFixed(1)} ${stageH.toFixed(1)}`);
          if (layoutData) {
            if (!cameraReady || pendingFit) {
              cameraReady = true;
              pendingFit = false;
              fitCamera(false);
            } else {
              applyCameraTransform(false);
            }
          }
        }
      };
      resize = new ResizeObserver(updateStageSize);
      resize.observe(stage);
      requestAnimationFrame(updateStageSize);
      bindCanvasEvents();
    }
    loadView({ fit: pageName === "graph" && params.has("ego"), showOperators: params.get("operators") === "1" });
  }

  function buildViewPayload() {
    if (page !== "graph") {
      return {
        kind: page,
        query: state.query,
        focus: state.focus,
        results: state.results,
        mode: "focus",
        scope: "all",
      };
    }
    const m = activeMode();
    return {
      mode: state.query ? "lineage" : m,
      scope: state.scope,
      group_by: state.group_by,
      focus: m === "ego" ? state.egoCenter || state.focus : state.focus,
      query: state.query,
      results: state.results,
      hops: state.hops,
      unit_view: state.unitView || "auto",
      only_linked: state.only_linked,
      focus_pages: state.focus_pages,
      jar_page: state.jar_page,
      tool_page: state.tool_page,
      unit_page: state.unit_page,
      model_page: state.model_page,
      group: state.group,
      module: state.module,
      namespace: state.namespace,
      origin: state.origin,
      column: state.column,
      role: state.role,
    };
  }

  async function loadView(options = {}) {
    clearTimeout(timer);
    cancelUnitClick();
    const id = ++requestId;
    const el = page === "graph" ? $("#topology") : $("#catalog-list");
    el?.setAttribute("aria-busy", "true");
    try {
      const next = await fetchJson("/api/graph/view", buildViewPayload());
      if (id !== requestId) return;
      graph = next;
      lineageAnchor = options.lineageAnchor || null;
      if (graph.mode === "lineage" && graph.columns) {
        for (const [kind, col] of Object.entries(graph.columns)) state[kind + "_page"] = col.page;
      }
      nodeLookup = new Map();
      const catNodes = graph.catalog_tree?.nodes || {};
      for (const [nid, nObj] of Object.entries(catNodes)) nodeLookup.set(nid, nObj);
      for (const n of graph.nodes || []) nodeLookup.set(n.id, n);
      if (graph.center) nodeLookup.set(graph.center.id, graph.center);
      edgeList = graph.edges || [];

      if (page === "graph") {
        if (options.fit) {
          pendingFit = true;
        }
        const m = activeMode();
        if (m === "ego" && !state.egoCenter && graph.center) {
          state.egoCenter = graph.center.id;
          lastEgoCenter = state.egoCenter;
        }
        if (options.preserveSelected && selected && nodeLookup.has(selected)) {
          // Keep current selection when switching hops or only_linked
        } else {
          selected = options.selectId && nodeLookup.has(options.selectId) ? options.selectId : graph.center?.id || selected || "";
        }
        if (m === "catalog" && selected) ensureCatalogPathExpanded(selected);
      } else {
        selected = graph.center?.id || "";
      }

      if (selected && nodeLookup.has(selected) && !selected.startsWith("hub:") && !selected.startsWith("grp:") && !selected.startsWith("mod:") && !selected.startsWith("ns:") && selected !== "root:akg") {
        recentTrail = [selected, ...recentTrail.filter((x) => x !== selected)].slice(0, 6);
      }
      draw(options);
      if (options.showOperators && $("#kg-operator-count")) openOperators();
    } catch (e) {
      if (id !== requestId) return;
      notify(e.message, "error");
    } finally {
      if (id === requestId) el?.removeAttribute("aria-busy");
    }
  }

  function ensureCatalogPathExpanded(nodeId) {
    const chain = catalogAncestors(nodeId);
    for (const anc of chain) {
      if (anc.id !== nodeId) {
        catalogExpanded.add(anc.id);
        catalogCollapsed.delete(anc.id);
      }
    }
  }

  function pushTrail(targetId, nextMode = null) {
    historyTrail.push({
      mode: activeMode(),
      focus: state.focus,
      egoCenter: state.egoCenter,
      selected,
    });
    if (historyTrail.length > 24) historyTrail.shift();
    forwardStack = [];
    if (nextMode && Object.hasOwn(viewModes, nextMode)) state.mode = nextMode;
    if (activeMode() === "ego") {
      state.egoCenter = targetId;
    }
    state.focus = targetId;
  }

  function unitUnitsLen(text) {
    let u = 0;
    for (const ch of String(text || "")) u += ch.charCodeAt(0) > 127 ? 1.85 : 1;
    return u;
  }

  function truncateLabel(text, maxUnits = 24) {
    const str = String(text || "");
    if (unitUnitsLen(str) <= maxUnits) return str;
    let out = "";
    let u = 0;
    for (const ch of str) {
      const w = ch.charCodeAt(0) > 127 ? 1.85 : 1;
      if (u + w + 1.2 > maxUnits) return out + "…";
      out += ch;
      u += w;
    }
    return str;
  }

  function nodeSubtitleAndChip(n) {
    if (!n) return { sub: "", chip: "" };
    if (n.kind === "root") return { sub: n.code || "SGAI", chip: "知识根目录" };
    if (n.kind === "hub") return { sub: n.code || "", chip: "一级维度" };
    if (n.kind === "group") return { sub: n.code || "", chip: "人工分组" };
    if (n.kind === "module") return { sub: n.code || "", chip: "Java 模块" };
    if (n.kind === "namespace") return { sub: n.code || "", chip: "模型域" };
    if (n.kind === "overflow") return { sub: "点击在检视器筛选全部", chip: "展开更多" };
    if (n.kind === "jar") {
      const mCount = n.module_count ?? 0;
      const tCount = n.tool_count || 0;
      return {
        sub: `${mCount} 模块 · ${tCount} 项`,
        chip: n.path_source === "explicit" ? "制品路径" : "制品包",
      };
    }
    if (n.kind === "tool") {
      if (n.operator_kind === "calculation") return { sub: n.code, chip: "计算候选" };
      if (n.operator_kind === "access") return { sub: n.module || n.code, chip: "总线取数" };
      const mod = n.module ? ` · ${truncateLabel(n.module, 18)}` : "";
      return { sub: `${n.code || ""}${mod}`, chip: n.contract ? "本地契约" : "静态候选" };
    }
    if (n.kind === "unit") {
      const idx = n.scan_index ?? n.derived?.candidate;
      if (idx != null) {
        const method = (n.scan_entry || n.derived?.entry || "").split(":")[0].split("/").pop();
        return { sub: `#${idx} · ${method}`, chip: n.discovery_grade || n.derived?.discovery_review?.grade || "待审" };
      }
      const orig = originLabels[n.origin] || scopes[n.scope] || "单元";
      const grp = n.group_source === "explicit" ? ` · ${truncateLabel(n.group, 14)}` : "";
      return { sub: `${n.code || ""}${grp}`, chip: n.scope === "fixture" ? "合成示例" : orig };
    }
    if (n.catalog_ref) return { sub: (n.catalog_fields || []).join("、") || n.namespace, chip: "目录候选" };
    return {
      sub: `${n.namespace || "默认域"} · ${n.candidate ? "候选表" : "逻辑模型"}`,
      chip: n.candidate ? "待核" : "映射",
    };
  }

  function entityVisualTokens(n, isSel, isCenter = false) {
    const kind = n.kind;
    if (kind === "root") {
      return {
        bg: "#163830",
        bd: isSel ? "#6ad7c3" : "#2f5f53",
        bar: "#6ad7c3",
        iconBg: "#214b41",
        iconInk: "#8be5d4",
        chipBg: "rgba(255,255,255,0.12)",
        chipInk: "#fffef9",
        textColor: "#fffef9",
        subColor: "#b8dad0",
        ring: "rgba(106, 215, 195, 0.25)",
        sw: isSel ? 2.2 : 1.3,
        rx: 12,
      };
    }
    if (kind === "overflow") {
      return {
        bg: "#f3f1e9",
        bd: isSel ? "#2c4e7e" : "#b5ad96",
        bar: "#9a712e",
        iconBg: "#ebe6d8",
        iconInk: "#7d5b20",
        chipBg: "#eae4d3",
        chipInk: "#6d4e1a",
        ring: "rgba(154, 113, 46, 0.14)",
        sw: 1.3,
        rx: 12,
        dashed: true,
      };
    }
    const palette = {
      jar: { bg: "#fffef9", bd: "#b8c7d4", bar: "#2e4b66", iconBg: "#eaf0f5", iconInk: "#2e4b66", chipBg: "#edf2f7", chipInk: "#2e4b66", ring: "rgba(46,75,102,0.16)" },
      tool: { bg: "#fffef9", bd: "#c9c0df", bar: "#5d488a", iconBg: "#f1eef8", iconInk: "#5d488a", chipBg: "#efeaf7", chipInk: "#5d488a", ring: "rgba(93,72,138,0.16)" },
      unit: { bg: "#fffef9", bd: "#b4c5dc", bar: "#2c4e7e", iconBg: "#eaf0f7", iconInk: "#2c4e7e", chipBg: "#e8eff8", chipInk: "#2c4e7e", ring: "rgba(44,78,126,0.22)" },
      model: { bg: "#fffef9", bd: "#b6cfbf", bar: "#245b47", iconBg: "#eaf1ec", iconInk: "#245b47", chipBg: "#e7f1ea", chipInk: "#245b47", ring: "rgba(36,91,71,0.18)" },
      hub: { bg: "#f8f9f5", bd: "#bfc9be", bar: "#355e50", iconBg: "#ebf2ed", iconInk: "#245b47", chipBg: "#e8f0eb", chipInk: "#245b47", ring: "rgba(36,91,71,0.14)" },
      group: { bg: "#f9faf8", bd: "#c3cede", bar: "#2c4e7e", iconBg: "#edf2f8", iconInk: "#2c4e7e", chipBg: "#eaf0f7", chipInk: "#2c4e7e", ring: "rgba(44,78,126,0.14)" },
      module: { bg: "#f8fafb", bd: "#c0cdd8", bar: "#2e4b66", iconBg: "#edf2f6", iconInk: "#2e4b66", chipBg: "#e9eff4", chipInk: "#2e4b66", ring: "rgba(46,75,102,0.14)" },
      namespace: { bg: "#f7faf8", bd: "#bdd1c4", bar: "#245b47", iconBg: "#ebf3ed", iconInk: "#245b47", chipBg: "#e7f1ea", chipInk: "#245b47", ring: "rgba(36,91,71,0.14)" },
    };
    const t = palette[kind] || palette.unit;
    const isCand = n.candidate;
    const isAuthored = kind === "unit" && n.origin === "authored";
    return {
      bg: isCand ? "#fcfaf4" : t.bg,
      bd: isSel || isCenter ? t.bar : isCand ? "#c4a86e" : t.bd,
      bar: isCenter ? "#1f6b54" : isCand ? "#9a712e" : isAuthored ? "#245b47" : t.bar,
      iconBg: isCand ? "#f5efe2" : t.iconBg,
      iconInk: isCand ? "#8a6220" : t.iconInk,
      chipBg: isCand ? "#f3ebd9" : isAuthored ? "#e7f2eb" : t.chipBg,
      chipInk: isCand ? "#7d5918" : isAuthored ? "#1f5a42" : t.chipInk,
      ring: isCenter ? "rgba(31, 107, 84, 0.22)" : t.ring,
      sw: isSel || isCenter ? 2.2 : 1.25,
      rx: 10,
      dashed: Boolean(isCand),
    };
  }

  // JAR and unit dependencies share the same distance palette.
  function lineageUnitStyle(level, selected) {
    if (selected) return {
      bg: "#edf4fa", bd: "#88a6c1", bar: "#7395b5", ring: "none",
      iconBg: "#e0ebf5", iconInk: "#456683", chipBg: "#e0ebf5", chipInk: "#456683",
      textColor: "#263f57", subColor: "#50657a", sw: 1.5, rx: 10,
    };
    const loop = level.upstream && level.downstream;
    const depth = Math.min(level.upstream ?? Infinity, level.downstream ?? Infinity);
    const colors = loop
      ? ["#fbf8f2", "#ded5c6", "#bea989", "#f5eee3", "#756044"]
      : level.upstream
        ? ["#f9f8fc", "#d8d3e3", "#b1a6c8", "#efedf6", "#675b80"]
        : ["#f5faf7", "#cbded5", "#95b8a9", "#e7f2ec", "#406a59"];
    const [bg, bd, bar, iconBg, iconInk] = colors;
    return {
      bg, bd, bar, iconBg, iconInk, ring: iconBg, chipBg: iconBg, chipInk: iconInk,
      textColor: "#344049", subColor: "#495964", sw: 1,
      opacity: Math.max(0.62, 0.9 - 0.15 * (depth - 1)), rx: 10,
    };
  }

  function iconKeyForKind(n) {
    if (n.kind === "root") return "graph";
    if (n.kind === "hub") return n.dimension === "jar" ? "box" : n.dimension === "model" ? "db" : "layers";
    if (n.kind === "group") return "layers";
    if (n.kind === "module") return "branch";
    if (n.kind === "namespace") return "db";
    if (n.kind === "overflow") return "list";
    return columns[n.kind]?.[0] || "layers";
  }

  /* =========================================================
     LAYOUT 1: Expandable 4-Column Lineage (default)
     ========================================================= */
  function layoutLineage() {
    const colsMeta = graph.columns || {};
    const nodeMap = new Map((graph.nodes || []).map((n) => [n.id, n]));
    const W = 228,
      H = 58,
      ROW_GAP = 14,
      COL_GAP = 86;
    const activeKinds = ["jar", "tool", "unit", "model"];
    const maxRows = Math.max(1, ...activeKinds.map((k) => (colsMeta[k]?.items || []).length));
    // Keep the canvas fixed. A connected unit moves with its ordered chain.
    const anchor = lineageAnchor?.id === selected && nodeMap.has(selected) ? lineageAnchor : null;
    const startY = lineageAnchor?.startY ?? -((maxRows - 1) * (H + ROW_GAP)) / 2;
    const totalW = activeKinds.length * W + (activeKinds.length - 1) * COL_GAP;
    const related = new Set(graph.linked_ids || []);
    const placedNodes = [];
    const placedMap = new Map();
    const columnHeaders = [];
    const columnPagers = [];

    activeKinds.forEach((kind, colIdx) => {
      const colInfo = colsMeta[kind] || { total: 0, page: 0, pages: 1, items: [] };
      const ids = [...(colInfo.items || [])];
      const orderedChain = Object.keys(graph[kind + "_levels"] || {}).length > 0;
      if (anchor && !orderedChain && ids.includes(anchor.id)) {
        ids.splice(ids.indexOf(anchor.id), 1);
        // A narrower linked-only projection can have fewer rows than before.
        if (ids.length < anchor.row) ids.length = anchor.row;
        ids.splice(anchor.row, 0, anchor.id);
      }
      if (anchor) {
        // Keep unaffected cards in their previous slots where possible.
        const free = [];
        const displaced = [];
        const fixed = new Set();
        ids.forEach((id, row) => {
          if (related.has(id)) return;
          free.push(row);
          const prior = anchor.columns[kind]?.[row];
          if (prior && ids.includes(prior) && !related.has(prior)) fixed.add(prior);
        });
        for (const row of free) {
          if (!fixed.has(ids[row])) displaced.push(ids[row]);
        }
        for (const row of free) {
          const prior = anchor.columns[kind]?.[row];
          ids[row] = fixed.has(prior) ? prior : displaced.shift();
        }
      }
      const cx = -totalW / 2 + W / 2 + colIdx * (W + COL_GAP);
      columnHeaders.push({
        kind,
        x: cx,
        y: startY - H / 2 - 24,
        label: `${columns[kind][1]} · ${colInfo.total}`,
      });
      ids.forEach((id, rIdx) => {
        const n = nodeMap.get(id);
        if (!n) return;
        const y = startY + rIdx * (H + ROW_GAP);
        const item = {
          id, node: n, row: rIdx, startY, x: cx, y, w: W, h: H, rx: 10,
          gates: { left: colIdx > 0, right: colIdx < 3 },
        };
        placedNodes.push(item);
        placedMap.set(id, item);
      });
      if (colInfo.pages > 1) {
        columnPagers.push({
          kind,
          x: cx,
          y: startY + (ids.length - 1) * (H + ROW_GAP) + H / 2 + 24,
          page: colInfo.page,
          pages: colInfo.pages,
          total: colInfo.total,
        });
      }
    });

    // Aggregate parallel mapping edges between identical node pairs cleanly
    const focusedJar = nodeMap.get(selected)?.kind === "jar" ? selected : null;
    const grouped = new Map();
    for (const e of edgeList) {
      if (!placedMap.has(e.source) || !placedMap.has(e.target)) continue;
      // Shared calculations must not give the primary JAR a second focus.
      if (focusedJar && e.relation === "static") {
        if (e.source !== focusedJar) continue;
        if (e.roles) placedMap.get(e.target).sourceRole = "本包实现候选";
      }
      const gk = `${e.source}→${e.target}→${e.relation}`;
      if (!grouped.has(gk)) grouped.set(gk, { source: e.source, target: e.target, relation: e.relation, roles: new Set(), cols: [] });
      const g = grouped.get(gk);
      if (e.mapping?.role) g.roles.add(e.mapping.role);
      if (e.mapping?.column) g.cols.push(e.mapping.column);
    }

    const svgEdges = [];
    for (const g of grouped.values()) {
      const a = placedMap.get(g.source);
      const b = placedMap.get(g.target);
      const x1 = a.x + a.w / 2;
      const y1 = a.y;
      const x2 = b.x - b.w / 2;
      const y2 = b.y;
      const dx = Math.max(40, (x2 - x1) * 0.5);
      const path = `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${(x1 + dx).toFixed(1)} ${y1.toFixed(1)}, ${(x2 - dx).toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`;
      const onHot = !selected || (related.has(g.source) && related.has(g.target));
      let label = "";
      // Candidate model cards already carry their own directory badge.
      if (g.relation === "mapping") {
        const hasIn = g.roles.has("input");
        const hasOut = g.roles.has("output");
        label = hasIn && hasOut ? "读写" : hasIn ? "读取" : "输出";
      }
      svgEdges.push({
        source: g.source,
        target: g.target,
        relation: g.relation,
        path,
        midX: (x1 + x2) / 2,
        midY: (y1 + y2) / 2,
        label,
        hot: onHot,
        indirect: onHot && nodeMap.get(selected)?.kind === "unit" &&
          g.relation !== "static" && g.source !== selected && g.target !== selected,
      });
    }

    return computeLayoutBounds({
      kind: "lineage",
      totalW,
      placedNodes,
      placedMap,
      svgEdges,
      columnHeaders,
      columnPagers,
      jumpLabels: [],
      hintCards: [],
      related,
    });
  }

  /* =========================================================
     LAYOUT 2: Directory Mind Map (CAPSTONE TheBrain-aligned)
     ========================================================= */
  function catalogPriorityChildren(tree, parentId) {
    const raw = tree.children?.[parentId] || [];
    if (raw.length <= MAX_VISIBLE_CHILDREN) return raw;
    const focusLineage = new Set(catalogAncestors(selected).map((a) => a.id));
    const hiddenIndex = raw.findIndex((cid, idx) => idx >= MAX_VISIBLE_CHILDREN && focusLineage.has(cid));
    if (hiddenIndex < 0) return raw;
    // Keep the visible top items in deterministic order; only swap an off-screen selected lineage item into the last visible slot.
    const next = [...raw];
    const [promoted] = next.splice(hiddenIndex, 1);
    next.splice(MAX_VISIBLE_CHILDREN - 1, 0, promoted);
    return next;
  }

  function layoutCatalogMindMap() {
    const tree = graph.catalog_tree;
    if (!tree || !tree.root || !tree.nodes?.[tree.root]) {
      return computeLayoutBounds({
        kind: "catalog",
        placedNodes: [],
        placedMap: new Map(),
        svgEdges: [],
        columnHeaders: [],
        columnPagers: [],
        jumpLabels: [],
        hintCards: [],
        related: new Set(),
      });
    }

    const ROW_GAP = 14;
    const COL_GAP = 72;
    const rootId = tree.root;
    const ancestors = new Set(catalogAncestors(selected).map((a) => a.id));

    function cardSize(node) {
      if (node.kind === "root") return { w: 212, h: 52 };
      if (node.kind === "hub") return { w: 212, h: 48 };
      if (node.kind === "group" || node.kind === "module" || node.kind === "namespace") return { w: 210, h: 46 };
      if (node.kind === "overflow") return { w: 176, h: 40 };
      return { w: 222, h: 54 };
    }

    function isNodeExpanded(nid, depth) {
      if (catalogCollapsed.has(nid)) return false;
      if (catalogExpanded.has(nid)) return true;
      return depth <= 1;
    }

    function buildBranch(nid, depth, seen) {
      if (seen.has(nid)) return null;
      const node = tree.nodes[nid];
      if (!node) return null;
      const nextSeen = new Set(seen);
      nextSeen.add(nid);
      const rawChildren = catalogPriorityChildren(tree, nid);
      const expanded = rawChildren.length > 0 && isNodeExpanded(nid, depth);
      const childBranches = [];
      if (expanded) {
        const visibleIds = rawChildren.slice(0, MAX_VISIBLE_CHILDREN);
        for (const cid of visibleIds) {
          const br = buildBranch(cid, depth + 1, nextSeen);
          if (br) childBranches.push(br);
        }
        const hiddenCount = rawChildren.length - visibleIds.length;
        if (hiddenCount > 0) {
          const ovId = `overflow:${nid}`;
          const ovNode = {
            id: ovId,
            kind: "overflow",
            parentId: nid,
            label: `+${hiddenCount} 更多…`,
            code: `共 ${rawChildren.length} 项`,
          };
          childBranches.push({
            id: ovId,
            node: ovNode,
            size: cardSize(ovNode),
            depth: depth + 1,
            expanded: false,
            totalChildren: 0,
            children: [],
          });
        }
      }
      return {
        id: nid,
        node,
        size: cardSize(node),
        depth,
        expanded,
        totalChildren: rawChildren.length,
        children: childBranches,
      };
    }

    const rootBranch = buildBranch(rootId, 0, new Set());
    if (!rootBranch) return layoutLineage();

    // Measure column widths per depth
    const maxWByDepth = new Map();
    function measureWidths(b) {
      maxWByDepth.set(b.depth, Math.max(maxWByDepth.get(b.depth) || 0, b.size.w));
      b.children.forEach(measureWidths);
    }
    measureWidths(rootBranch);

    const xByDepth = new Map([[0, 0]]);
    for (let d = 1; maxWByDepth.has(d); d++) {
      xByDepth.set(d, xByDepth.get(d - 1) + maxWByDepth.get(d - 1) / 2 + COL_GAP + maxWByDepth.get(d) / 2);
    }

    // Compute subtree heights
    function measureSubtreeH(b) {
      if (!b.children.length) {
        b.subH = b.size.h;
        return b.subH;
      }
      const ch = b.children.reduce((acc, c, idx) => acc + measureSubtreeH(c) + (idx > 0 ? ROW_GAP : 0), 0);
      b.subH = Math.max(b.size.h, ch);
      return b.subH;
    }
    measureSubtreeH(rootBranch);

    const placedNodes = [];
    const placedMap = new Map();
    const svgEdges = [];

    function placeBranch(b, centerY) {
      const x = xByDepth.get(b.depth) || 0;
      const item = {
        id: b.id,
        node: b.node,
        x,
        y: centerY,
        w: b.size.w,
        h: b.size.h,
        rx: b.node.kind === "root" ? 12 : b.node.kind === "overflow" ? 14 : 10,
        depth: b.depth,
        expanded: b.expanded,
        totalChildren: b.totalChildren,
        gates: {
          left: b.depth > 0,
          right: b.totalChildren > 0,
          jump: (tree.jumps?.[b.id]?.length || 0) > 0,
        },
      };
      placedNodes.push(item);
      placedMap.set(b.id, item);

      if (b.children.length) {
        const totalChildH = b.children.reduce((acc, c, idx) => acc + c.subH + (idx > 0 ? ROW_GAP : 0), 0);
        let cursor = centerY - totalChildH / 2;
        for (const c of b.children) {
          const cy = cursor + c.subH / 2;
          placeBranch(c, cy);
          cursor += c.subH + ROW_GAP;
          const childPlaced = placedMap.get(c.id);
          const x1 = item.x + item.w / 2;
          const y1 = item.y;
          const x2 = childPlaced.x - childPlaced.w / 2;
          const y2 = childPlaced.y;
          const dx = Math.max(40, (x2 - x1) * 0.52);
          const onChain = ancestors.has(item.id) && (ancestors.has(c.id) || c.id === selected);
          svgEdges.push({
            source: item.id,
            target: c.id,
            relation: c.node.kind === "overflow" ? "candidate" : "static",
            path: `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${(x1 + dx).toFixed(1)} ${y1.toFixed(1)}, ${(x2 - dx).toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`,
            hot: !selected || onChain || item.id === selected,
            label: "",
          });
        }
      }
    }
    placeBranch(rootBranch, 0);

    // Jump Cross-Dimension Wing below the focused entity (CAPSTONE-style zero-overlap wing)
    const jumpLabels = [];
    const focusNode = placedMap.get(selected);
    const jumps = focusNode ? (tree.jumps?.[selected] || []).slice(0, MAX_VISIBLE_JUMPS) : [];
    const directChildIds = new Set(focusNode ? tree.children?.[selected] || [] : []);
    const validJumps = jumps.filter(
      (j) => tree.nodes?.[j.targetId] && j.targetId !== selected && !(focusNode?.expanded && directChildIds.has(j.targetId)),
    );
    if (focusNode && validJumps.length > 0) {
      const JW = 194,
        JH = 48,
        JG = 18;
      let localBottom = focusNode.y + focusNode.h / 2;
      for (const pn of placedNodes) {
        if (Math.abs(pn.x - focusNode.x) < 260) {
          localBottom = Math.max(localBottom, pn.y + pn.h / 2);
        }
      }
      const jY = Math.max(focusNode.y + 92, localBottom + 44) + JH / 2;
      const totalJW = validJumps.length * JW + (validJumps.length - 1) * JG;
      let startJX = focusNode.x - totalJW / 2 + JW / 2;
      jumpLabels.push({ x: focusNode.x, y: jY - JH / 2 - 14, label: "跨维关联（点击跳转聚焦）" });

      validJumps.forEach((j, idx) => {
        const targetNode = tree.nodes[j.targetId];
        const jId = `jump:${selected}:${idx}:${j.targetId}`;
        const jx = startJX + idx * (JW + JG);
        const placedJump = {
          id: jId,
          targetId: j.targetId,
          node: targetNode,
          x: jx,
          y: jY,
          w: JW,
          h: JH,
          rx: 10,
          isJump: true,
          gates: { left: false, right: false },
        };
        placedNodes.push(placedJump);
        placedMap.set(jId, placedJump);
        const sx = focusNode.x;
        const sy = focusNode.y + focusNode.h / 2;
        const tx = jx;
        const ty = jY - JH / 2;
        const cpY = (sy + ty) / 2;
        const relText =
          j.relation === "mapping"
            ? j.role === "input"
              ? "输入读取"
              : "输出写入"
            : relations[j.relation] || j.relation;
        svgEdges.push({
          source: focusNode.id,
          target: jId,
          relation: j.relation === "candidate" ? "candidate" : j.relation === "mapping" ? "mapping" : "propose",
          path: `M ${sx.toFixed(1)} ${sy.toFixed(1)} C ${sx.toFixed(1)} ${cpY.toFixed(1)}, ${tx.toFixed(1)} ${cpY.toFixed(1)}, ${tx.toFixed(1)} ${ty.toFixed(1)}`,
          midX: (sx + tx) / 2,
          midY: cpY,
          label: relText,
          hot: true,
          isJump: true,
        });
      });
    }

    const related = new Set(ancestors);
    if (selected) related.add(selected);
    for (const e of svgEdges) {
      if (e.hot) {
        related.add(e.source);
        related.add(e.target);
      }
    }

    return computeLayoutBounds({
      kind: "catalog",
      placedNodes,
      placedMap,
      svgEdges,
      columnHeaders: [],
      columnPagers: [],
      jumpLabels,
      hintCards: [],
      related,
    });
  }

  /* =========================================================
     LAYOUT 3: Ego Perspective 1-hop / 2-hop (CAPSTONE Ego)
     ========================================================= */
  function layoutEgoPerspective() {
    const nodeMap = new Map((graph.nodes || []).map((n) => [n.id, n]));
    const center = graph.center && nodeMap.has(graph.center.id) ? graph.center : graph.nodes?.[0];
    if (!center) {
      return computeLayoutBounds({
        kind: "ego",
        placedNodes: [],
        placedMap: new Map(),
        svgEdges: [],
        columnHeaders: [],
        columnPagers: [],
        jumpLabels: [],
        hintCards: [],
        related: new Set(),
      });
    }

    const hops = state.hops === 2 ? 2 : 1;
    const CW = 240,
      CH = 68,
      NW = 210,
      NH = 54,
      N2W = 192,
      N2H = 48,
      COL_GAP = 88,
      ROW_GAP = 16;

    const leftIds = graph.left?.items || [];
    const rightIds = graph.right?.items || [];
    const left2Map = graph.left2 || {};
    const right2Map = graph.right2 || {};
    const placedNodes = [];
    const placedMap = new Map();
    const hintCards = [];

    const centerItem = {
      id: center.id,
      node: center,
      x: 0,
      y: 0,
      w: CW,
      h: CH,
      rx: 12,
      isCenter: true,
      gates: { left: leftIds.length > 0, right: rightIds.length > 0 },
    };
    placedNodes.push(centerItem);
    placedMap.set(center.id, centerItem);

    function placeWing(ids, hop2Map, dir, hintText) {
      const col1X = dir * (CW / 2 + COL_GAP + NW / 2);
      const col2X = dir * (CW / 2 + COL_GAP + NW + 72 + N2W / 2);
      if (!ids.length) {
        if (hintText) {
          hintCards.push({ x: col1X, y: 0, w: NW, h: 48, text: hintText, dir });
        }
        return;
      }

      const groups = ids
        .map((id) => ({ id, node: nodeMap.get(id), sub: hops === 2 ? (hop2Map[id] || []).filter((s) => nodeMap.has(s)) : [] }))
        .filter((g) => g.node);

      const groupH = (g) => Math.max(NH, g.sub.length * N2H + Math.max(0, g.sub.length - 1) * 10);
      const totalH = groups.reduce((acc, g, idx) => acc + groupH(g) + (idx > 0 ? ROW_GAP : 0), 0);
      let cursor = -totalH / 2;

      for (const g of groups) {
        const gh = groupH(g);
        const gy = cursor + gh / 2;
        placedNodes.push({
          id: g.id,
          node: g.node,
          x: col1X,
          y: gy,
          w: NW,
          h: NH,
          rx: 10,
          hop: 1,
          gates: { left: dir < 0 && g.sub.length > 0, right: dir > 0 && g.sub.length > 0 },
        });
        placedMap.set(g.id, placedNodes[placedNodes.length - 1]);

        if (g.sub.length) {
          const subTotalH = g.sub.length * N2H + (g.sub.length - 1) * 10;
          let sc = gy - subTotalH / 2;
          for (const sid of g.sub) {
            const sn = nodeMap.get(sid);
            const sy = sc + N2H / 2;
            const p2 = { id: sid, node: sn, x: col2X, y: sy, w: N2W, h: N2H, rx: 10, hop: 2, gates: { left: false, right: false } };
            placedNodes.push(p2);
            placedMap.set(sid, p2);
            sc += N2H + 10;
          }
        }
        cursor += gh + ROW_GAP;
      }
    }

    placeWing(leftIds, left2Map, -1, graph.left_hint || "");
    placeWing(rightIds, right2Map, 1, graph.right_hint || "");

    // Return values use the vertical axis. Keep each row outside the resource
    // wings and align second-hop groups over their direct consumer or producer.
    const values = graph.value_groups || {};
    const valueHeaders = [];
    const wingHeight = Math.max(CH / 2, ...placedNodes.map(p => Math.abs(p.y) + p.h / 2));
    const valueY = wingHeight + 115;
    function placeValues(ids, second, dir) {
      if (!ids?.length) return;
      const widths = ids.map(id => Math.max(1, second[id]?.length || 0) * (NW + 20));
      let left = -widths.reduce((a, b) => a + b, 0) / 2;
      function add(id, x, hop) {
        const item = {
          id, node: nodeMap.get(id), x, y: dir * (valueY + (hop - 1) * 124),
          w: NW, h: NH, rx: 10, hop, valueSide: dir,
        };
        placedNodes.push(item);
        placedMap.set(id, item);
      }
      ids.forEach((id, i) => {
        add(id, left + widths[i] / 2, 1);
        (second[id] || []).forEach((child, j) => add(child, left + (j + 0.5) * (NW + 20), 2));
        left += widths[i];
      });
      const depth = Object.keys(second).length ? 2 : 1;
      valueHeaders.push({ x: 0, y: dir * (valueY + (depth - 1) * 124 + 48),
        label: center.kind === "jar" ? (dir < 0 ? "上游制品 · 调用方" : "下游制品 · 被调用方")
          : center.kind === "tool" ? (dir < 0 ? "上游算子 · 使用结果" : "下游算子 · 提供输入")
          : dir < 0 ? "上游单元 · 使用返回值" : "下游单元 · 提供返回值" });
    }
    placeValues(values.up, values.up2, -1);
    placeValues(values.down, values.down2, 1);

    const related = new Set(selected === center.id ? placedMap.keys() : [center.id]);
    if (selected && placedMap.has(selected) && selected !== center.id) {
      related.add(selected);
      for (const e of edgeList) {
        if (e.source === selected && placedMap.has(e.target)) related.add(e.target);
        if (e.target === selected && placedMap.has(e.source)) related.add(e.source);
      }
    }

    const grouped = new Map();
    for (const e of edgeList) {
      if (!placedMap.has(e.source) || !placedMap.has(e.target)) continue;
      const a = placedMap.get(e.source);
      const b = placedMap.get(e.target);
      const leftToRight = e.dependent ? e.dependent === e.source : a.x <= b.x;
      const fromItem = leftToRight ? a : b;
      const toItem = leftToRight ? b : a;
      const gk = `${fromItem.id}→${toItem.id}→${e.relation}`;
      if (!grouped.has(gk)) grouped.set(gk, { from: fromItem, to: toItem, relation: e.relation, roles: new Set(), cols: [] });
      const g = grouped.get(gk);
      if (e.roles) g.sourceRole = Object.keys(e.roles).join(" / ");
      if (e.relation === "propose" && a.node.operator_kind === "calculation") g.sourceRole = "计算候选";
      if (e.catalog_basis) g.catalog = true;
      if (e.mapping?.role) g.roles.add(e.mapping.role);
      if (e.mapping?.column) g.cols.push(e.mapping.column);
    }

    const svgEdges = [];
    for (const g of grouped.values()) {
      if (["returns_to", "jar_calls", "operator_input"].includes(g.relation)) {
        const a = g.from, b = g.to;
        const dir = Math.sign(b.y - a.y) || 1;
        const y1 = a.y + dir * a.h / 2;
        const y2 = b.y - dir * b.h / 2;
        // Bend above/below the horizontal cards, leaving their labels clear.
        const bend = (a.isCenter || b.isCenter)
          ? (a.valueSide || b.valueSide) * (wingHeight + 45) : (y1 + y2) / 2;
        const path = a.y === b.y
          ? `M ${a.x} ${a.y - a.h / 2} q ${(b.x - a.x) / 2} -64 ${b.x - a.x} 0`
          : `M ${a.x} ${y1} C ${a.x} ${bend}, ${b.x} ${bend}, ${b.x} ${y2}`;
        svgEdges.push({ source: a.id, target: b.id, relation: g.relation, path,
          hot: selected === center.id || a.id === selected || b.id === selected });
        continue;
      }
      const side = g.to.x >= g.from.x ? 1 : -1;
      const x1 = g.from.x + side * g.from.w / 2;
      const y1 = g.from.y;
      const x2 = g.to.x - (g.from.x === g.to.x ? -1 : side) * g.to.w / 2;
      const y2 = g.to.y;
      const dx = side * Math.max(38, Math.abs(x2 - x1) * 0.5);
      const endDx = g.from.x === g.to.x ? -dx : dx;
      const isHot = !selected || selected === center.id || (related.has(g.from.id) && related.has(g.to.id));
      let label = g.sourceRole || relations[g.relation] || "";
      if (g.catalog) label = graph.unit_view === "combined" ? "" : "目录候选";
      if (g.relation === "mapping") {
        const hasIn = g.roles.has("input");
        const hasOut = g.roles.has("output");
        label = hasIn && hasOut ? "输入 / 输出" : hasIn ? "输入读取" : "输出写入";
      }
      svgEdges.push({
        source: g.from.id,
        target: g.to.id,
        relation: g.relation,
        path: `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${(x1 + dx).toFixed(1)} ${y1.toFixed(1)}, ${(x2 - endDx).toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`,
        midX: (x1 + x2) / 2,
        midY: (y1 + y2) / 2,
        label,
        hot: isHot,
      });
    }

    const colHeaders = [
      ...(hops === 2 && Object.keys(left2Map).length ? [{ x: -(CW / 2 + COL_GAP + NW + 72 + N2W / 2), y: 0, label: "上游 2 跳" }] : []),
      ...(leftIds.length ? [{ x: -(CW / 2 + COL_GAP + NW / 2), y: 0, label: "上游 1 跳" }] : []),
      { x: 0, y: 0, label: "透视中心" },
      ...(rightIds.length ? [{ x: CW / 2 + COL_GAP + NW / 2, y: 0, label: "下游 1 跳" }] : []),
      ...(hops === 2 && Object.keys(right2Map).length ? [{ x: CW / 2 + COL_GAP + NW + 72 + N2W / 2, y: 0, label: "下游 2 跳" }] : []),
    ];
    if (center.kind === "unit" || center.kind === "jar" || valueHeaders.length > 0) {
      colHeaders.length = 0;
      for (const p of placedNodes) {
        if (p.valueSide || p.isCenter || colHeaders.some(h => h.x === p.x)) continue;
        colHeaders.push({ x: p.x, y: -wingHeight - 22, label: columns[p.node.kind][1] });
      }
      colHeaders.push(...valueHeaders);
    } else {
      colHeaders.forEach(h => (h.y = -wingHeight - 22));
    }

    return computeLayoutBounds({
      kind: "ego",
      placedNodes,
      placedMap,
      svgEdges,
      columnHeaders: colHeaders,
      columnPagers: [],
      jumpLabels: [],
      hintCards,
      related,
    });
  }

  function computeLayoutBounds(data) {
    let minX = Infinity,
      maxX = -Infinity,
      minY = Infinity,
      maxY = -Infinity;
    for (const p of data.placedNodes) {
      minX = Math.min(minX, p.x - p.w / 2);
      maxX = Math.max(maxX, p.x + p.w / 2);
      minY = Math.min(minY, p.y - p.h / 2);
      maxY = Math.max(maxY, p.y + p.h / 2);
    }
    for (const h of data.hintCards || []) {
      minX = Math.min(minX, h.x - h.w / 2);
      maxX = Math.max(maxX, h.x + h.w / 2);
      minY = Math.min(minY, h.y - h.h / 2);
      maxY = Math.max(maxY, h.y + h.h / 2);
    }
    for (const p of data.columnPagers || []) {
      maxY = Math.max(maxY, p.y + 18);
    }
    for (const ch of data.columnHeaders || []) {
      minY = Math.min(minY, ch.y - 12);
      maxY = Math.max(maxY, ch.y + 8);
    }
    // Empty columns still occupy their full width when fitting the four-column view.
    if (data.kind === "lineage") {
      minX = -data.totalW / 2;
      maxX = data.totalW / 2;
      if (!Number.isFinite(maxY)) maxY = minY + 120;
    }
    if (!Number.isFinite(minX)) {
      minX = -200;
      maxX = 200;
      minY = -120;
      maxY = 120;
    }
    return { ...data, bounds: { minX, maxX, minY, maxY } };
  }

  function computeLayout() {
    const m = activeMode();
    if (m === "catalog") return layoutCatalogMindMap();
    if (m === "ego") return layoutEgoPerspective();
    return layoutLineage();
  }

  /* =========================================================
     Camera: Preserved Zoom + CAPSTONE computeAnchoredPan
     ========================================================= */
  function syncZoomUI() {
    const pct = `${Math.round(zoom * 100)}%`;
    const valEl = $("#kg-zoom-label .kg-zoom-val");
    if (valEl) valEl.textContent = pct;
    const btn100 = $("#kg-zoom-100");
    if (btn100) {
      const is100 = Math.abs(zoom - 1) < 0.015;
      btn100.classList.toggle("is-active", is100);
      btn100.setAttribute("aria-pressed", String(is100));
    }
    const menu = $("#kg-zoom-menu");
    if (menu) {
      menu.querySelectorAll('.kg-zoom-option[data-graph^="zoom:"]').forEach((opt) => {
        const target = Number(opt.dataset.graph.slice(5));
        const active = Number.isFinite(target) && Math.abs(zoom - target) < 0.015;
        opt.classList.toggle("is-active", active);
        opt.setAttribute("aria-checked", String(active));
      });
    }
  }

  function applyCameraTransform(animate = true) {
    const cam = $("#kg-camera");
    const svg = $("#kg-svg");
    if (!cam) return;
    if (!animate && svg) svg.classList.add("is-panning");
    cam.setAttribute(
      "transform",
      `translate(${(stageW / 2 + pan.x).toFixed(1)} ${(stageH / 2 + pan.y).toFixed(1)}) scale(${zoom.toFixed(3)})`,
    );
    if (!animate && svg) {
      requestAnimationFrame(() => svg.classList.remove("is-panning"));
    }
    syncZoomUI();
  }

  function inspectorDrawerOffset() {
    if (!inspectorOpen) return 0;
    const insp = $("#inspect");
    if (!insp || getComputedStyle(insp).position !== "absolute") return 0;
    return Math.min(stageH * 0.46, 290) + 14;
  }

  function fitCamera(animate = true) {
    if (!layoutData) return;
    hideTooltip();
    const { minX, maxX, minY, maxY } = layoutData.bounds;
    const contentW = Math.max(120, maxX - minX);
    const contentH = Math.max(120, maxY - minY);
    const drawerOffset = inspectorDrawerOffset();
    const effH = Math.max(160, stageH - drawerOffset);
    const fitZoom = Math.min((stageW - 72) / contentW, (effH - 80) / contentH);
    zoom = Math.max(0.5, Math.min(1.12, fitZoom));
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    pan = { x: -cx * zoom, y: -cy * zoom - drawerOffset / 2 };
    applyCameraTransform(animate);
  }

  function computeAnchoredPan(oldPlaced, newPlaced) {
    if (!oldPlaced || !newPlaced) return;
    let panX = pan.x - (newPlaced.x - oldPlaced.x) * zoom;
    let panY = pan.y - (newPlaced.y - oldPlaced.y) * zoom;
    const drawerOffset = inspectorDrawerOffset();
    const effH = Math.max(160, stageH - drawerOffset);
    const sx = stageW / 2 + panX + newPlaced.x * zoom;
    const sy = stageH / 2 + panY + newPlaced.y * zoom;
    if (sx < 60) panX += 60 - sx;
    if (sx > stageW - 60) panX -= sx - (stageW - 60);
    if (sy < 48) panY += 48 - sy;
    if (sy > effH - 48) panY -= sy - (effH - 48);
    pan = { x: panX, y: panY };
  }

  function ensureNodeInView(nodeId, animate = true) {
    const placed = layoutData?.placedMap.get(nodeId);
    if (!placed) {
      applyCameraTransform(false);
      return;
    }
    const drawerOffset = inspectorDrawerOffset();
    const effH = Math.max(160, stageH - drawerOffset);
    const sx = stageW / 2 + pan.x + placed.x * zoom;
    const sy = stageH / 2 + pan.y + placed.y * zoom;
    if (sx >= 24 && sx <= stageW - 24 && sy >= 24 && sy <= effH - 24) {
      applyCameraTransform(false);
      return;
    }
    pan = { x: -placed.x * zoom, y: -placed.y * zoom - drawerOffset / 2 };
    applyCameraTransform(animate);
  }

  function setZoom(nextZoom, anchorX = stageW / 2, anchorY = stageH / 2, animate = false) {
    hideTooltip();
    const clamped = Math.max(0.45, Math.min(2.0, nextZoom));
    const wx = (anchorX - stageW / 2 - pan.x) / zoom;
    const wy = (anchorY - stageH / 2 - pan.y) / zoom;
    zoom = clamped;
    pan = { x: anchorX - stageW / 2 - wx * zoom, y: anchorY - stageH / 2 - wy * zoom };
    applyCameraTransform(animate);
  }

  function stepZoom(dir) {
    const eps = 0.02;
    const target =
      dir > 0
        ? ZOOM_STOPS.find((z) => z > zoom + eps) ?? Math.min(2.0, zoom * 1.18)
        : [...ZOOM_STOPS].reverse().find((z) => z < zoom - eps) ?? Math.max(0.45, zoom / 1.18);
    setZoom(target, stageW / 2, stageH / 2, true);
  }

  function setZoomMenu(open) {
    const menu = $("#kg-zoom-menu");
    const trigger = $("#kg-zoom-label");
    zoomMenuOpen = Boolean(open && menu);
    if (menu) menu.hidden = !zoomMenuOpen;
    if (trigger) trigger.setAttribute("aria-expanded", String(zoomMenuOpen));
  }

  /* =========================================================
     SVG Canvas Renderer
     ========================================================= */
  function drawSvgCanvas(options = {}) {
    const svg = $("#kg-svg");
    if (!svg || !graph) return;
    const oldPlaced = options.anchorId ? layoutData?.placedMap.get(options.anchorId) : null;
    layoutData = computeLayout();
    const stage = $("#topology");
    if (stage) {
      const rect = stage.getBoundingClientRect();
      if (rect.width > 80 && rect.height > 80) {
        stageW = rect.width;
        stageH = rect.height;
      }
    }
    svg.setAttribute("viewBox", `0 0 ${stageW.toFixed(1)} ${stageH.toFixed(1)}`);

    const { placedNodes, placedMap, svgEdges, columnHeaders, columnPagers, jumpLabels, hintCards, related } = layoutData;

    const defs = `<defs>
      <filter id="kg-shadow-card" x="-20%" y="-20%" width="140%" height="150%">
        <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#14221d" flood-opacity="0.08"/>
      </filter>
      <filter id="kg-shadow-focus" x="-30%" y="-30%" width="160%" height="170%">
        <feDropShadow dx="0" dy="6" stdDeviation="8" flood-color="#1f4e43" flood-opacity="0.16"/>
      </filter>
      <marker id="kg-arr-norm" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#4f6d82" opacity="0.65"/>
      </marker>
      <marker id="kg-arr-hot" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
        <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#2c4e7e"/>
      </marker>
      <marker id="kg-arr-value" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="4.8" markerHeight="4.8" orient="auto">
        <path d="M 1 1 L 9 5 L 1 9 z" fill="#8050ad"/>
      </marker>
      <marker id="kg-arr-cand" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#9a712e"/>
      </marker>
    </defs>`;

    const headersSvg = (columnHeaders || [])
      .map((h) => `<text class="kg-col-label" x="${h.x.toFixed(1)}" y="${h.y.toFixed(1)}">${html(h.label)}</text>`)
      .join("");

    const jumpLabelsSvg = (jumpLabels || [])
      .map((j) => `<text class="kg-col-label" x="${j.x.toFixed(1)}" y="${j.y.toFixed(1)}">${html(j.label)}</text>`)
      .join("");

    const hintsSvg = (hintCards || [])
      .map(
        (hc) => `<g transform="translate(${(hc.x - hc.w / 2).toFixed(1)} ${(hc.y - hc.h / 2).toFixed(1)})">
          <rect width="${hc.w}" height="${hc.h}" rx="10" fill="#f5f4ed" stroke="#c8cfc4" stroke-dasharray="4 3" stroke-width="1.2"/>
          <text x="${hc.w / 2}" y="${hc.h / 2 + 4}" text-anchor="middle" font-size="11" fill="#5d6a62">${html(hc.text)}</text>
        </g>`,
      )
      .join("");

    const pagersSvg = (columnPagers || [])
      .map(
        (p) => `<g class="kg-col-pager-svg" transform="translate(${p.x.toFixed(1)} ${p.y.toFixed(1)})">
          <rect x="-58" y="-13" width="116" height="26" rx="13" fill="#fffef9" stroke="#c2cbc0" stroke-width="1"/>
          <g class="kg-pager-hit" data-graph="colpage:${p.kind}:prev" role="button" aria-disabled="${p.page === 0}" tabindex="${p.page === 0 ? -1 : 0}" aria-label="${columns[p.kind][1]}上一页">
            <rect x="-54" y="-11" width="28" height="22" rx="10" fill="transparent"/>
            <text x="-40" y="1" text-anchor="middle" dominant-baseline="central" font-size="13" fill="${p.page === 0 ? "#b2bcb6" : "#2c4e7e"}">‹</text>
          </g>
          <text x="0" y="1" text-anchor="middle" dominant-baseline="central" font-size="11" font-weight="600" fill="#374a42">${p.page + 1} / ${p.pages}</text>
          <g class="kg-pager-hit" data-graph="colpage:${p.kind}:next" role="button" aria-disabled="${p.page + 1 >= p.pages}" tabindex="${p.page + 1 >= p.pages ? -1 : 0}" aria-label="${columns[p.kind][1]}下一页">
            <rect x="26" y="-11" width="28" height="22" rx="10" fill="transparent"/>
            <text x="40" y="1" text-anchor="middle" dominant-baseline="central" font-size="13" fill="${p.page + 1 >= p.pages ? "#b2bcb6" : "#2c4e7e"}">›</text>
          </g>
        </g>`,
      )
      .join("");

    $(".kg-legend").hidden = ["values", "center"].includes(graph.unit_view);
    const edgesSvg = svgEdges
      .map((e) => {
        if (["returns_to", "jar_calls", "operator_input"].includes(e.relation)) {
          return `<g class="kg-edge-group kg-value-edge" opacity="${e.hot ? 1 : 0.22}" data-source="${html(e.source)}" data-target="${html(e.target)}">
            <path class="kg-curve" d="${e.path}" stroke="var(--sg-bg-stage)" stroke-width="5"/>
            <path class="kg-curve" d="${e.path}" stroke="#8050ad" stroke-width="2.4" marker-end="url(#kg-arr-value)"/>
          </g>`;
        }
        const isCand = e.relation === "candidate" || e.isJump;
        const isModel = e.relation === "mapping";
        const stroke = isCand ? "#9a712e" : isModel ? "#245b47" : "#2c4e7e";
        const opacity = e.indirect ? 0.48 : e.hot ? 0.88 : 0.2;
        const width = e.hot ? (isCand ? 1.8 : 2.1) : 1.25;
        const marker = isCand ? "url(#kg-arr-cand)" : e.hot ? "url(#kg-arr-hot)" : "url(#kg-arr-norm)";
        const pill =
          e.label && e.hot
            ? `<g class="kg-edge-pill" transform="translate(${e.midX.toFixed(1)} ${e.midY.toFixed(1)})">
                <rect x="${(-(e.label.length * 6 + 10)).toFixed(1)}" y="-9" width="${(e.label.length * 12 + 20).toFixed(1)}" height="18" rx="9"/>
                <text x="0" y="0">${html(e.label)}</text>
              </g>`
            : "";
        return `<g class="kg-edge-group" data-source="${html(e.source)}" data-target="${html(e.target)}">
          <path class="${isCand ? "kg-curve-candidate" : "kg-curve"}" d="${e.path}" stroke="${stroke}" stroke-opacity="${opacity}" stroke-width="${width}" marker-end="${marker}"/>
          ${pill}
        </g>`;
      })
      .join("");

    const nodesSvg = placedNodes
      .map((p) => {
        const n = p.node;
        const isSel = p.id === selected || p.targetId === selected;
        const isDim = selected && related.size > 0 && !related.has(p.id) && !related.has(p.targetId) && !p.isCenter;
        const level = p.valueSide ? { [p.valueSide < 0 ? "upstream" : "downstream"]: p.hop } : graph[n.kind + "_levels"]?.[p.id];
        const unitStyle = ["unit", "jar", "tool"].includes(n.kind) && (level || (isSel && layoutData.kind === "lineage"));
        const highlightCenter = p.isCenter && (n.kind !== "jar" || !selected || isSel);
        const tok = unitStyle ? lineageUnitStyle(level, isSel) : entityVisualTokens(n, isSel, highlightCenter);
        const meta = nodeSubtitleAndChip(n);
        if (p.sourceRole) meta.sub = p.sourceRole;
        const chipW = Math.min(72, Math.max(40, Math.round(unitUnitsLen(meta.chip) * 6.5 + 14)));
        const hasChip = n.kind !== "overflow" && p.w >= 180;
        const scanned = n.kind === "jar" || !!n.operator_kind || n.scan_index != null || n.derived?.candidate != null;
        const titleAvailPx = Math.max(66, p.w - 47 - (hasChip && !scanned ? chipW + 14 : 12));
        const titleMaxU = Math.max(9, Math.floor(titleAvailPx / 6.8));
        const subMaxU = Math.max(12, Math.floor((p.w - 60) / 5.8));
        const titleText = truncateLabel(scanned ? n.label.replace(/^待审 · /, "") : n.label, titleMaxU);
        const subText = truncateLabel(meta.sub, scanned ? Math.max(8, subMaxU - 8) : subMaxU);
        const iconPath = paths[iconKeyForKind(n)] || paths.layers;
        const both = level?.upstream && level?.downstream;
        const direction = both ? "双向" : level?.upstream ? "上游" : "下游";
        const distance = both ? "环路" : level ? (level.upstream || level.downstream) + " 层" : "";
        const lx = p.x - p.w / 2;
        const ty = p.y - p.h / 2;

        let gatesSvg = "";
        if (p.gates?.left) {
          gatesSvg += `<circle cx="0" cy="${p.h / 2}" r="3.4" fill="#fffef9" stroke="${tok.bar}" stroke-width="1.5"/>`;
        }
        if (p.gates?.right) {
          if (layoutData.kind === "catalog" && p.totalChildren > 0) {
            const expanded = Boolean(p.expanded);
            gatesSvg += `<g class="kg-gate-hit" data-gate="${html(p.id)}" role="button" tabindex="0" aria-label="${expanded ? "折叠" : "展开"} ${html(n.label)}">
              <circle cx="${p.w}" cy="${p.h / 2}" r="12" fill="transparent"/>
              <circle cx="${p.w}" cy="${p.h / 2}" r="4.8" fill="${expanded ? "#fffef9" : tok.bar}" stroke="${tok.bar}" stroke-width="1.6"/>
              ${
                !expanded
                  ? `<g transform="translate(${p.w + 9} ${p.h / 2 - 8})">
                      <rect width="20" height="16" rx="8" fill="${tok.chipBg}" stroke="${tok.bd}" stroke-width="0.9"/>
                      <text x="10" y="8" text-anchor="middle" dominant-baseline="central" font-size="9.5" font-weight="650" fill="${tok.chipInk}">${p.totalChildren}</text>
                    </g>`
                  : ""
              }
            </g>`;
          } else {
            gatesSvg += `<circle cx="${p.w}" cy="${p.h / 2}" r="3.4" fill="#fffef9" stroke="${tok.bar}" stroke-width="1.5"/>`;
          }
        }

        const dataAttr =
          n.kind === "overflow"
            ? `data-overflow-parent="${html(n.parentId)}"`
            : p.targetId
              ? `data-jump-target="${html(p.targetId)}"`
              : `data-vertex="${html(p.id)}"`;

        return `<g aria-label="${html(n.label)}${level ? " · " + direction + distance : ""}" opacity="${tok.opacity ?? 1}" class="kg-node ${unitStyle ? "kg-lineage-unit" : ""} ${n.kind === "root" ? "is-root" : ""} ${isSel ? "is-selected" : ""} ${p.isCenter ? "is-center" : ""} ${isDim ? "is-dim" : ""}" ${dataAttr} transform="translate(${lx.toFixed(1)} ${ty.toFixed(1)})">
          ${isSel || highlightCenter ? `<rect x="-3.5" y="-3.5" width="${p.w + 7}" height="${p.h + 7}" rx="${tok.rx + 3}" fill="${tok.ring}"/>` : ""}
          <rect class="kg-node-card" width="${p.w}" height="${p.h}" rx="${tok.rx}" fill="${tok.bg}" stroke="${tok.bd}" stroke-width="${tok.sw}" ${tok.dashed ? 'stroke-dasharray="5 3"' : ""} filter="${!unitStyle && (isSel || highlightCenter) ? "url(#kg-shadow-focus)" : "url(#kg-shadow-card)"}"/>
          <path d="M 4 6 L 4 ${p.h - 6}" stroke="${tok.bar}" stroke-width="3.2" stroke-linecap="round"/>
          ${level ? `<g class="kg-unit-level" transform="translate(26 ${p.h / 2})" text-anchor="middle" font-size="11" font-weight="650" fill="${tok.iconInk}">
            <rect x="-16" y="-19" width="32" height="38" rx="6" fill="${tok.iconBg}"/>
            <text y="-3">${direction}</text><text y="11">${distance}</text>
          </g>` : `<rect x="13" y="${(p.h - 26) / 2}" width="26" height="26" rx="7" fill="${tok.iconBg}"/>
          <g transform="translate(18 ${(p.h - 16) / 2}) scale(0.6667)">
            <path d="${iconPath}" fill="none" stroke="${tok.iconInk}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
          </g>`}
          <text class="kg-node-title" x="47" y="${p.h > 50 ? 22 : 20}" fill="${tok.textColor || "#15251e"}">${html(titleText)}</text>
          ${subText ? `<text class="kg-node-sub" x="47" y="${p.h > 50 ? 39 : 35}" fill="${tok.subColor || "#5d6a62"}">${html(subText)}</text>` : ""}
          ${
            hasChip
              ? `<g transform="translate(${p.w - chipW - 8} ${scanned ? p.h - 22 : 8})">
                  <rect width="${chipW}" height="17" rx="8.5" fill="${tok.chipBg}"/>
                  <text x="${chipW / 2}" y="8.8" text-anchor="middle" dominant-baseline="central" font-size="9.5" font-weight="600" fill="${tok.chipInk}">${html(truncateLabel(meta.chip, 10))}</text>
                </g>`
              : ""
          }
          ${gatesSvg}
        </g>`;
      })
      .join("");

    const newPlaced = options.anchorId ? placedMap.get(options.anchorId) : null;
    if (options.anchorId && oldPlaced && newPlaced) {
      computeAnchoredPan(oldPlaced, newPlaced);
    } else if (!cameraReady || pendingFit) {
      cameraReady = true;
      pendingFit = false;
      const { minX, maxX, minY, maxY } = layoutData.bounds;
      const contentW = Math.max(120, maxX - minX);
      const contentH = Math.max(120, maxY - minY);
      const drawerOffset = inspectorDrawerOffset();
      const effH = Math.max(160, stageH - drawerOffset);
      const fitZoom = Math.min((stageW - 72) / contentW, (effH - 80) / contentH);
      zoom = Math.max(0.5, Math.min(1.12, fitZoom));
      pan = { x: -((minX + maxX) / 2) * zoom, y: -((minY + maxY) / 2) * zoom - drawerOffset / 2 };
    } else if (options.ensureId) {
      const targetPlaced = placedMap.get(options.ensureId);
      if (targetPlaced) {
        const drawerOffset = inspectorDrawerOffset();
        const effH = Math.max(160, stageH - drawerOffset);
        const sx = stageW / 2 + pan.x + targetPlaced.x * zoom;
        const sy = stageH / 2 + pan.y + targetPlaced.y * zoom;
        if (sx < 24 || sx > stageW - 24 || sy < 24 || sy > effH - 24) {
          pan = { x: -targetPlaced.x * zoom, y: -targetPlaced.y * zoom - drawerOffset / 2 };
        }
      }
    }

    if (options.lineageTop && layoutData.kind === "lineage") {
      const target = placedMap.get(selected);
      if (target) {
        const half = Math.min(stageW / 2, target.w * zoom / 2 + 16);
        const x = stageW / 2 + pan.x + target.x * zoom;
        pan.x += Math.max(half, Math.min(stageW - half, x)) - x;
        pan.y = 24 - stageH / 2 - layoutData.bounds.minY * zoom;
      }
    }

    const camTransform = `translate(${(stageW / 2 + pan.x).toFixed(1)} ${(stageH / 2 + pan.y).toFixed(1)}) scale(${zoom.toFixed(3)})`;
    svg.classList.add("is-panning");
    svg.innerHTML = `${defs}<g id="kg-camera" class="kg-camera" transform="${camTransform}">${headersSvg}${jumpLabelsSvg}${hintsSvg}${edgesSvg}${nodesSvg}${pagersSvg}</g>`;
    requestAnimationFrame(() => svg.classList.remove("is-panning"));
    syncZoomUI();
  }

  /* =========================================================
     Subbar & Left Outline
     ========================================================= */
  function renderModeSubcontrols() {
    const el = $("#mode-subcontrols");
    if (!el || !graph) return;
    const m = activeMode();
    if (m === "lineage") {
      const f = graph.filters || {};
      const optsGrp = (f.groups || []).map((g) => `<option value="grp:${html(g)}" ${state.group === g ? "selected" : ""}>分组：${html(g)}</option>`).join("");
      const optsOrig = Object.entries(originLabels)
        .map(([k, lbl]) => `<option value="orig:${k}" ${state.origin === k ? "selected" : ""}>来源：${lbl}</option>`)
        .join("");
      const curSlice = state.group ? `grp:${state.group}` : state.origin ? `orig:${state.origin}` : "";
      el.innerHTML = `<div class="kg-mode-tools">
        <button type="button" class="kg-chip-toggle ${state.only_linked ? "is-active" : ""}" id="kg-only-linked" data-graph="only-linked" aria-pressed="${state.only_linked}" title="仅显示当前焦点及其上下游级联节点">
          ${icon("link")}<span>仅看关联链路</span>
        </button>
        <span class="kg-select-wrap kg-select-standalone"><select class="kg-mini-select" id="kg-slice-select" aria-label="按来源或分组收敛四列血缘">
          <option value="">全部来源与分组</option>
          ${optsOrig}
          ${optsGrp}
        </select></span>
      </div>`;
      const sel = $("#kg-slice-select");
      if (sel) {
        sel.value = curSlice;
        sel.onchange = () => {
          const v = sel.value;
          state = { ...state, focus_pages: {}, jar_page: 0, tool_page: 0, unit_page: 0, model_page: 0, group: "", origin: "" };
          if (v.startsWith("grp:")) state.group = v.slice(4);
          else if (v.startsWith("orig:")) state.origin = v.slice(5);
          loadView({ fit: true });
        };
      }
      return;
    }

    if (m === "catalog") {
      el.innerHTML = `<div class="kg-mode-tools">
        <button type="button" class="kg-chip-toggle" id="kg-only-path" data-graph="only-path" title="收起无关分支，仅保留根到当前焦点的链路">
          ${icon("branch")}<span>只留当前路径</span>
        </button>
      </div>`;
      return;
    }

    el.innerHTML = `<div class="kg-mode-tools">
      ${graph.center?.kind === "unit" ? [["resources", "调用与模型"], ["values", "单元依赖"]].map(([key, label]) => {
        const enabled = graph.unit_view === "combined" || graph.unit_view === key;
        return `<button type="button" class="kg-chip-toggle ${enabled ? "is-active" : ""}" data-graph="unit-view:${key}" aria-pressed="${enabled}"><span aria-hidden="true">${enabled ? "☑" : "☐"}</span>${label}</button>`;
      }).join("") : ""}
      <div class="kg-segmented-mini" role="group" aria-label="关联深钻跳数">
        <button type="button" data-graph="hops:1" aria-pressed="${state.hops === 1}">1 跳</button>
        <button type="button" data-graph="hops:2" aria-pressed="${state.hops === 2}">2 跳深钻</button>
      </div>
    </div>`;
  }

  function renderOutline() {
    const body = $("#kg-outline-body");
    if (!body || !graph) return;
    document.querySelectorAll("#kg-outline-tabs .kg-outline-tab").forEach((t) => {
      t.setAttribute("aria-selected", String(t.dataset.graph === `groupby:${state.group_by}`));
    });
    const outline = graph.outline;
    if (!outline || !outline.groups?.length) {
      body.innerHTML = '<p class="empty">当前范围内暂无可分组项目</p>';
      return;
    }
    const q = outlineFilter.trim().toLowerCase();

    if (outline.group_by === "jar") {
      const htmlGroups = outline.groups
        .map((g, idx) => {
          const mods = (g.modules || [])
            .map((mod) => {
              const items = (mod.items || []).filter(
                (item) => !q || item.label.toLowerCase().includes(q) || mod.module.toLowerCase().includes(q) || g.label.toLowerCase().includes(q),
              );
              if (q && !items.length && !mod.module.toLowerCase().includes(q) && !g.label.toLowerCase().includes(q)) return "";
              return `<div class="kg-outline-mod">
                <button type="button" class="kg-outline-mod-btn ${state.module === mod.module ? "is-active" : ""}" data-graph="modfilter:${html(g.key)}::${html(mod.module)}">
                  ${icon("branch")}<span>${html(mod.module)}</span><small>${mod.count}</small>
                </button>
                <div class="kg-outline-leaf-list">${(items.length ? items : mod.items || [])
                  .map(
                    (it) => `<button type="button" class="kg-outline-item ${it.id === selected ? "is-active" : ""}" data-vertex="${html(it.id)}">
                      ${icon("bolt")}<span>${html(it.label)}</span><small>${nodeSubtitleAndChip(it).chip}</small>
                    </button>`,
                  )
                  .join("")}</div>
              </div>`;
            })
            .filter(Boolean)
            .join("");
          if (!mods) return "";
          return `<details class="kg-outline-group" ${idx < 3 || q ? "open" : ""}>
            <summary><strong>${html(g.label)}</strong><span class="kg-outline-cnt">${g.count} 关联项 · ${g.unit_count} 单元</span></summary>
            <div class="kg-outline-items">
              ${g.kind === "jar" ? `<button type="button" class="kg-outline-item ${g.key === selected ? "is-active" : ""}" data-vertex="${html(g.key)}">${icon("box")}<span>定位此 JAR</span><small>详情</small></button>` : ""}
              ${mods}
            </div>
          </details>`;
        })
        .filter(Boolean)
        .join("");
      body.innerHTML = htmlGroups || '<p class="empty">没有匹配的制品或模块</p>';
      return;
    }

    // For domain (units): Rule 5 - if no explicit groups exist, avoid fake grouping headers; render cleanly as a crisp list!
    if (outline.group_by === "domain" && !graph.has_explicit_groups) {
      const allItems = outline.groups.flatMap((g) => g.items || []);
      const filtered = allItems.filter((it) => !q || it.label.toLowerCase().includes(q) || (it.code || "").toLowerCase().includes(q));
      body.innerHTML = filtered.length
        ? `<div class="kg-outline-flat-head"><span>全部业务知识单元（未划分分组）</span><span class="kg-outline-cnt">${filtered.length}</span></div>
           <div class="kg-outline-items">${filtered
             .map(
               (it) => `<button type="button" class="kg-outline-item ${it.id === selected ? "is-active" : ""}" data-vertex="${html(it.id)}">
                 ${icon("layers")}<span>${html(it.label)}</span><small>${html(originLabels[it.origin] || it.code)}</small>
               </button>`,
             )
             .join("")}</div>`
        : '<p class="empty">没有匹配的业务知识单元</p>';
      return;
    }

    const htmlGroups = outline.groups
      .map((g, idx) => {
        const items = (g.items || []).filter(
          (it) => !q || it.label.toLowerCase().includes(q) || (it.code || "").toLowerCase().includes(q) || g.label.toLowerCase().includes(q),
        );
        if (q && !items.length && !g.label.toLowerCase().includes(q)) return "";
        const displayItems = items.length ? items : g.items || [];
        return `<details class="kg-outline-group" ${idx < 3 || q ? "open" : ""}>
          <summary><strong>${html(g.label === "默认分组" ? "未分组单元" : g.label)}</strong><span class="kg-outline-cnt">${g.count}</span></summary>
          <div class="kg-outline-items">
            ${displayItems
              .map(
                (it) => `<button type="button" class="kg-outline-item ${it.id === selected ? "is-active" : ""}" data-vertex="${html(it.id)}">
                  ${icon(columns[it.kind]?.[0] || "layers")}<span>${html(it.label)}</span><small>${html(it.code || "")}</small>
                </button>`,
              )
              .join("")}
          </div>
        </details>`;
      })
      .filter(Boolean)
      .join("");
    body.innerHTML = htmlGroups || '<p class="empty">没有匹配的分组或节点</p>';
  }

  function drawBreadcrumbs() {
    const crumbs = $("#kg-breadcrumbs");
    if (!crumbs || !graph) return;
    const m = activeMode();
    if (m === "catalog" && selected) {
      const chain = catalogAncestors(selected);
      if (chain.length) {
        crumbs.innerHTML = chain
          .map((n, idx) => {
            const isLast = idx === chain.length - 1;
            const sep = idx ? '<span class="kg-crumb-sep">›</span>' : "";
            return `${sep}<button type="button" class="kg-crumb ${isLast ? "is-current" : ""}" data-vertex="${html(n.id)}" title="${html(n.label)}">${html(truncateLabel(n.label, 14))}</button>`;
          })
          .join("");
        return;
      }
    }
    const center = nodeLookup.get(selected) || graph.center;
    crumbs.innerHTML = center
      ? `<span class="kg-crumb">${html(viewModes[m])}</span><span class="kg-crumb-sep">›</span><span class="kg-crumb is-current">${html(truncateLabel(center.label, 20))}</span>`
      : `<span class="kg-crumb is-current">${html(viewModes[m])}</span>`;
  }

  function draw(options = {}) {
    const total = $("#kg-operator-count");
    if (total) total.textContent = String(graph.distillation?.operators ?? 0);
    if (page !== "graph") {
      resultsList();
      if (graph.center) renderInspector(graph.center);
      else $("#inspect").innerHTML = "";
      return;
    }

    const m = activeMode();
    document.querySelectorAll('#mode-switch [data-graph^="mode:"]').forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.graph === `mode:${m}`));
    });
    document.querySelectorAll('[data-graph^="scope:"]').forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.graph === `scope:${state.scope}`));
    });

    const c = graph.counts || {};
    const jarCnt = c.jar ? `${c.jar} JAR · ` : "";
    if ($("#graph-count")) {
      $("#graph-count").textContent = `${jarCnt}${c.tool || 0} 算子与调用 · ${c.unit || 0} 单元 · ${c.model || 0} 模型`;
    }

    const backBtn = $("#kg-back");
    const fwdBtn = $("#kg-fwd");
    if (backBtn) backBtn.disabled = historyTrail.length === 0;
    if (fwdBtn) fwdBtn.disabled = forwardStack.length === 0;

    const previousCanvas = options.lineageAnchor && layoutData?.kind === "lineage" && $("#kg-svg")?.getBoundingClientRect();
    renderModeSubcontrols();
    mappingFilter(nodeLookup.get(selected) || graph.center);
    resultsList();
    drawBreadcrumbs();
    renderOutline();

    // Update overlay pill for active ego center
    const egoPill = $("#kg-ego-pill");
    if (egoPill) {
      if (m === "ego" && graph.center) {
        egoPill.hidden = false;
        const hasValues = graph.value_groups?.up?.length || graph.value_groups?.down?.length;
        const tips = {
          combined: hasValues ? "横向调用与模型 · 纵向箭头指向被依赖方" : "未发现单元返回值依赖",
          values: hasValues ? "上游依赖下游 · 箭头指向被依赖方" : "未发现单元返回值依赖",
          center: "勾选关系类型查看关联",
        };
        egoPill.innerHTML = `<strong>透视中心：${html(graph.center.label)}</strong><span class="kg-pill-tip">${tips[graph.unit_view] || "单击看详情不跳屏 · 双击换中心"}</span>`;
      } else {
        egoPill.hidden = true;
        egoPill.innerHTML = "";
      }
    }

    // Recent / Pinned trail chips
    const trail = $("#kg-trail-bar");
    if (trail) {
      const pinnedSet = new Set(pinnedIds);
      const chips = [
        ...pinnedIds
          .map((id) => nodeLookup.get(id))
          .filter(Boolean)
          .map((n) => `<button type="button" class="kg-trail-chip is-pinned ${selected === n.id ? "is-current" : ""}" data-vertex="${n.id}">${icon("lock")}<span>${html(truncateLabel(n.label, 14))}</span></button>`),
        ...recentTrail
          .filter((id) => !pinnedSet.has(id))
          .map((id) => nodeLookup.get(id))
          .filter(Boolean)
          .slice(0, 4)
          .map((n) => `<button type="button" class="kg-trail-chip ${selected === n.id ? "is-current" : ""}" data-vertex="${n.id}"><span>${html(truncateLabel(n.label, 14))}</span></button>`),
      ];
      trail.hidden = chips.length === 0;
      trail.innerHTML = chips.length ? `<span class="kg-trail-label">足迹</span>${chips.join("")}` : "";
    }

    if (catalogMoreParent && activeMode() === "catalog" && nodeLookup.has(catalogMoreParent)) {
      renderCatalogOverflowInspector(catalogMoreParent);
    } else {
      renderInspector(nodeLookup.get(selected) || graph.center);
    }
    // Model field controls and the recent trail can shift the canvas origin.
    if (previousCanvas) {
      const next = $("#kg-svg").getBoundingClientRect();
      pan.x += previousCanvas.left - next.left + (previousCanvas.width - next.width) / 2;
      pan.y += previousCanvas.top - next.top + (previousCanvas.height - next.height) / 2;
    }
    drawSvgCanvas(options);
    syncUrlAndCrumb();
  }

  function mappingFilter(n) {
    const box = $("#model-filter");
    if (!box) return;
    const reserve = activeMode() === "lineage" && graph.counts?.model && n?.kind !== "model";
    if (!reserve && (!n || n.kind !== "model" || activeMode() === "catalog")) {
      box.innerHTML = "";
      return;
    }
    box.innerHTML = `<form class="kg-field-filter" id="reverse-filter">
      <label class="kg-ff-label"><span>字段</span><input id="filter-col" value="${html(state.column)}" maxlength="64" placeholder="如 value"></label>
      <label class="kg-ff-label"><span>方向</span><span class="kg-select-wrap"><select id="filter-role">
        <option value="" ${!state.role ? "selected" : ""}>全部</option>
        <option value="input" ${state.role === "input" ? "selected" : ""}>输入</option>
        <option value="output" ${state.role === "output" ? "selected" : ""}>输出</option>
      </select></span></label>
      <button type="submit" class="kg-ff-submit">反查</button>
      ${state.column || state.role ? '<button type="button" class="kg-ff-clear" data-graph="resetfilter">清除</button>' : ""}
    </form>`;
    if (reserve) {
      $("#filter-col").placeholder = "请先选择模型";
      for (const control of box.querySelectorAll("input, select, button[type=submit]")) control.disabled = true;
      return;
    }
    if (n.catalog_ref) {
      $("#filter-col").placeholder = "字段全名或指标编码";
      $("#filter-role").disabled = true;
      $("#filter-role").value = "";
    }
    $("#reverse-filter").onsubmit = (e) => {
      e.preventDefault();
      state.column = $("#filter-col").value.trim();
      state.role = $("#filter-role").value;
      loadView({ preserveSelected: true });
    };
  }

  /* =========================================================
     Tooltip & Pointer Interactions
     ========================================================= */
  function hideTooltip() {
    clearTimeout(tooltipTimer);
    tooltipTimer = null;
    tooltipNodeId = "";
    const tip = $("#kg-tooltip");
    if (tip) {
      tip.classList.remove("is-visible", "is-below");
      tip.setAttribute("aria-hidden", "true");
    }
  }

  function scheduleTooltip(tipKey) {
    if (pressedPointer !== null || pendingUnitClick !== null ||
        (activeMode() === "lineage" && tipKey === selected)) {
      hideTooltip();
      return;
    }
    const placed = layoutData?.placedMap.get(tipKey);
    const stage = $("#topology");
    const tip = $("#kg-tooltip");
    if (!placed || !stage || !tip) return;
    if (tooltipNodeId === tipKey && tip.classList.contains("is-visible")) return;
    clearTimeout(tooltipTimer);
    tooltipNodeId = tipKey;
    tooltipTimer = setTimeout(() => {
      if (dragState?.moved || !layoutData?.placedMap.get(tipKey)) return;
      const n = placed.node;
      const meta = nodeSubtitleAndChip(n);
      const cx = stageW / 2 + pan.x + placed.x * zoom;
      const topY = stageH / 2 + pan.y + (placed.y - placed.h / 2) * zoom;
      const botY = stageH / 2 + pan.y + (placed.y + placed.h / 2) * zoom;
      const clampedX = Math.max(150, Math.min(stageW - 150, cx));
      const showBelow = topY < 84;
      tip.style.left = `${clampedX.toFixed(1)}px`;
      tip.style.top = `${(showBelow ? botY : topY).toFixed(1)}px`;
      tip.classList.toggle("is-below", showBelow);
      const extraDesc = n.kind === "jar" ? n.path || meta.sub : n.question || meta.sub;
      const hintLine =
        activeMode() === "ego" && placed.id !== graph.center?.id
          ? "单击看属性 · 双击设为新透视中心"
          : n.kind === "unit"
            ? "单击高亮链路 · 双击打开详情"
            : "点击高亮关联与检视详情";
      tip.innerHTML = `<strong>${html(n.label)}</strong>
        ${extraDesc ? `<span>${html(extraDesc)}</span>` : ""}
        <small>${html(hintLine)}</small>`;
      tip.setAttribute("aria-hidden", "false");
      tip.classList.add("is-visible");
    }, 380);
  }

  function cancelUnitClick() {
    clearTimeout(pendingUnitClick);
    pendingUnitClick = null;
  }

  // Node clicks do not capture the pointer. Release even outside the SVG.
  function releasePointer(e) {
    if (e?.pointerId != null && e.pointerId !== pressedPointer) return;
    pressedPointer = null;
    if (e?.type !== "pointerup") {
      dragState = null;
      $("#kg-svg")?.classList.remove("is-panning");
    }
  }
  window.addEventListener("pointerup", releasePointer, true);
  window.addEventListener("pointercancel", releasePointer, true);
  window.addEventListener("blur", releasePointer);

  function bindCanvasEvents() {
    const svg = $("#kg-svg");
    if (!svg) return;

    svg.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      pressedPointer = e.pointerId;
      hideTooltip();
      if (e.target.closest(".kg-node, .kg-gate-hit, .kg-pager-hit")) return;
      dragState = { x: e.clientX, y: e.clientY, startPan: { ...pan }, moved: false, id: e.pointerId };
      svg.setPointerCapture?.(e.pointerId);
    });

    svg.addEventListener("pointermove", (e) => {
      if (dragState) {
        const dx = e.clientX - dragState.x;
        const dy = e.clientY - dragState.y;
        if (!dragState.moved && Math.hypot(dx, dy) > 4) {
          dragState.moved = true;
          svg.classList.add("is-panning");
        }
        if (dragState.moved) {
          pan = { x: dragState.startPan.x + dx, y: dragState.startPan.y + dy };
          applyCameraTransform(false);
        }
        return;
      }
      const nodeEl = e.target.closest("[data-vertex], [data-jump-target], [data-overflow-parent]");
      if (nodeEl) {
        const key =
          nodeEl.dataset.vertex ||
          (nodeEl.dataset.overflowParent ? `overflow:${nodeEl.dataset.overflowParent}` : "");
        if (key) scheduleTooltip(key);
        else hideTooltip();
      } else {
        hideTooltip();
      }
    });

    const endDrag = () => {
      if (!dragState) return;
      if (dragState.moved) {
        suppressClick = true;
        setTimeout(() => (suppressClick = false), 40);
      }
      svg.classList.remove("is-panning");
      dragState = null;
    };
    svg.addEventListener("pointerup", endDrag);
    svg.addEventListener("pointercancel", endDrag);
    svg.addEventListener("pointerleave", () => {
      if (!dragState) hideTooltip();
    });

    svg.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        if (e.buttons || pressedPointer !== null || pendingUnitClick !== null ||
            $("#topology")?.getAttribute("aria-busy") === "true") return;
        const rect = svg.getBoundingClientRect();
        const ax = e.clientX - rect.left;
        const ay = e.clientY - rect.top;
        const factor = e.deltaY < 0 ? 1.1 : 1 / 1.1;
        setZoom(zoom * factor, ax, ay, false);
      },
      { passive: false },
    );
  }

  /* =========================================================
     Right Editorial Inspector (De-Hashed + Tech Receipt Fold)
     ========================================================= */
  function renderCatalogOverflowInspector(parentId) {
    const tree = graph?.catalog_tree;
    const parentNode = tree?.nodes?.[parentId];
    const box = $("#inspect");
    if (!box || !tree || !parentNode) return;
    const allIds = catalogPriorityChildren(tree, parentId);
    const q = catalogMoreFilter.trim().toLowerCase();
    const visibleItems = allIds
      .map((id) => tree.nodes[id])
      .filter((n) => n && (!q || n.label.toLowerCase().includes(q) || (n.code || "").toLowerCase().includes(q)));

    box.innerHTML = `
      <div class="kg-insp-head">
        <div>
          <span class="kg-insp-eyebrow">目录展开筛选</span>
          <h2>${html(parentNode.label)} · 共 ${allIds.length} 项</h2>
        </div>
        <button type="button" class="kg-icon-btn" data-graph="toggle-inspector" title="收起检视器">${icon("close")}</button>
      </div>
      <div class="kg-insp-filter-box">
        <input type="search" id="kg-more-filter" value="${html(catalogMoreFilter)}" placeholder="输入关键字筛选此分支下的子项…" />
      </div>
      <div class="kg-more-list">
        ${visibleItems
          .map(
            (item) => `<button type="button" class="kg-more-row" data-vertex="${html(item.id)}">
              ${icon(iconKeyForKind(item))}
              <span><strong>${html(item.label)}</strong><small>${html(nodeSubtitleAndChip(item).sub)}</small></span>
              ${icon("arrow")}
            </button>`,
          )
          .join("") || '<p class="empty">没有匹配的子项</p>'}
      </div>`;
    const input = $("#kg-more-filter");
    if (input) {
      input.focus();
      input.oninput = () => {
        catalogMoreFilter = input.value;
        renderCatalogOverflowInspector(parentId);
      };
    }
  }

  function lineageCards(list) {
    return list
      .map((l) => {
        const pathInfo = l.jar_path ? `<p class="kg-tech-line">制品路径：<code>${html(l.jar_path)}</code></p>` : "";
        return `<div class="kg-receipt-card">
          <h4>溯源起点 · ${html(l.anchor)}</h4>
          ${pathInfo}
          <dl class="kg-receipt-dl">${l.calls
            .map(
              (c) =>
                `<dt>偏移 #${c.offset}</dt><dd>${html(c.caller)} → ${html(c.callee)}（层深 ${c.wrapper_depth}，类摘要 ${html(c.class_sha256.slice(0, 12))}）</dd>`,
            )
            .join("")}
            <dt>制品校验</dt><dd>JAR SHA-256 ${html(l.jar_sha256.slice(0, 16))}… · 跳过未知调用 ${l.skipped} 处</dd>
          </dl>
        </div>`;
      })
      .join("");
  }

  function lineage(l) {
    return lineageCards([l]);
  }

  const formatMapping = (m) => `${m.field} ${m.role === "input" ? "←" : "→"} ${m.model}.${m.column}`;

  const specs = (ir, scanned = false) => [
    ["取数规约", ir.access || "待提取"],
    ["修补规约", ir.repair || (scanned ? "未定稿，见扫描恢复的规则" : "待提取")],
    ["计算与组装", ir.assembly || (scanned ? "未定稿，见扫描恢复的规则" : "待提取")],
    ["调用与契约", (ir.tools || []).map((t) => `${t.provider} / ${t.name}`).join("、") || "手工编写（无外部引用）"],
    ["字段映射", (ir.mappings || []).map(formatMapping).join("\n") || "待映射"],
  ];

  async function openUnitDetail(n) {
    if (!n) return;
    captureReturnContext(viewModes[activeMode()] || "业务知识图谱");
    const hasIr = Boolean(n.logic_ir || n.has_ir || n.draft || (graph.center?.id === n.id && graph.center?.logic_ir));
    if (hasIr) {
      await studio.open(n);
    } else {
      location.hash = "#s07";
    }
  }

  const catalogBasis = { cited: "推断已引用", matched: "目录匹配", posthoc: "推断后匹配", compared: "独立目录核对" };
  let inspectorRequest = 0;

  function renderInspector(n, detail = null) {
    const requestId = ++inspectorRequest;
    const box = $("#inspect");
    if (!box) return;
    if (!n) {
      box.innerHTML = `<div class="kg-insp-empty"><p>请在左侧点击任意节点查看详情与关联关系。</p></div>`;
      return;
    }

    const kind = n.kind;
    const isEntity = Boolean(columns[kind]);
    const tok = entityVisualTokens(n, true);
    const kindName = columns[kind]?.[1] || nodeSubtitleAndChip(n).chip;
    const hub = detail?.hub || (graph.hub && graph.center?.id === n.id ? graph.hub : null);
    if (!hub && !detail && (n.draft || n.catalog_ref)) {
      // Load the selected node without moving the diagram or changing its center.
      fetchJson("/api/graph/view", {
        mode: "focus", focus: n.id, scope: page === "graph" ? state.scope : "all",
      }).then(view => {
        if (requestId === inspectorRequest && view.center?.id === n.id) renderInspector(view.center, view);
      }).catch(() => {
        if (requestId === inspectorRequest) notify("未能读取目录关联，请重新选择节点。", "error");
      });
    }
    const isEgoNonCenter = activeMode() === "ego" && graph.center?.id && graph.center.id !== n.id && isEntity;
    const isPinned = pinnedIds.includes(n.id);

    let statusBadge = "";
    let actions = "";
    let techReceiptHtml = "";
    let bodyCards = "";
    let extraSections = "";

    const renderJumpChips = (sectionTitle, items, cls = "", subFn = null) => {
      if (!items?.length) return "";
      return `<div class="kg-insp-sec">
        <h3>${html(sectionTitle)}</h3>
        <div class="kg-jump-list">${items
          .map((item) => {
            const sub = subFn ? subFn(item) : item.code || "";
            return `<button type="button" class="kg-jump-chip ${cls}" data-vertex="${html(item.id)}" title="${html(item.label)}">
              ${icon(columns[item.kind]?.[0] || "layers")}
              <span>${html(item.label)}</span>
              ${sub ? `<small>${html(sub)}</small>` : ""}
            </button>`;
          })
          .join("")}</div>
      </div>`;
    };

    if (kind === "unit") {
      const ir = n.logic_ir || (graph.center?.id === n.id ? graph.center.logic_ir : null);
      const hasIr = Boolean(ir || n.has_ir || n.draft);
      const orig = n.origin || hub?.origin || "distilled";
      statusBadge =
        n.scope === "fixture"
          ? epistemicBadge("synthetic", "合成示例")
          : orig === "authored"
            ? epistemicBadge("verified", "手工编写")
            : orig === "contract"
              ? epistemicBadge("knowledge", "知识契约")
              : epistemicBadge("gap", "JAR 识别");

      const bodyItems = [
        ["业务编号", n.code || "—"],
        ["来源形态", originLabels[orig] || "业务单元"],
        ["业务分组", n.group_source === "explicit" ? n.group : "未划分分组"],
        ["规则版本", `${n.version || "—"}`],
      ];
      bodyCards = `<div class="kg-kv-grid">${bodyItems
        .map(([k, v]) => `<div class="kg-kv"><span>${html(k)}</span><strong>${html(v)}</strong></div>`)
        .join("")}</div>`;

      if (n.question && !hub?.review_sheet) {
        bodyCards += `<div class="kg-question-box">${html(n.question)}</div>`;
      }
      if (ir) {
        bodyCards += `<div class="kg-insp-sec"><h3>Logic IR 规约</h3><div class="kg-ir-list">
          ${[
            ["取数规约", ir.access],
            ["修补规约", ir.repair],
            ["计算与组装", ir.assembly],
            ["调用与契约", (ir.tools || []).map((t) => `${t.provider} / ${t.name}`).join("，") || "手工编写（无外部引用）"],
            ["字段映射", (ir.mappings || []).map((m) => `${m.field} ${m.role === "input" ? "←" : "→"} ${m.model}.${m.column}`).join("；") || "暂未映射"],
          ]
            .map(([k, v]) => `<div class="kg-ir-item"><span>${html(k)}</span><p>${html(v)}</p></div>`)
            .join("")}
        </div></div>`;
      }

      if (hub?.kind === "unit") {
        if (hub.derived) {
          const proof = hub.derived;
          const formulas = proof.formulas.map(f =>
            `<p class="kg-return-formula"><b>@${f.offset}</b> ${html(f.formula)}</p>`).join("");
          const sub = v => `候选 #${v.candidate_id} · 调用点 #${v.site} · @${v.offset}`;
          bodyCards += `<div class="kg-insp-sec kg-value-flow"><h3>扫描恢复 · 候选 #${proof.candidate}</h3>
            ${discoveryPanel(proof)}${readerPanel(proof)}${setPanel(proof)}${functionPanel(proof)}${statePanel(proof)}${observationPanel(proof)}${catalogPanel(proof)}${queryPanel(proof.query)}
            ${formulas || "<p>入口返回值未恢复，不能推定计算方式。</p>"}
            <p>报告 ${html(proof.report.slice(0,12))} · 静态证据，未获执行授权</p>
            ${["values", "combined"].includes(graph.unit_view)
              ? renderJumpChips("本单元使用的返回值 (" + hub.total_value_inputs + ")", hub.value_inputs, "is-value", sub)
                + renderJumpChips("使用本单元结果 (" + hub.total_value_users + ")", hub.value_users, "is-value", sub)
              : ""}</div>`;
        }
        if (hub.review_sheet) {
          bodyCards = reviewSheet(hub.review_sheet) +
            `<details class="kg-receipt"><summary>查看 Logic IR、扫描与模型依据</summary>${bodyCards}</details>`;
        }
        if (hub.catalog_models?.length) {
          extraSections += `<div class="kg-insp-sec kg-catalog-links"><h3>候选业务对象与字段</h3>
            ${hub.catalog_models.map(m => `<button type="button" class="kg-jump-chip is-candidate" data-vertex="${html(m.id)}">
              <b>${html(m.label)}</b> · ${html(catalogBasis[m.basis])}
              <small>${html(m.catalog_fields.join("、") || "无字段证据")}</small>
              ${(m.metrics || []).map(v => `<small class="kg-metric-proof">合成核对 · ${html(fieldRole[v.role] || v.operand)}[${v.column}] · ${html(v.field)}（${html(v.unit)}）<br>${html(v.code)} · @${v.offset}</small>`).join("")}
              ${(m.attributes || []).map(a => `<small class="kg-metric-proof">合成字段 · ${html(fieldRole[a.role])} · ${html(a.field)}[${a.column}]<br>${html(a.code)} · @${a.offset}</small>`).join("")}
              <small>调用点 ${html(m.sites.map(i => "#" + i).join("、"))} · 目录 ${html(m.catalog_ref.slice(0,8))}</small>
            </button>`).join("")}
            <p>目录字段仅供核对。合成核对不确认生产指标或计算方向。</p></div>`;
        } else if (n.draft && n.origin === "distilled") {
          extraSections += '<div class="kg-question-box">没有可追溯的目录匹配，业务对象和指标待核。</div>';
        }
        extraSections += renderJumpChips(`关联算子与调用 (${hub.total_tools})`, hub.tools, "is-tool", (t) => t.jar?.label || t.module || "");
        extraSections += renderJumpChips("输入来源模型", hub.input_models, "is-model", (m) => (m.columns || []).join(","));
        extraSections += renderJumpChips(
          "输出目标模型",
          hub.output_models,
          hub.output_models.some((m) => m.role === "candidate") ? "is-candidate" : "is-model",
          (m) => (m.columns || []).join(","),
        );
        if (hub.peers?.items?.length) {
          extraSections += renderJumpChips(`同组单元 · ${hub.peers.group}`, hub.peers.items, "", (u) => u.code);
        }
      }

      const techTools = ir?.tools?.filter((t) => t.lineage).map((t) => t.lineage) || [];
      techReceiptHtml = `<details class="kg-receipt">
        <summary>技术溯源与校验指纹</summary>
        <div class="kg-receipt-list">
          <div class="kg-receipt-card"><dl class="kg-receipt-dl">
            <dt>修订摘要</dt><dd>${html(n.revision || "—")}</dd>
            <dt>未知事项</dt><dd>${html((n.unknowns || []).join("；") || "无")}</dd>
          </dl></div>
          ${techTools.length ? lineageCards(techTools) : ""}
        </div>
      </details>`;

      actions = hasIr
        ? `<button type="button" class="kg-btn-compact is-primary" data-graph="open">${icon("edit")}<span>${n.draft ? "进入单元详情 / 编辑" : "查看示例详情"}</span></button>`
        : `<button type="button" class="kg-btn-compact" data-graph="goto-s07">${icon("shield")}<span>进入 S07 详情</span></button><button type="button" class="kg-btn-compact is-primary" data-graph="fork">${icon("copy")}<span>复制为可编辑草稿</span></button>`;
      if (n.draft && (hub?.derived || n.origin === "distilled"))
        actions += `<button type="button" class="kg-btn-compact" data-graph="ast">${icon("branch")}<span>表达式 AST</span></button>`;
      if (n.draft && hub?.derived)
        actions += `<button type="button" class="kg-btn-compact" data-graph="checks">${icon("check")}<span>证据核验</span></button>`;
    } else if (kind === "jar") {
      statusBadge = epistemicBadge("gap", n.path_source === "explicit" ? "已登记制品" : "应用制品包");
      bodyCards = `<div class="kg-kv-grid">
        <div class="kg-kv"><span>制品简名</span><strong>${html(n.label)}</strong></div>
        <div class="kg-kv"><span>规模统计</span><strong>${n.module_count ?? 0} 模块 · ${n.tool_count || 0} 关联项</strong></div>
      </div>
      <div class="kg-question-box">完整制品路径：${html(n.path || "未登记完整路径")}</div>`;
      if (!n.tool_count && hub?.calls?.length) bodyCards += `<div class="kg-question-box">当前包未定位独立算子或取数实现。可在关系透视查看跨包调用。</div>`;
      for (const call of hub?.calls || []) {
        extraSections += `<details class="kg-receipt"><summary>${call.source === n.id ? "调用" : "被调用于"} ${html(call.peer)} · ${call.sites.length} 处</summary>
          <div class="kg-receipt-list">${call.sites.map(s => `<div class="kg-receipt-card"><dl class="kg-receipt-dl">
          <dt>${html(s.basis)} · @${s.offset}</dt><dd>${html(s.caller)} → ${html(s.callee)}</dd></dl></div>`).join("")}
          <div class="kg-receipt-card">扫描报告 ${html(call.report)}</div></div></details>`;
      }
      if (hub?.kind === "jar" && hub.modules?.length) {
        extraSections += `<div class="kg-insp-sec"><h3>Java 包模块 (${hub.total_modules})</h3><div class="kg-mod-list">${hub.modules
          .map(
            (mod) => `<div class="kg-mod-card">
              <div class="kg-mod-head"><strong>${html(mod.module)}</strong><span>${mod.tool_count} 关联项 · ${mod.unit_count} 单元</span></div>
              <div class="kg-jump-list">${(mod.tools || [])
                .map((t) => `<button type="button" class="kg-jump-chip is-tool" data-vertex="${html(t.id)}">${icon("bolt")}<span>${html(t.label)}</span></button>`)
                .join("")}</div>
            </div>`,
          )
          .join("")}</div></div>`;
      }
      techReceiptHtml = `<details class="kg-receipt">
        <summary>技术溯源与校验指纹</summary>
        <div class="kg-receipt-list">
          <div class="kg-receipt-card"><dl class="kg-receipt-dl">
            <dt>JAR SHA-256</dt><dd>${html(n.sha256 || n.code || "—")}</dd>
          </dl></div>
          ${graph.lineages?.length ? lineageCards(graph.lineages.slice(0, 4)) : ""}
        </div>
      </details>`;
      actions = btn("import", "导入此 JAR 新候选", "upload");
    } else if (kind === "tool") {
      statusBadge = n.contract ? epistemicBadge("knowledge", "本地契约") : epistemicBadge("gap", nodeSubtitleAndChip(n).chip);
      const jarLabel = hub?.jars?.[0]?.label || (n.static ? "JAR 制品" : "无静态 JAR");
      bodyCards = `<div class="kg-kv-grid">
        <div class="kg-kv"><span>所属制品</span><strong>${html(jarLabel)}</strong></div>
        <div class="kg-kv"><span>Java 模块</span><strong>${html(n.module || n.code || "—")}</strong></div>
      </div>`;
      if (hub?.kind === "tool") {
        extraSections += renderJumpChips("来源制品", hub.jars, "", (j) => Object.keys(j.roles || {}).join(" / ") || `${j.module_count || 1} 模块`);
        for (const grp of hub.unit_groups || []) {
          extraSections += renderJumpChips(`编排的单元 · ${grp.group} (${grp.count})`, grp.items, "", (u) => u.code);
        }
        extraSections += renderJumpChips("间接关联数据模型", hub.models, "is-model");
      }
      techReceiptHtml = `<details class="kg-receipt">
        <summary>技术溯源与校验指纹</summary>
        <div class="kg-receipt-list">
          <div class="kg-receipt-card"><dl class="kg-receipt-dl">
            <dt>提供方编码</dt><dd>${html(n.code || "—")}</dd>
            <dt>修订指纹</dt><dd>${html(n.revision || "—")}</dd>
          </dl></div>
          ${n.tool?.lineage ? lineageCards([n.tool.lineage]) : ""}
        </div>
      </details>`;
      if (n.operator_kind === "calculation") {
        const b = hub?.boundary;
        bodyCards = `<div class="kg-question-box">${html(n.code)} · ${b?.call != null ? "辅助方法 @" + b.call : "入口方法"}<br>${html(n.entry)}<br>内置模型推测，未验证、未发布。</div>
          ${b ? `<div class="kg-insp-sec"><h3>规则与边界</h3>
          <p>${html(b.basis || b.name)}</p>
          ${b.inputs ? `<p>输入 · ${html(b.inputs)}</p><p>输出 · ${html(b.output)}</p>` : ""}
          <p>${html(b.formula)}</p><p class="query-gap">${html(b.gap || "")}</p></div>` : ""}`;
        extraSections += renderJumpChips("所在单元的调用链（不计入实现归属）", hub?.context, "", j => Object.keys(j.roles).join(" / "));
        techReceiptHtml = `<details class="kg-receipt"><summary>实现与依赖方法</summary><div class="kg-receipt-list">
          ${[...(hub?.jars || []), ...(hub?.context || [])].map(j => `<div class="kg-receipt-card"><dl class="kg-receipt-dl">${Object.entries(j.roles || {}).map(([role, methods]) =>
            `<dt>${html(j.label)} · ${html(role)}</dt><dd>${methods.map(html).join("<br>")}</dd>`).join("")}</dl></div>`).join("")}
          <div class="kg-receipt-card">扫描报告 ${html(n.report)}</div></div></details>`;
      }
      if (n.tool) {
        actions = `<button type="button" class="kg-btn-compact is-primary" data-graph="promote">${icon("plus")}<span>引用此项创建单元草稿</span></button>`;
      }
    } else if (kind === "model") {
      statusBadge = n.candidate ? epistemicBadge("gap", "候选数据表") : epistemicBadge("knowledge", "逻辑数据模型");
      const wTotal = hub?.kind === "model" ? hub.writers?.total || 0 : 0;
      const rTotal = hub?.kind === "model" ? hub.readers?.total || 0 : 0;
      bodyCards = `<div class="kg-kv-grid">
        <div class="kg-kv"><span>模型域</span><strong>${html(n.namespace || "默认域")}</strong></div>
        <div class="kg-kv"><span>读写覆盖</span><strong>写入 ${wTotal} · 读取 ${rTotal}</strong></div>
      </div>
      <div class="kg-question-box">${n.candidate ? "当前为静态候选表线索，仍需样本对拍核验真实物理表与权限。" : "逻辑字段映射模型，可切换到「关系透视 · 2 跳深钻」追踪上下游共享链路。"}</div>`;
      if (n.catalog_ref) {
        statusBadge = epistemicBadge("gap", "候选业务对象");
        bodyCards = `<div class="kg-question-box">${n.catalog_origin === "sqlite_snapshot" ? "电科院历史目录投影" : "目录快照"} ${html(n.catalog_ref.slice(0, 12))} · ${html(n.code)}
          <p>候选字段 · ${html(n.catalog_fields.join("、") || (n.catalog_origin ? "未找到唯一同名列" : "未提供"))}</p>
          仅表示对象关联线索。未确认具体指标、读写方向或执行权限。</div>`;
        extraSections += renderJumpChips("关联单元（待核）", hub?.catalog_units, "is-candidate",
          u => [[...new Set((u.attributes || []).map(a => a.code))].join("、"), (u.metrics || []).map(v => "合成 · " + v.code + " " + v.unit).join("、"), catalogBasis[u.basis], u.sites.map(i => "#" + i).join("、")].filter(Boolean).join(" · "));
      }
      if (hub?.kind === "model") {
        for (const grp of hub.writers?.groups || []) {
          extraSections += renderJumpChips(`写入单元 · ${grp.group} (${grp.count})`, grp.items, "", (u) => u.code);
        }
        for (const grp of hub.readers?.groups || []) {
          extraSections += renderJumpChips(`读取单元 · ${grp.group} (${grp.count})`, grp.items, "", (u) => u.code);
        }
      }
      techReceiptHtml = `<details class="kg-receipt">
        <summary>技术溯源与标识</summary>
        <div class="kg-receipt-list"><div class="kg-receipt-card"><dl class="kg-receipt-dl">
          <dt>模型标识</dt><dd>${html(n.code || n.label)}</dd>
        </dl></div></div>
      </details>`;
    } else {
      // Directory root / hub / group / module / namespace
      const childIds = graph.catalog_tree?.children?.[n.id] || [];
      const childItems = childIds.slice(0, 12).map((cid) => nodeLookup.get(cid)).filter(Boolean);
      statusBadge = epistemicBadge("knowledge", kindName);
      bodyCards = `<div class="kg-kv-grid">
        <div class="kg-kv"><span>目录类型</span><strong>${html(kindName)}</strong></div>
        <div class="kg-kv"><span>下级子项</span><strong>${childIds.length} 项</strong></div>
      </div>`;
      extraSections = renderJumpChips("下级列表", childItems, "", (c) => nodeSubtitleAndChip(c).chip);
    }

    const pinBtn = isEntity
      ? `<button type="button" class="kg-icon-btn ${isPinned ? "is-active" : ""}" data-graph="pin:${html(n.id)}" title="${isPinned ? "取消钉选" : "钉选到常用足迹"}" aria-pressed="${isPinned}">${icon("lock")}</button>`
      : "";
    const closeBtn = page === "graph" ? `<button type="button" class="kg-icon-btn" data-graph="toggle-inspector" title="收起检视器">${icon("close")}</button>` : "";
    const focusCenterBtn = isEgoNonCenter
      ? `<button type="button" class="kg-btn-compact" data-graph="set-ego:${html(n.id)}">${icon("graph")}<span>设为透视中心</span></button>`
      : "";

    box.innerHTML = `
      <div class="kg-insp-head">
        <div>
          <div class="kg-insp-badges">
            <span class="kg-insp-eyebrow">${html(kindName)}</span>
            ${statusBadge}
          </div>
          <h2>${html(n.label)}</h2>
        </div>
        <div class="kg-insp-head-btns">${pinBtn}${closeBtn}</div>
      </div>
      <div class="kg-insp-body">
        ${actions || focusCenterBtn ? `<div class="kg-insp-actions">${actions}${focusCenterBtn}</div>` : ""}
        ${bodyCards}
        ${extraSections}
        ${techReceiptHtml}
      </div>`;
    if (hub?.review_sheet || n.operator_kind === "calculation") {
      const action = document.createElement("button");
      action.className = "kg-btn-compact is-primary";
      action.textContent = "转换为 MCP 工具";
      action.type = "button";
      action.onclick = () => openConversion(n.id);
      box.querySelector(".kg-insp-body").prepend(action);
    }
    box.style.setProperty("--insp-accent", tok.bar);
  }

  /* =========================================================
     Selection & Actions
     ========================================================= */
  function toggleCatalogGate(gid) {
    const tree = graph?.catalog_tree;
    if (!tree) return;
    const depth = Math.max(0, catalogAncestors(gid).length - 1);
    const wasExp = !catalogCollapsed.has(gid) && (catalogExpanded.has(gid) || depth <= 1);
    if (wasExp) {
      catalogExpanded.delete(gid);
      catalogCollapsed.add(gid);
    } else {
      catalogCollapsed.delete(gid);
      catalogExpanded.add(gid);
    }
    selected = gid;
    draw({ anchorId: gid });
  }

  async function handleNodeClick(id, onCanvas) {
    catalogMoreParent = "";
    catalogMoreFilter = "";
    const m = activeMode();
    if (page !== "graph") {
      selected = id;
      state.focus = id;
      await loadView();
      return;
    }

    const now = Date.now();
    const isDoubleClick = id === lastClickId && now - lastClickAt < 450;
    cancelUnitClick();
    if (isDoubleClick) {
      lastClickId = "";
      lastClickAt = 0;
      const n = nodeLookup.get(id);
      if (m === "ego" && id !== graph?.center?.id && n && columns[n.kind]) {
        pushTrail(id, "ego");
        pendingFit = true;
        await loadView({ fit: true });
        return;
      }
      if (n?.kind === "unit") {
        await openUnitDetail(n);
        return;
      }
      if (m === "catalog" && (graph?.catalog_tree?.children?.[id]?.length || 0) > 0) {
        toggleCatalogGate(id);
        return;
      }
    }
    lastClickId = id;
    lastClickAt = now;

    if (m === "ego") {
      // CAPSTONE Ego rule: single-clicking neighbor NEVER jumps or swaps egoCenter!
      selected = id;
      draw({ preserveCamera: true });
      return;
    }

    if (m === "catalog") {
      // Selecting a visible node in Directory Mind Map MUST preserve tree layout & camera without jumping!
      selected = id;
      draw({ preserveCamera: true });
      return;
    }

    const card = onCanvas && layoutData?.placedMap.get(id);
    const anchor = card ? { id, row: card.row, startY: card.startY, columns: {} } : null;
    if (anchor) {
      for (const p of layoutData.placedNodes) {
        (anchor.columns[p.node.kind] ??= [])[p.row] = p.id;
      }
    }
    // Keep the original unit under the pointer for a second click.
    if (nodeLookup.get(id)?.kind === "unit" && id !== selected) {
      clearTimeout(timer);
      pendingUnitClick = setTimeout(() => focusLineage(id, anchor), 240);
      return;
    }
    await focusLineage(id, anchor);
  }

  async function focusLineage(id, anchor = null) {
    hideTooltip();
    if (id !== state.focus) pushTrail(id);
    state.jar_page = state.tool_page = state.unit_page = state.model_page = 0;
    state.focus_pages = anchor
      ? Object.fromEntries(Object.entries(graph.columns).map(([kind, col]) => [kind, col.page || state.focus_pages?.[kind] || 0]))
      : {};
    state.query = "";
    state.results = 0;
    if ($("#find-node")) $("#find-node").value = "";
    if ($("#kg-search-clear")) $("#kg-search-clear").hidden = true;
    await loadView({ selectId: id, lineageAnchor: anchor, lineageTop: !anchor });
  }

  async function jumpToEntity(targetId) {
    catalogMoreParent = "";
    catalogMoreFilter = "";
    if (activeMode() === "catalog") {
      selected = targetId;
      ensureCatalogPathExpanded(targetId);
      draw({ ensureId: targetId });
      return;
    }
    if (activeMode() === "lineage") return focusLineage(targetId);
    pushTrail(targetId);
    await loadView();
  }

  function jump(param, number) {
    state[param] = number;
    loadView();
  }

  function operatorReviewButton() {
    return `<button class="kg-review-btn" type="button" data-graph="operators" aria-haspopup="dialog">
      ${icon("bolt")}蒸馏结果 <strong id="kg-operator-count">…</strong></button>`;
  }

  function releasePager(part, field, pages) {
    if (part.pages <= 1) return "";
    const button = (label, to) => {
      const next = { ...pages, [field]: to };
      return `<button type="button" class="btn" data-graph="operators:${next.results}:${next.unit_page}:${next.left}:${field}" ${to < 0 || to >= part.pages ? "disabled" : ""}>${label}</button>`;
    };
    return `<div class="actions">${button("上一页", part.page - 1)}
      <span>${part.page+1} / ${part.pages}</span>${button("下一页", part.page + 1)}</div>`;
  }

  function exampleJson(value, indent = "") {
    const flat = JSON.stringify(value);
    if (value == null || typeof value !== "object" || flat.length < 46) return flat;
    const array = Array.isArray(value);
    const next = indent + "  ";
    const items = Object.entries(value).map(([key, v]) =>
      next + (array ? "" : JSON.stringify(key) + ": ") + exampleJson(v, next));
    return (array ? "[" : "{") + "\n" + items.join(",\n") + "\n" + indent + (array ? "]" : "}");
  }

  function releaseCard(row, pages) {
    const short = ref => html(ref.slice(0, 12));
    const {condition, projection} = row.roles;
    const sources = row.origins.items.map(source => {
      const refs = source.receipts.map(t => `<li><b>${t.source === "synthetic" ? "合成输入" : "SQLite 历史副本"}</b>
        <span>应用 ${t.cases} 组 · MCP 成功 ${t.confirmed} 次，按预期拒绝 ${t.rejected} 次</span>
        <code>${short(t.revision)}</code>
        ${t.collisions ? `<small>合成反例 · 检出 ${t.collisions} 组显示文本相同、标识列表不同的结果</small>` : ""}
        ${t.direct_cases ? `<small>Python 直测 · ${t.direct_cases} 组与字典编码反查一致</small>` : ""}
        ${t.projection_checked ? "<small>拼接前的标识按原顺序逐项核对一致</small>" : ""}</li>`).join("");
      return `<section class="kg-review-source">
        <h4>${html(source.title)}</h4>
        <code>${html(source.entry)}</code>
        <ul class="kg-review-receipts">${refs}</ul>
        <div class="actions">
          <button class="btn" data-graph="operator-ast:${html(source.draft)}">表达式 AST</button>
          <button class="btn primary" data-graph="operator-checks:${html(source.draft)}">证据核验 ${icon("arrow")}</button>
        </div></section>`;
    }).join("");
    return `<article class="kg-review-card" data-release="${html(row.revision)}">
      <div class="kg-review-head"><b>隔离 MCP 验证</b><span>未发布</span></div>
      <h3>${html(row.name)}</h3>
      <p>按整数 ${html(row.definition.input.unit)} 等值筛选已提供的行，输出标识，保留顺序和重复项。</p>
      <div class="kg-review-pair">
        <div>条件 · ${html(condition.field)}<code>${html(condition.code)}</code></div>
        <div>输出 · ${html(projection.field)}<code>${html(projection.code)}</code></div>
      </div>
      ${row.python_example ? `<details class="kg-review-python">
        <summary>直接使用 Python 算子 · 合成行</summary>
        <p>把已核对的 akg_line_selector.py 放入现有工具项目。直接导入只用标准库，无需启动 MCP 子进程。</p>
        <div class="kg-review-head"><b>Python 3.12</b>
          <button class="btn" type="button" data-graph="copy-operator-python">复制示例</button></div>
        <pre>${html(row.python_example)}</pre>
        <p>示例使用整数千伏值。电压等级编码须由取数方先按字典换算。</p>
      </details>` : ""}
      ${row.example ? `<details class="kg-review-example">
        <summary>隔离 MCP 调用示例 · 合成行</summary>
        <p>用 110 kV 筛选四条输入。第二条不匹配，两个 Z 都保留。示例只供阅读。</p>
        <div class="kg-review-head"><b>tools/call · params</b>
          <button class="btn" type="button" data-graph="copy-operator-params">复制请求参数</button></div>
        <pre>${html(exampleJson(row.example.params))}</pre>
        <b>structuredContent</b>
        <pre>${html(exampleJson(row.example.structuredContent))}</pre>
      </details>` : ""}
      <details class="kg-review-ids"><summary>工具修订 ${short(row.revision)}</summary>
        <dl>${[["算子",row.operator],["候选修订",row.candidate],["工具修订",row.revision],["归档",row.archive],
          ...(row.module_sha256 ? [["Python 模块 SHA-256",row.module_sha256]] : [])].map(([k,v]) =>
          `<dt>${k}</dt><dd><code>${html(v)}</code></dd>`).join("")}</dl>
      </details>${sources}${releasePager(row.origins,"left", pages)}
    </article>`;
  }

  async function openOperators(results = 0, unit_page = 0, left = 0, changed = "") {
    const pages = {results, unit_page, left};
    const scope = page === "graph" ? state.scope : "all";
    modal("算子蒸馏结果", '<div id="operator-releases" aria-live="polite">正在核对回执…</div>', "operator-reviews");
    const target = $("#operator-releases");
    try {
      const data = await fetchJson("/api/graph/view", { mode: "operators", scope, ...pages });
      if (!target.isConnected || !dialog.open) return;
      const releases = data.releases;
      const counts = [[data.reviewed_units, "已筛查单元"], [data.operators, "隔离算子"], [data.revisions, "工具修订"]];
      const reasons = {keyed_update:"按键更新", requires_other_units:"依赖其他单元", set_membership:"集合筛选与合并",
        aggregation:"聚合计算", outside_selected_signature:"入参与返回类型不符", formatting:"仅格式转换", outside_template:"字段角色不符", missing_receipt:"缺少独立回执", release_conflict:"归档或候选冲突", trial_difference:"运行对照有差异"};
      const gaps = data.deferred.items.map(t => `<li>
        <button type="button" data-graph="operator-checks:${html(t.draft)}">${html(t.title)}</button>
        <span>${html(reasons[t.reason] || "条件或证据不足")}</span></li>`).join("");
      target.innerHTML = `<div class="kg-review-counts">${counts.map(([v,k]) => `<div><strong>${v}</strong><span>${k}</span></div>`).join("")}</div>
        <p class="kg-review-note">${html(scopes[scope])}范围有 ${data.static_calls} 个静态调用节点、${data.contracts} 份本地契约。这里只列出有独立 MCP 回执的算子，同一修订的证据合并展示。</p>
        ${gaps ? `<details class="kg-review-excluded" ${changed === "unit_page" ? "open" : ""}><summary>查看未提取的 ${data.deferred.total} 个单元及原因</summary>
          <ul>${gaps}</ul>${releasePager(data.deferred,"unit_page", pages)}</details>` : ""}
        ${data.conflicts ? `<p role="alert">${data.conflicts} 份修订的归档或候选冲突，已暂缓展示。</p>` : ""}
        ${data.differences ? `<p role="alert">${data.differences} 份修订的运行对照有差异，已暂缓展示。</p>` : ""}
        ${releases.items.map(row => releaseCard(row,pages)).join("") || '<p class="kg-review-empty">当前范围没有完成隔离验证的算子。</p>'}
        ${releasePager(releases,"results", pages)}
        <p class="kg-review-note">仅供复核。历史副本用于提供输入，合成应用参与对照。未连接现场总线，未授予执行权。</p>`;
    } catch (error) {
      target.textContent = "无法读取蒸馏结果，请重新打开核对。";
    }
  }

  function openImport() {
    modal(
      "导入静态调用候选",
      `<div class="form">
        <p class="studio-note">粘贴离线分析器输出的 <code>akg.tool-candidate/1</code> JSON。这里只验证静态调用路径摘要，不执行业务代码。</p>
        <textarea id="import-json" rows="9" placeholder='{"schema":"akg.tool-candidate/1","executable":false,"tool":{...}}'></textarea>
        <p id="import-error" role="alert"></p>
        <div class="actions">
          <button type="button" class="btn" id="fill-sample">填入公开示例</button>
          <button type="button" class="btn primary" id="verify-import">校验并进入单元设计</button>
        </div>
      </div>`,
    );
    $("#fill-sample").onclick = async () => {
      try {
        const doc = await fetchJson("/api/tool-example");
        $("#import-json").value = JSON.stringify(
          { schema: "akg.tool-candidate/1", executable: false, tool: doc.logic_ir.tools[0] },
          null,
          2,
        );
        $("#import-error").textContent = "";
      } catch (e) {
        $("#import-error").textContent = e.message;
      }
    };
    $("#verify-import").onclick = async () => {
      try {
        const payload = JSON.parse($("#import-json").value);
        const tool = await fetchJson("/api/tool-candidate", payload);
        dialog.close();
        captureReturnContext(viewModes[activeMode()]);
        studio.create(tool);
      } catch (e) {
        $("#import-error").textContent = e.message || "JSON 格式无效";
      }
    };
  }

  document.addEventListener("click", async (e) => {
    // 0. Return to graph button on detail pages (#studio / #s07...)
    if (e.target.closest("[data-graph-return]")) {
      returnToGraph();
      return;
    }

    if (zoomMenuOpen && !e.target.closest("#kg-zoom-wrap")) setZoomMenu(false);
    if (searchDropdownOpen && !e.target.closest("#kg-search-wrap")) {
      searchDropdownOpen = false;
      const box = $("#graph-results");
      if (box) box.hidden = true;
    }

    // 1. Catalog overflow "+K 更多…"
    const ovEl = e.target.closest("[data-overflow-parent]");
    if (ovEl && !suppressClick) {
      catalogMoreParent = ovEl.dataset.overflowParent;
      catalogMoreFilter = "";
      inspectorOpen = true;
      $("#kg-root")?.classList.remove("is-inspector-closed");
      renderCatalogOverflowInspector(catalogMoreParent);
      return;
    }

    // 2. Right gate expand/collapse in Directory Mind Map (anchored in-place!)
    const gateEl = e.target.closest("[data-gate]");
    if (gateEl && !suppressClick) {
      toggleCatalogGate(gateEl.dataset.gate);
      return;
    }

    // 3. Jump wing node
    const jumpEl = e.target.closest("[data-jump-target]");
    if (jumpEl && !suppressClick) {
      await jumpToEntity(jumpEl.dataset.jumpTarget);
      return;
    }

    // 4. Pager buttons
    const jumpInput = e.target.closest("[data-jump]");
    if (jumpInput) return;

    // 5. Outline / search / node click
    const vertexEl = e.target.closest("[data-vertex]");
    if (vertexEl && !suppressClick) {
      const vid = vertexEl.dataset.vertex;
      const inSearch = Boolean(e.target.closest("#graph-results"));
      const inOutline = Boolean(e.target.closest("#kg-outline"));
      if (inSearch) {
        searchDropdownOpen = false;
        const box = $("#graph-results");
        if (box) box.hidden = true;
      }
      if (page === "graph" && e.target.closest("#inspect .kg-jump-chip.is-candidate, #inspect .kg-jump-chip.is-value")) {
        if (!vertexEl.classList.contains("is-value")) state.unitView = "auto";
        pushTrail(vid, "ego");
        await loadView({ fit: true });
      } else if (inOutline || inSearch) {
        await jumpToEntity(vid);
      } else {
        await handleNodeClick(vid, Boolean(vertexEl.closest("#kg-svg")));
      }
      return;
    }

    const actionEl = e.target.closest("[data-graph]");
    if (!actionEl) return;
    const rawAction = actionEl.dataset.graph;
    const colonIdx = rawAction.indexOf(":");
    const rest = colonIdx >= 0 ? rawAction.slice(colonIdx + 1) : "";
    const [op, arg, subarg] = rawAction.split(":");

    if (op === "copy-review" || op === "copy-operator-params" || op === "copy-operator-python") {
      const block = actionEl.closest(op === "copy-review" ? ".kg-review-sheet" : "details")?.querySelector("pre");
      if (!block) return;
      try {
        await navigator.clipboard.writeText(block.textContent);
        actionEl.textContent = "已复制";
      } catch {
        block.hidden = false;
        window.getSelection()?.selectAllChildren(block);
        actionEl.textContent = "已选中，请手动复制";
      }
      return;
    }

    if (op === "operators") {
      const [a,b,c,field] = rest.split(":");
      return openOperators(Number(a || 0), Number(b || 0), Number(c || 0), field);
    }
    if (op === "operator-ast" || op === "operator-checks") {
      dialog.close();
      if (page === "graph") captureReturnContext(viewModes[activeMode()]);
      location.hash = (op === "operator-ast" ? "#studio?ast=" : "#studio?checks=") + encodeURIComponent(arg);
      return;
    }
    if (op === "mode" && Object.hasOwn(viewModes, arg)) {
      if (arg === activeMode()) return;
      if (activeMode() === "lineage") {
        savedLineage = { anchor: lineageAnchor, focus: state.focus, scope: state.scope, zoom, pan: { ...pan } };
      }
      state.mode = arg;
      catalogMoreParent = "";
      if (arg === "ego") {
        state.egoCenter = selected || graph?.center?.id || "";
        state.unitView = "auto";
      }
      if (arg === "lineage" && savedLineage?.scope === state.scope && savedLineage.focus === state.focus) {
        zoom = savedLineage.zoom;
        pan = savedLineage.pan;
        await loadView({ lineageAnchor: savedLineage.anchor });
        return;
      }
      pendingFit = true;
      lastViewMode = arg;
      await loadView({ fit: true });
      return;
    }
    if (op === "scope" && Object.hasOwn(scopes, arg)) {
      savedLineage = null;
      state.unitView = "auto";
      state = { ...state, ...blankFilters(), scope: arg, focus: "" };
      if (arg !== "all") state.egoCenter = "";
      pendingFit = true;
      await loadView({ fit: true });
      return;
    }
    if (op === "groupby" && Object.hasOwn(groupByLabels, arg)) {
      state.group_by = arg;
      await loadView({ preserveSelected: true });
      return;
    }
    if (op === "unit-view") {
      const visible = new Set(["values", "resources"].filter(key => graph.unit_view === "combined" || graph.unit_view === key));
      if (visible.has(arg)) visible.delete(arg);
      else visible.add(arg);
      state.unitView = visible.size === 2 ? "combined" : [...visible][0] || "center";
      await loadView({ fit: true });
      return;
    }
    if (op === "only-linked") {
      state.focus_pages = {};
      state.only_linked = !state.only_linked;
      state.jar_page = state.tool_page = state.unit_page = state.model_page = 0;
      if (selected) state.focus = selected;
      await loadView({ preserveSelected: true });
      return;
    }
    if (op === "hops") {
      state.hops = Number(arg) === 2 ? 2 : 1;
      pendingFit = true;
      await loadView({ fit: true, preserveSelected: true });
      return;
    }
    if (op === "only-path" && activeMode() === "catalog") {
      const chain = new Set(catalogAncestors(selected).map((a) => a.id));
      catalogExpanded = new Set(chain);
      catalogCollapsed = new Set();
      for (const nid of Object.keys(graph?.catalog_tree?.nodes || {})) {
        if (!chain.has(nid) && nid !== "root:akg") catalogCollapsed.add(nid);
      }
      draw({ anchorId: selected || "root:akg" });
      return;
    }
    if (op === "set-ego" && rest) {
      pushTrail(rest, "ego");
      pendingFit = true;
      await loadView({ fit: true });
      return;
    }
    if (op === "colpage") {
      const pKey = `${arg}_page`;
      const col = graph.columns[arg];
      const pageNumber = col.page + (subarg === "next" ? 1 : -1);
      if (pageNumber < 0 || pageNumber >= col.pages) return;
      state[pKey] = pageNumber;
      await loadView({ preserveSelected: true, lineageAnchor });
      return;
    }
    if (op === "modfilter") {
      const idx = rawAction.indexOf(":");
      const rest = rawAction.slice(idx + 1);
      const split = rest.indexOf("::");
      const jarKey = split >= 0 ? rest.slice(0, split) : "";
      const modName = split >= 0 ? rest.slice(split + 2) : rest;
      state.module = state.module === modName ? "" : modName;
      if (jarKey && jarKey !== "unlinked") state.focus = jarKey;
      await loadView();
      return;
    }
    if (op === "toggle-outline") {
      outlineOpen = !outlineOpen;
      outlineToggled = true;
      const root = $("#kg-root");
      const aside = $("#kg-outline");
      const btnToggle = $("#outline-toggle");
      if (root) root.classList.toggle("is-outline-open", outlineOpen);
      if (aside) aside.hidden = !outlineOpen;
      if (btnToggle) {
        btnToggle.classList.toggle("is-active", outlineOpen);
        btnToggle.setAttribute("aria-pressed", String(outlineOpen));
      }
      return;
    }
    if (op === "toggle-inspector") {
      inspectorOpen = !inspectorOpen;
      const root = $("#kg-root");
      const btnInsp = $("#inspector-toggle");
      if (root) root.classList.toggle("is-inspector-closed", !inspectorOpen);
      if (btnInsp) {
        btnInsp.classList.toggle("is-active", inspectorOpen);
        btnInsp.setAttribute("aria-pressed", String(inspectorOpen));
      }
      return;
    }
    if (op === "zoom") {
      if (arg === "menu") setZoomMenu(!zoomMenuOpen);
      else if (arg === "in") stepZoom(1);
      else if (arg === "out") stepZoom(-1);
      else {
        const target = Number(arg);
        if (Number.isFinite(target)) {
          setZoom(target, stageW / 2, stageH / 2, true);
          setZoomMenu(false);
        }
      }
      return;
    }
    if (op === "fit") {
      setZoomMenu(false);
      fitCamera(true);
      return;
    }
    if (op === "nav") {
      if (arg === "back" && historyTrail.length) {
        forwardStack.push({ mode: activeMode(), focus: state.focus, egoCenter: state.egoCenter, selected });
        const prev = historyTrail.pop();
        state.mode = prev.mode;
        state.focus = prev.focus;
        state.egoCenter = prev.egoCenter;
        selected = prev.selected;
        await loadView({ preserveSelected: true });
      } else if (arg === "fwd" && forwardStack.length) {
        historyTrail.push({ mode: activeMode(), focus: state.focus, egoCenter: state.egoCenter, selected });
        const next = forwardStack.pop();
        state.mode = next.mode;
        state.focus = next.focus;
        state.egoCenter = next.egoCenter;
        selected = next.selected;
        await loadView({ preserveSelected: true });
      }
      return;
    }
    if (op === "pin" && rest) {
      const idx = pinnedIds.indexOf(rest);
      if (idx >= 0) pinnedIds.splice(idx, 1);
      else pinnedIds = [rest, ...pinnedIds].slice(0, 8);
      savePinned();
      draw();
      return;
    }
    if (op === "clear") {
      state = { ...state, ...blankFilters(), query: "", results: 0 };
      if ($("#find-node")) $("#find-node").value = "";
      if ($("#kg-search-clear")) $("#kg-search-clear").hidden = true;
      searchDropdownOpen = false;
      await loadView();
      return;
    }
    if (op === "resetfilter") {
      state.column = "";
      state.role = "";
      await loadView({ preserveSelected: true });
      return;
    }
    if (op === "prev") return jump(arg, Math.max(0, (state[arg] || 0) - 1));
    if (op === "next") return jump(arg, (state[arg] || 0) + 1);
    if (op === "import") return openImport();
    if (op === "new") {
      captureReturnContext(viewModes[activeMode()]);
      return studio.create();
    }
    if (op === "fork") {
      captureReturnContext(viewModes[activeMode()]);
      return studio.fork();
    }
    if (op === "promote" && nodeLookup.get(selected)?.tool) {
      captureReturnContext(viewModes[activeMode()]);
      return studio.create(structuredClone(nodeLookup.get(selected).tool));
    }
    if (op === "ast" || op === "checks") {
      const unit = nodeLookup.get(selected) || graph.center;
      if (unit?.draft) {
        captureReturnContext(viewModes[activeMode()]);
        location.hash = (op === "ast" ? "#studio?ast=" : "#studio?checks=") + encodeURIComponent(unit.draft);
      }
      return;
    }
    if (op === "open") {
      const targetUnit = nodeLookup.get(selected) || graph.center;
      try {
        await openUnitDetail(targetUnit);
      } catch (err) {
        notify(err.message, "error");
      }
      return;
    }
    if (op === "goto-s07") {
      captureReturnContext(viewModes[activeMode()]);
      location.hash = "#s07";
      return;
    }
  });

  document.addEventListener("input", (e) => {
    if (e.target.id === "outline-filter") {
      outlineFilter = e.target.value;
      renderOutline();
    }
  });

  document.addEventListener("change", (e) => {
    const k = e.target.dataset?.jump;
    if (k && graph) {
      const n = Math.max(1, Number(e.target.value) || 1) - 1;
      jump(k, n);
    }
  });

  document.addEventListener("keydown", (e) => {
    if (page !== "graph") return;
    if (e.key === "Escape") {
      if (zoomMenuOpen) setZoomMenu(false);
      if (searchDropdownOpen) {
        searchDropdownOpen = false;
        const box = $("#graph-results");
        if (box) box.hidden = true;
      }
      return;
    }
    if (e.target.closest("input, textarea, select") || dialog?.open) return;
    if (e.key === "1") {
      setZoom(1, stageW / 2, stageH / 2, true);
    } else if (e.key === "0") {
      fitCamera(true);
    } else if (e.key === "=" || e.key === "+") {
      stepZoom(1);
    } else if (e.key === "-") {
      stepZoom(-1);
    }
  });

  return {
    render,
    catalog,
    onNavigate,
    loadView,
    lineage,
    queryPanel,
    functionPanel,
    statePanel,
    observationPanel,
    discoveryPanel,
    readerPanel,
    catalogPanel,
    setPanel,
    specs,
    openImport,
    openOperators,
    captureReturnContext,
    getReturnContext,
    returnToGraph,
  };
})();
