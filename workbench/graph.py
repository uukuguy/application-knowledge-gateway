"""Project typed relationships from the local contract, public fixtures and saved drafts."""

import json
from pathlib import Path
import re

from akg.knowledge import card, digest
from akg.provider import registration
from .catalog_links import catalog_links, imported_catalogs, comparison_for
from . import artifact_sources
from .scan import binding, graph_evidence
from .position_review import mark_conflicts
from .drafts import logic, validate, validate_candidate


def infer_unit_group(k, ir, scope):
    explicit = ((ir or {}).get("group") or "").strip()
    if explicit:
        return explicit, "explicit"
    return "默认分组", "default"


def jar_display(tool):
    lineage = tool.get("lineage") or {}
    raw_path = (lineage.get("jar_path") or "").strip()
    if raw_path:
        short = Path(raw_path.replace("\\", "/")).name or raw_path
        return short, raw_path, "explicit"
    provider = (tool.get("provider") or "").strip()
    base = provider
    if not base and lineage.get("calls"):
        owner_cls = lineage["calls"][0]["caller"].split(":", 1)[0].rsplit(".", 1)[0]
        base = owner_cls.split("/")[0] if "/" in owner_cls else owner_cls
    base = re.sub(r"[^A-Za-z0-9_.-]+", "-", base or "artifact").strip("-") or "artifact"
    short = base if base.endswith(".jar") else f"{base}.jar"
    full = f"未登记路径（来源 {base}）"
    return short, full, "inferred"


def unit_origin(ir, contract):
    if contract is not None:
        return "contract"
    tools = (ir or {}).get("tools") or []
    if any(t.get("lineage") for t in tools):
        return "distilled"
    if tools:
        return "contract"
    return "authored"


def method_module(signature):
    owner = artifact_sources.owner(signature).replace("/", ".")
    pkg = owner.rpartition(".")[0] or owner
    return pkg if len(pkg) <= 44 else "…" + pkg[-43:]


def extract_module(tool):
    lineage = tool.get("lineage")
    if lineage and lineage.get("calls"):
        return method_module(lineage["calls"][0]["caller"])
    return f'{tool["provider"]} 契约'


def extract_namespace(code, candidate):
    if candidate:
        return "候选数据表"
    if "." in code:
        return code.split(".", 1)[0]
    return "默认模型域"


def sample_document():
    candidate = json.loads(
        (
            Path(__file__).resolve().parents[1] / "verification/tool-candidate.json"
        ).read_text()
    )
    validate_candidate(candidate)
    doc = {
        "knowledge": {
            **card()["knowledge"],
            "unit": "LAB-01",
            "title": "读取示例记录",
            "version": "0.1.0",
            "question": "示例应用的 list 方法从哪里读取返回值？",
            "inputs": ["Access 访问对象"],
            "terms": ["示例记录"],
            "candidates": [],
            "evidence": [
                {
                    "project": "AKG",
                    "ref": "verification/java/Example.java",
                    "item": "Example.list",
                    "scope": "合成源码和静态路径，仅用于演示",
                }
            ],
            "guidance": "工具名称与逻辑模型由演示者指定，未发布。静态调用不能证明运行行为。",
            "unknowns": ["总线实现与物理表未知"],
        },
        "logic_ir": {
            "schema": "akg.logic-ir/1",
            "tools": [candidate["tool"]],
            "access": "Example.list 经 load 和 Access.rows 调用 Bus.query(String)。",
            "repair": "示例路径没有显式补值，未检查总线内部实现。",
            "assembly": "原样返回 String。将其命名为 result 是演示映射。",
            "mappings": [
                {
                    "model": "fixture.Record",
                    "column": "value",
                    "field": "result",
                    "role": "output",
                }
            ],
            "rules": [],
        },
    }
    validate(doc)
    return doc


def stored_graph(db):
    drafts = ((row["id"], json.loads(row["document"])) for row in
              db.execute("SELECT id, document FROM drafts ORDER BY updated DESC, id"))
    return build_graph(drafts, imported_catalogs(db))


