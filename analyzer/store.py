"""Atomic, idempotent projection into the deployment-local workbench only."""

from contextlib import closing
from datetime import UTC, datetime
import json
import re

from akg.knowledge import card, digest
from workbench.drafts import Drafts, validate
from workbench.scan import operation
from workbench import position_review


def project(report, unit, namespace, notes, inference=None):
    entry = unit["entry"]
    sites = [report["calls"][i] for i in unit["site_ids"]]
    tools = [
        operation(report, s, namespace) for s in sites if s["callee"] in unit["anchors"]
    ]
    if not tools:
        raise ValueError("no anchored operation")
    suggestion = notes.get(entry, {})
    if entry in notes and (
        not isinstance(suggestion, dict)
        or set(suggestion) != {"title", "question", "site_ids"}
        or not isinstance(suggestion["title"], str)
        or not suggestion["title"].strip()
        or not isinstance(suggestion["question"], str)
        or not isinstance(suggestion["site_ids"], list)
        or not all(type(i) is int for i in suggestion["site_ids"])
        or not suggestion["site_ids"]
        or not set(suggestion["site_ids"]) <= set(unit["site_ids"])
    ):
        raise ValueError("suggestion must cite this unit's sites")
    method = entry.split(":")[0].split("/")[-1]
    revision = digest(report)
    k = dict(
        card()["knowledge"],
        unit=namespace + "-" + digest(entry)[:16],
        version=revision[:16],
        title="待审 · " + suggestion.get("title", method[:110]),
        question=suggestion.get("question", ""),
        terms=[],
        inputs=[],
        candidates=[],
        unknowns=["业务边界、输入输出、版本与权限均待核验"],
        evidence=[
            dict(
                project=namespace, ref=revision, item=entry, scope="静态调用图，未执行"
            )
        ],
        guidance="仅为候选。工具对应直接取数调用点。完整入口与跨包路径见扫描证据。"
        + (
            f" 名称和问题来自未签认建议，引用调用点 {suggestion['site_ids']}。"
            if suggestion
            else ""
        ),
    )
    if inference:
        action = (
            "待审建议" if inference["decision"] == "suggest" else "证据不足，未命名"
        )
        k["question"] = inference["question"]
        k["unknowns"].extend(inference["unknowns"])
        k["evidence"].append(
            dict(
                project="AKG-LLM",
                ref=inference["audit"],
                item=inference["model"],
                scope=f"模型推断，资料字符数 {inference['context_chars']}，遮蔽方法名 {inference['masked']}",
            )
        )
        basis = "AKG 静态依据" if inference.get("grounding") else "推断依据（待核）"
        limit = "仅有静态证据，业务口径未确认。"
        if "position_sha256" in inference:
            basis = "AKG 静态与合成列序依据"
            limit = "列序来自两批合成输入，字段身份和实际业务口径待核，不授予执行权。"
            k["evidence"].append(
                dict(
                    project="AKG-ColumnTrial",
                    ref=position_review.revision(inference),
                    item=entry,
                    scope="脱敏合成列序对照，未观察现场总线",
                )
            )
        if "runtime_sha256" in inference:
            basis = "AKG 静态与合成试验依据"
            limit = "合成试验不证明现场分支或业务口径，不授予执行权。"
            k["evidence"].append(
                dict(
                    project="AKG-LLM",
                    ref=inference["runtime_sha256"],
                    item=entry,
                    scope="合成运行摘要，非生产数据",
                )
            )
        k["guidance"] = (
            f"模型 {inference['model']} · {action}。引用调用点 {inference['site_ids']}。"
            f"{basis} {inference['basis']} {limit}"
        )
        scope = inference.get("title_check")
        if scope and "operation" in scope:
            k["guidance"] += " " + scope["constraint"]
            if scope.get("first_conflict"):
                k["guidance"] += " 初答未通过操作与来源核对，已单独复核一次。"
            if scope.get("reason"):
                k["guidance"] += " 复核时仍有冲突，未采用该名称。"
                if scope["reason"] in (
                    "argument_count",
                    "argument_source",
                    "unlinked",
                    "inclusive",
                    "below_reference",
                ):
                    k["guidance"] += " 当前问题为 AKG 复核提示，模型原答保留在审计中。"
        elif scope:
            if scope.get("first_conflict"):
                k["guidance"] += " 初答未通过来源范围核对，已单独复核一次。"
            if scope.get("reason"):
                k["guidance"] += " 复核时仍有来源范围冲突，未采用该名称。"
            k["guidance"] += (
                " 共同提供返回列的目录候选为"
                + "、".join(scope["outputs"].values())
                + "。"
            )
        if inference["hints"]:
            k["guidance"] += " 候选目录词项，未建立字段映射：" + "、".join(
                f"{h['label']}（调用点 {h['sites']}）" for h in inference["hints"]
            )
        if inference.get("catalog"):
            k["evidence"].append(
                dict(
                    project="AKG-Catalog",
                    ref=inference["catalog"],
                    item="目录快照",
                    scope="只作语义候选",
                )
            )
        for relation in inference.get("relations", []):
            direction = "调用" if relation["direction"] == "calls" else "被调用于"
            target = report["units"][relation["id"]]["entry"]
            status = (
                "既有版本 " + relation["revision"]
                if relation["status"] == "prior"
                else "本轮未核实推测"
            )
            k["evidence"].append(
                dict(
                    project=namespace,
                    ref=revision,
                    item=target,
                    scope=f"{direction} {relation['title']}，{status}，路径 {relation['path']}",
                )
            )
    if inference and "discovery_review" in inference:
        from workbench.discovery_review import citation

        k["evidence"].append(citation(inference, entry, revision))
        k["guidance"] = (
            "AKG 内置模型复核合成应用，未提供人工列契约。字段和业务用途均为待核推测。"
            + inference["basis"]
        )
    ir = dict(
        schema="akg.logic-ir/1",
        tools=tools,
        mappings=[],
        rules=[],
        repair="",
        assembly="",
        access=f"入口 {entry}，涉及 {len(sites)} 个静态调用点，扫描缺口 {len(report['gaps'])} 项。",
    )
    if inference:
        ir["group"] = "模型待审 · " + (
            "遮蔽名称"
            if inference["masked"]
            else "有资料"
            if inference["context_chars"]
            else "无说明"
        )
    doc = dict(knowledge=k, logic_ir=ir)
    validate(doc)
    return doc


