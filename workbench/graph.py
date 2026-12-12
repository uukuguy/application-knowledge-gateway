"""Project typed relationships from the local contract, public fixtures and saved drafts."""

import json
from pathlib import Path

from akg.knowledge import card, digest
from akg.provider import registration
from .drafts import logic, validate, validate_candidate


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


def build_graph(drafts):
    nodes, edges = {}, {}

    def add(kind, identity, **attrs):
        key = kind + ":" + digest(identity)
        if key not in nodes:
            nodes[key] = {"id": key, "kind": kind, **attrs}
        return key

    def link(source, target, relation, **details):
        edge = {"source": source, "target": target, "relation": relation, **details}
        edges[digest(edge)] = edge

    def project(key, doc, scope, contract=None):
        k = doc["knowledge"]
        ir = logic(doc) if contract is None else None
        uid = add(
            "unit",
            key,
            label=k["title"],
            code=k["unit"],
            version=k["version"],
            scope=scope,
            question=k["question"],
            unknowns=k["unknowns"],
            logic_ir=ir,
            revision=digest(doc) if ir else digest(k),
            draft=key if scope == "draft" else None,
        )
        for tool in [contract] if contract else ir["tools"]:
            tid = add(
                "tool",
                tool,
                label=tool["name"],
                code=tool["provider"],
                tool=tool,
                contract=bool(contract),
            )
            if tool["lineage"]:
                sha = tool["lineage"]["jar_sha256"]
                jar = add("jar", sha, label=sha[:10], code=sha)
                link(jar, tid, "static")
            link(tid, uid, "describe" if contract else "propose")
        for c in k["candidates"]:
            model = add(
                "model",
                ["candidate", key, c["table"], c["object"]],
                label=c["object"],
                code=c["table"],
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
    return {
        "schema": "akg.graph/1",
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "executable": False,
    }