def build_graph(drafts, catalogs=None):
    nodes, edges = {}, {}

    def add(kind, identity, **attrs):
        key = kind + ":" + digest(identity)
        if key not in nodes:
            nodes[key] = {"id": key, "kind": kind, **attrs}
        return key

    def link(source, target, relation, **details):
        edge = {"source": source, "target": target, "relation": relation, **details}
        edges[digest(edge)] = edge

    jar_tools = {}
    recovered = {}
    reader_cache = {}
    scan_sites = {}
    jar_calls = {}
    outcomes = {}

    def artifact_node(a):
        sha = a["sha256"]
        jid = add("jar", sha, label=a["name"], code=sha, path="", path_source="scan", sha256=sha)
        jar_tools.setdefault(jid, set())
        return jid

    def project_sources(uid, batch, proof, report, unit):
        review = proof.get("discovery_review")
        if not review or not report.get("artifacts"):
            return
        ref = proof["report"]
        if ref not in scan_sites:
            scan_sites[ref] = artifact_sources.sites(report)
        roles, cross = artifact_sources.sources(report, unit, scan_sites[ref])
        for a, b, site in cross:
            pair = (artifact_node(a), artifact_node(b), ref)
            jar_calls.setdefault(pair, {})[digest(site)] = site
        entry = unit["entry"]
        checks = review.get("boundaries")
        if checks is None:
            formula = review.get("latest", {}).get("operator")
            checks = [dict(kind="rule", name=formula, formula=formula, call=None)] if formula else []
        local = []
        for check in checks:
            if check["kind"] not in ("rule", "composite"):
                continue
            resolved, gap = artifact_sources.resolve(report, unit, check)
            if not resolved:
                proof.setdefault("boundary_gaps", []).append(dict(name=check["name"], reason=gap))
                continue
            method, main = resolved["method"], resolved["artifact"]
            audit = review.get("boundary_audit", batch[2])
            identity = ["calculation", batch[0], ref, audit, batch[3], method]
            jid = artifact_node(main)
            mod = method_module(method)
            tid = add("tool", identity, label=check["name"], code=main["name"],
                      operator_kind="calculation", boundary=check, jar_id=jid, module=mod,
                      revision=digest(identity), entry=method, report=ref, contract=False)
            jar_tools[jid].add((tid, mod))
            link(jid, tid, "static", roles={"主实现候选": [method]}, module=mod, report=ref)
            context = []
            for artifact, methods in roles:
                if artifact["sha256"] == main["sha256"]:
                    continue
                related = {("单元入口" if k == "主实现候选" else k): v for k, v in methods.items()}
                context.append(dict(jar=artifact_node(artifact), roles=related))
            link(tid, uid, "propose", report=ref, call=check["call"], context=context)
            if check["call"] is None or resolved["delegated"]:
                outcomes[uid] = tid
            else:
                local.append((tid, check["call"]))
        for helper, offset in local:
            if uid in outcomes and helper != outcomes[uid]:
                link(helper, outcomes[uid], "operator_input", report=ref, offset=offset, caller=entry)

    def compare_objects(uid, review, report):
        for group in review["groups"]:
            if group["status"] != "candidate":
                continue
            obj = group["alternatives"][0]
            fields = sorted({
                field["matches"][0]["label"] for field in obj["fields"]
                if len(field["matches"]) == 1
            })
            ref = review["projection"]
            label = "电科院目录" if review["origin"] == "sqlite_snapshot" else "合成对照目录"
            model = add(
                "model", ["comparison", ref, obj["ref"]],
                label=obj["label"], code=obj["id"], candidate=True,
                namespace=label + " · " + ref[:8], catalog_ref=ref, catalog_fields=[],
                catalog_origin=review["origin"],
            )
            nodes[model]["catalog_fields"] = sorted(set(nodes[model]["catalog_fields"]) | set(fields))
            link(uid, model, "candidate", catalog_basis="compared", sites=group["sites"],
                 report=report, catalog_fields=fields,
                 caution="独立目录核对，未确认对象身份、编码转换、量纲或取数权限")

    def project(key, doc, scope, contract=None):
        k = doc["knowledge"]
        ir = logic(doc) if contract is None else None
        group_name, group_source = infer_unit_group(k, ir, scope)
        origin = unit_origin(ir, contract)
        uid = add(
            "unit",
            key,
            label=k["title"],
            code=k["unit"],
            version=k["version"],
            scope=scope,
            group=group_name,
            group_source=group_source,
            origin=origin,
            question=k["question"],
            unknowns=k["unknowns"],
            logic_ir=ir,
            revision=digest(doc) if ir else digest(k),
            draft=key if scope == "draft" else None,
        )
        for tool in [contract] if contract else ir["tools"]:
            mod_name = extract_module(tool)
            jar_key = ("jar:" + digest(tool["lineage"]["jar_sha256"])) if tool["lineage"] else None
            tid = add(
                "tool",
                tool,
                label=tool["name"],
                code=tool["provider"],
                module=mod_name,
                jar_id=jar_key,
                tool=tool,
                contract=bool(contract),
            )
            if tool["lineage"]:
                sha = tool["lineage"]["jar_sha256"]
                short_name, full_path, path_source = jar_display(tool)
                jar = add(
                    "jar",
                    sha,
                    label=short_name,
                    code=sha,
                    path=full_path,
                    path_source=path_source,
                    sha256=sha,
                )
                if path_source == "explicit" and nodes[jar].get("path_source") != "explicit":
                    nodes[jar].update(label=short_name, path=full_path, path_source="explicit")
                jar_tools.setdefault(jar, set()).add((tid, mod_name))
                link(jar, tid, "static")
            link(tid, uid, "describe" if contract else "propose")
        imported = (catalogs or {}).get(key)
        if imported and imported[2].get("scan_report"):
            bound = binding(key, doc, imported)
            if bound:
                batch, evidence = graph_evidence(doc, imported, bound, reader_cache=reader_cache)
                review = comparison_for(key, k, imported)
                if review:
                    evidence["catalog_review"] = review
                    compare_objects(uid, review, evidence["report"])
                nodes[uid]["derived"] = evidence
                recovered[batch, evidence["entry"]] = uid
                project_sources(uid, batch, evidence, imported[2]["scan_report"], bound[1])
                for item in ir["tools"]:
                    if item.get("lineage"):
                        nodes["tool:" + digest(item)]["operator_kind"] = "access"
            else:
                imported = None
        for hint in catalog_links(key, k, imported):
            model = add(
                "model", ["catalog", hint["catalog"], hint["term"]],
                label=hint["label"], code=hint["term"], candidate=True,
                namespace="目录候选 · " + hint["catalog"][:8],
                catalog_ref=hint["catalog"], catalog_fields=hint["catalog_fields"],
            )
            link(uid, model, "candidate", catalog_basis=hint["basis"],
                 sites=hint["sites"], report=hint["report"], catalog_fields=hint["fields"], metrics=hint["metrics"], attributes=hint["attributes"],
                 caution="目录对象与字段候选，未确认指标、列序、单位或读写方向")
        for c in k["candidates"]:
            model = add(
                "model",
                ["candidate", key, c["table"], c["object"]],
                label=c["object"],
                code=c["table"],
                namespace=extract_namespace(c["table"], True),
                candidate=True,
            )
            link(uid, model, "candidate", caution=c["caution"])
        if ir:
            for m in ir["mappings"]:
                model = add(
                    "model",
                    ["mapped", m["model"]],
                    label=m["model"],
                    code=m["model"],
                    namespace=extract_namespace(m["model"], False),
                    candidate=False,
                )
                link(uid, model, "mapping", mapping=m)

    project("lab", sample_document(), "fixture")
    reg = registration()
    descriptor = reg["tools"][0]
    contract = {
        "provider": reg["metadata"]["provider_id"],
        "name": descriptor["name"],
        "revision": digest(descriptor),
        "lineage": None,
    }
    project("published", {"knowledge": card()["knowledge"]}, "knowledge", contract)
    for key, doc in drafts:
        project(key, doc, "draft")
    mark_conflicts(nodes.values())
    # Follow the value from producer to consumer, even if the model abstained.
    for (batch, entry), consumer in recovered.items():
        proof = nodes[consumer]["derived"]
        for dep in proof["dependencies"]:
            producer = recovered.get((batch, dep["entry"]))
            if producer and nodes[producer]["derived"]["candidate"] == dep["candidate"]:
                if producer in outcomes and consumer in outcomes and outcomes[producer] != outcomes[consumer]:
                    link(outcomes[producer], outcomes[consumer], "operator_input", site=dep["site"],
                         offset=dep["offset"], caller=entry, report=proof["report"])
                link(producer, consumer, "returns_to", site=dep["site"], offset=dep["offset"],
                     report=proof["report"], caution="静态返回值依赖，实际分支未确认")
    for (a, b, ref), calls in jar_calls.items():
        link(a, b, "jar_calls", report=ref, sites=sorted(
            calls.values(), key=lambda s: (s["caller"], s["offset"], s["callee"])))
    for jar_id, pairs in jar_tools.items():
        nodes[jar_id]["modules"] = sorted({m for _, m in pairs})
        nodes[jar_id]["tool_count"] = len({tid for tid, _ in pairs})
    by_label = {}
    for jar_id in jar_tools:
        by_label.setdefault(nodes[jar_id]["label"], []).append(jar_id)
    for lbl, jids in by_label.items():
        if len(jids) > 1:
            for jar_id in jids:
                nodes[jar_id]["label"] = f"{lbl} [{nodes[jar_id]['sha256'][:4]}]"
    return {
        "schema": "akg.graph/1",
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "executable": False,
    }