def selected_units(report, entries):
    """Constrain draft creation only. Keep complete discovery and audit evidence."""
    units = report["units"]
    if entries is None:
        return units
    from .contextual import paths

    known = {u["entry"]: i for i, u in enumerate(units)}
    if (
        not isinstance(entries, list)
        or not entries
        or not all(isinstance(e, str) and e in known for e in entries)
        or len(set(entries)) != len(entries)
    ):
        raise ValueError(
            "expected unique, complete JVM entry signatures from the report"
        )
    chosen = {known[e] for e in entries}
    graph = paths(report)
    # paths() computes reachability within each unit's evidence. Include dependencies
    # recursively even when a calling unit's slice stops at another entry.
    pending = list(chosen)
    while pending:
        for child in graph[pending.pop()]:
            if child not in chosen:
                chosen.add(child)
                pending.append(child)
    return [u for i, u in enumerate(units) if i in chosen]


def save(
    report,
    directory,
    namespace,
    suggestions=None,
    *,
    audit=None,
    catalog=None,
    transfer=None,
    entries=None,
):
    if not re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,31}", namespace):
        raise ValueError("invalid namespace")
    if not report["units"] or any(g["kind"] != "dynamic_site" for g in report["gaps"]):
        raise ValueError("unresolved evidence, review the report before import")
    receipt = None
    if transfer is not None and "returns" in report:
        from .logic import replay_source

        raw, checksum = transfer
        receipt = replay_source(report, raw, checksum)
    details = {}
    if audit is not None:
        if suggestions is not None:
            raise ValueError("choose audit or suggestions")
        from .semantic import annotations

        suggestions, details = annotations(report, audit, catalog)
    elif catalog is not None:
        raise ValueError("catalog requires audit")
    return _save_projection(
        report, directory, namespace, suggestions, details, receipt, entries
    )


def _save_projection(
    report, directory, namespace, suggestions, details, receipt, entries
):
    """Internal projection after input and audit replay by the importing pipeline."""
    revision = digest(report)
    notes = {}
    if suggestions is not None:
        if set(suggestions) != {"report", "notes"} or suggestions["report"] != revision:
            raise ValueError("stale suggestions")
        notes = suggestions["notes"]
        if not isinstance(notes, dict) or not set(notes) <= {
            u["entry"] for u in report["units"]
        }:
            raise ValueError("unknown unit")
    units = selected_units(report, entries)
    docs = [
        project(report, u, namespace, notes, details.get(u["entry"])) for u in units
    ]
    store = Drafts(directory)
    added = 0
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS discovery_evidence (
                    revision TEXT PRIMARY KEY, report TEXT NOT NULL)""")
        db.execute(
            "INSERT OR IGNORE INTO discovery_evidence VALUES (?,?)",
            (revision, json.dumps(report)),
        )
        db.execute("""CREATE TABLE IF NOT EXISTS discovery_imports (
                   draft TEXT PRIMARY KEY, revision TEXT, initial TEXT, note TEXT)""")
        if receipt:
            db.execute("""CREATE TABLE IF NOT EXISTS discovery_replays (
                       draft TEXT PRIMARY KEY, report TEXT NOT NULL, package TEXT NOT NULL, revision TEXT NOT NULL)""")
        for doc, unit in zip(docs, units, strict=True):
            k = doc["knowledge"]
            key = digest([namespace, unit["entry"], revision])[:32]
            if receipt:
                values = (key, revision, receipt, digest([key, revision, receipt]))
                db.execute(
                    "INSERT OR IGNORE INTO discovery_replays VALUES (?,?,?,?)", values
                )
                if (
                    tuple(
                        db.execute(
                            "SELECT draft,report,package,revision FROM discovery_replays WHERE draft=?",
                            (key,),
                        ).fetchone()
                    )
                    != values
                ):
                    raise ValueError("conflicting source receipt")
            row = db.execute(
                "SELECT initial,note FROM discovery_imports WHERE draft=?", (key,)
            ).fetchone()
            note = notes.get(unit["entry"])
            if details:
                note = dict(suggestion=note, inference=details[unit["entry"]])
            if row:
                if note is not None and json.loads(row["note"]) != note:
                    raise ValueError(
                        "different suggestions already imported, edit the existing draft"
                    )
                continue
            db.execute(
                "INSERT INTO drafts(id,revision,updated,unit,title,version,document) VALUES(?,?,?,?,?,?,?)",
                (
                    key,
                    digest(doc),
                    datetime.now(UTC).isoformat(),
                    k["unit"],
                    k["title"],
                    k["version"],
                    json.dumps(doc),
                ),
            )
            db.execute(
                "INSERT INTO discovery_imports VALUES (?,?,?,?)",
                (key, revision, digest(doc), json.dumps(note)),
            )
            added += 1
    return dict(
        revision=revision,
        **(
            {"selected": len(entries), "dependencies": len(docs) - len(entries)}
            if entries is not None
            else {}
        ),
        inserted=added,
        existing=len(docs) - added,
        executable=False,
    )
