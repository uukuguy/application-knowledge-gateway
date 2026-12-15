"use strict";

// Standalone work area. Edits invalidate the trial and cannot change the source graph.
async function openConversion(key) {
  async function request(action, payload = {}) {
    const res = await fetch("/api/conversion", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({key, action, ...payload}),
    });
    const data = await res.json();
    if (!res.ok) throw Error(res.status === 409 ? "来源或试运行版本已变化，请重新打开转换工作区。" : data.message || "转换失败，请检查设计和样本。");
    return data;
  }
  modal("转换为 MCP 工具", '<p id="conversion-loading">正在核对源单元和依赖…</p>', "conversion");
  const loading = $("#conversion-loading");
  let info;
  try { info = await request("design"); }
  catch (err) { loading.textContent = err.message; return; }
  if (!loading.isConnected || !dialog.open) return;
  const {plan, sheet, design} = info;
  const rows = list => list.map(([k,v]) => `<div class="kg-ir-item"><span>${html(k)}</span><p>${html(v)}</p></div>`).join("");
  function busCheck(check) {
    if (check?.status !== "synthetic") return "<small>总线操作描述缺失或校验失败，无法核对接入条件。</small>";
    const count = check.inputs.filter(r=>r.method_candidate).length;
    return `<details class="cv-bus">
      <summary>总线接入核对 · ${count}/${check.inputs.length} 路有候选方法 · 尚未绑定</summary>
      <small>P10 合成操作 · ${html(check.operation)} · ${html(check.revision)}</small>
      ${check.inputs.map(r=>`<div class="cv-input">
        <strong>${html(r.input)} · ${html(r.method)} · ${html(r.synthetic_key)}</strong>
        <div>${html(r.usage)}<small> · 调用位置 ${html(r.sites.join(" → "))}</small></div>
        <div>${r.method_candidate ? "方法签名匹配。待核实请求参数来源及返回字段与合成行的对应关系。" : "当前交付包未提供该方法。需从原应用核实取数来源。"}</div>
      </div>`).join("")}
      ${count ? `<small>候选方法必填参数 · ${html(check.required_params.join("、"))}</small>` : ""}
      <div>仅核对合成契约。下载和试运行均不会访问现场总线。</div>
    </details>`;
  }
  const shape = {array: "去重标识集合", integer: "整数", object: "状态码索引，业务标签未确认"};
  modal("转换为 MCP 工具", `
    <div id="convert">
      <div class="cv-head"><strong>${html(design.title)}</strong><span>待验证 · 未发布</span></div>
      ${info.context ? `<p>所在单元 · ${html(info.context)}</p>` : ""}
      <div class="cv-columns">
        <section>
          <h3>1　确认业务边界</h3>
          <label>工具标题<input name="title" maxlength="180" value="${html(design.title)}"></label>
          <label>工具名 · 导出时自动附加修订号<input name="name" maxlength="40" value="${html(design.name)}"></label>
          <label>适用场景和业务说明<textarea name="description" maxlength="1200" rows="4">${html(design.description)}</textarea></label>
          ${info.model ? `<button class="kg-btn-compact" id="cv-suggest">用 ${html(info.model)} 建议工具设计</button>` : ""}
          <div class="kg-ir-list">${rows(sheet.business.filter(([k])=>!["业务推测","判断依据"].includes(k)))}</div>
          <details><summary>查看原判断与转换依据</summary>${rows(sheet.design)}<small>${html(sheet.source)}</small></details>
        </section>
        <section>
          <h3>2　核对接口与实现</h3>
          ${info.independent ? `
            <div class="kg-ir-list">${rows([["独立 Java MCP 工具", "不依赖原业务 JAR。部署端提供总线 SDK 和授权绑定。"],
              ["程序 / 取数适配 / MCP 宿主", ["program","adapter","host"].map(k=>info.independent.components[k].slice(0,12)).join(" / ")],
              ["总线读取 · GOAS 合成协议", info.independent.reads.map(r=>r.input+" → "+r.method+" · "+r.key).join("，")]])}</div>
            ${busCheck(info.bus_check)}
            <details><summary>查看独立 Java 业务程序</summary><pre>${html(info.independent.code)}</pre></details>
            <details><summary>查看 GOAS 合成总线适配</summary><pre>${html(info.independent.adapter)}</pre></details>
            <label class="cv-check"><input type="checkbox" name="standaloneChecked">已核对转换对象，了解现场协议尚未验证</label>
            <button class="kg-btn-compact is-primary" id="cv-independent">下载独立 MCP 工程</button>
          ` : '<p class="kg-question-box">当前证据或生成器尚不支持独立实现。原 JAR 适配和合成预览仅供对照。</p>'}
          <details><summary>原 JAR 适配 · 仅用于对照</summary>
          ${info.java.code ? `
            <div class="kg-ir-list">${rows([["Java 复用 · 原业务入口",info.java.entry],
              ["总线接口",info.java.anchors.map(a=>a.split(":")[0]).join("、") || "独立静态计算，不调用总线"],
              ["原入口参数",Object.entries(info.java.properties).map(([k,v])=>k+" · "+v.type+" · "+v.description).join("，") || "无显式形参"],
              ["部署端依赖",info.java.dependencies.map(a=>a.name).join("、")]])}</div>
            <details><summary>查看 Java 调用代码</summary><pre>${html(info.java.code)}</pre></details>
            <p>复用原 JAR 的业务处理。有总线调用时需在部署端绑定国调 SDK 和授权实例。包内不含原制品，尚未验证生产等值。</p>
            <label class="cv-check"><input type="checkbox" name="javaChecked">确认所选入口，仅导出适配工程</label>
            <button class="kg-btn-compact is-primary" id="cv-java">下载 Java MCP 工程</button>
          ` : `<p class="kg-question-box">${html(info.java.gap)}</p>`}
          </details>
          ${plan ? `
            <h3>Python 合成预览${info.context ? " · 按所在单元调用" : ""}</h3><div class="kg-ir-list">${rows([["智能体输入","无参数。后端提供合成批次，不支持指定时段或范围。"],["返回 result",shape[plan.shape]],["实现","Python · "+plan.units.length+" 个应用入口 · "+Object.keys(plan.sources).length+" 路合成输入"]])}</div>
            <details><summary>查看生成的计算计划</summary><pre>${html(JSON.stringify(plan,null,2))}</pre></details>
            <h3>3　试运行与打包</h3>
            <label>合成样本 JSON · 将随包导出，请勿填写真实数据<textarea name="batch" rows="8" spellcheck="false">${html(JSON.stringify(info.batch,null,2))}</textarea></label>
            <label class="cv-check"><input type="checkbox" name="confirmed">已核对本次预览设计，仅使用合成数据</label>
            <div class="cv-actions"><button class="kg-btn-compact is-primary" id="cv-trial">试运行</button><button class="kg-btn-compact" id="cv-export" disabled>下载 MCP 包</button></div>
            <div id="cv-result"></div>
          ` : `<p class="kg-question-box">该入口暂无 Python 合成预览。</p>${rows(sheet.design)}`}
          <button class="kg-btn-compact" id="cv-design">下载设计 JSON</button>
        </section>
      </div>
      <p id="cv-status" role="status"></p>
    </div>`, "conversion");
  const box = $("#convert"), status = $("#cv-status"), result = $("#cv-result");
  const field = name => box.querySelector('[name="'+name+'"]');
  const values = () => Object.fromEntries(["name","title","description"].map(k=>[k,field(k).value.trim()]));
  let revision, version = 0;
  function reset() {
    version++;
    revision = null;
    status.textContent = "";
    if (plan) { result.replaceChildren(); $("#cv-export").disabled = true; }
  }
  box.oninput = e => {
    if (e.target === field("javaChecked") || e.target === field("standaloneChecked")) return;
    reset();
    if (field("javaChecked")) field("javaChecked").checked = false;
    if (field("standaloneChecked")) field("standaloneChecked").checked = false;
    if (plan && e.target !== field("confirmed")) field("confirmed").checked = false;
  };
  function download(name, content) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([content], {type:"application/octet-stream"}));
    a.download = name; a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),3000);
  }
  $("#cv-design").onclick = () => download("akg-design.json",JSON.stringify({
    base: info.base, design: values(), sheet, plan, bus_check:info.bus_check, production_authorized:false
  },null,2));
  box.addEventListener("click",async e=>{
    const button = e.target.closest("button");
    const action = {"cv-independent":"independent","cv-java":"java","cv-suggest":"suggest","cv-trial":"trial","cv-export":"export"}[button?.id];
    if (!action) return;
    const current=++version;
    button.disabled=true;
    status.textContent="正在处理…";
    try {
      const payload = {base:info.base};
      if (action==="java" || action==="independent") {
        if (!field(action==="java"?"javaChecked":"standaloneChecked").checked) throw Error("请先确认所选 Java 入口。");
        Object.assign(payload,{design:values(),confirmed:true});
      } else if (action!=="suggest") {
        if (!field("confirmed").checked) throw Error("请核对预览设计并确认合成数据。");
        Object.assign(payload,{design:values(),batch:JSON.parse(field("batch").value),confirmed:true,revision});
      }
      const data = await request(action,payload);
      if (current!==version || !box.isConnected) return;
      status.textContent="";
      if (action==="suggest") {
        reset();
        for (const k of ["title","name","description"]) field(k).value=data[k];
        if (field("javaChecked")) field("javaChecked").checked=false;
        if (field("standaloneChecked")) field("standaloneChecked").checked=false;
        if (plan) field("confirmed").checked=false;
        status.textContent="已填入模型建议，请核对后再试运行。";
      } else if (action==="trial") {
        revision=data.revision;
        $("#cv-export").disabled=false;
        result.innerHTML=`<h3>合成结果</h3><pre>${html(JSON.stringify(data.result,null,2))}</pre><details><summary>查看 MCP 契约</summary><pre>${html(JSON.stringify(data.tool,null,2))}</pre></details>`;
        result.scrollIntoView({block:"nearest"});
      } else {
        download(data.filename, Uint8Array.from(atob(data.archive),c=>c.charCodeAt(0)));
        status.textContent=(action==="java" || action==="independent") ? "已生成 Java 工程。请按 README.txt 核对依赖和现场绑定。SHA-256 "+data.sha256 : "下载完成后，在装有 mcp 1.30.0 的 Python 环境通过 stdio 启动 python -I "+data.filename+" 。包内含隔离网关注册描述，未写入正式网关。SHA-256 "+data.sha256;
      }
    } catch (err) {
      if (current===version) status.textContent=err instanceof SyntaxError?"合成样本 JSON 格式有误。":err.message;
    } finally {
      button.disabled=action==="export" && !revision;
    }
    if (status.textContent) status.scrollIntoView({block:"nearest"});
  });
}
