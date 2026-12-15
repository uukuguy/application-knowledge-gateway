"""Private, deployment-local authoring. No draft can register a runtime tool."""

from contextlib import closing
from datetime import UTC, datetime
import json
from decimal import Decimal, InvalidOperation
import re
import sqlite3
from uuid import uuid4

from akg.knowledge import card, digest


class InvalidDraft(ValueError):
    pass


class Conflict(Exception):
    pass


def require(test, message):
    if not test:
        raise InvalidDraft(message)


def shape(value, keys, label, optional=()):
    req = set(keys)
    allowed = req | set(optional)
    require(
        isinstance(value, dict) and req <= set(value) <= allowed,
        f"{label}字段不完整或包含未知字段",
    )


def text(value, label, limit=512, optional=False):
    require(
        isinstance(value, str) and len(value) <= limit and (optional or value.strip()),
        f"请检查{label}，长度上限 {limit} 字符",
    )


def items(value, label, limit=50, minimum=0):
    require(
        isinstance(value, list) and minimum <= len(value) <= limit,
        f"{label}需有 {minimum} 至 {limit} 项",
    )
    return value


DECISIONS = ("include", "exclude", "unresolved")
OPS = ("eq", "ne", "gt", "ge", "lt", "le", "missing", "present")
NUMERIC = ("gt", "ge", "lt", "le")


def number(value):
    if type(value) not in (str, int, float):
        return None
    try:
        n = Decimal(str(value))
        return n if n.is_finite() and n.copy_abs() <= 2**53 - 1 else None
    except (InvalidOperation, ValueError):
        return None


def validate_tool(tool):
    shape(tool, ("provider", "name", "revision", "lineage"), "工具")
    for key in ("provider", "name", "revision"):
        text(tool[key], "工具 " + key, 128)
    line = tool["lineage"]
    if line is None:
        return
    shape(
        line,
        ("jar_sha256", "anchor", "calls", "skipped"),
        "制品血缘",
        optional=("jar_path",),
    )
    if "jar_path" in line:
        text(line["jar_path"], "制品路径", 512, optional=True)
    for value in (line["jar_sha256"], tool["revision"]):
        require(
            isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value),
            "需要 SHA-256 摘要",
        )
    require(type(line["skipped"]) is int and line["skipped"] >= 0, "跳过数量无效")
    calls = items(line["calls"], "调用路径", 3, 1)
    target = line["anchor"]
    seen = set()
    for depth, site in enumerate(reversed(calls)):
        shape(
            site,
            ("caller", "callee", "offset", "wrapper_depth", "class_sha256"),
            "调用点",
        )
        for key in ("caller", "callee"):
            text(site[key], "JVM 签名", 1024)
            require(
                re.fullmatch(r"[\w$/]+\.[\w$<>]+:\([^)]*\)\S+", site[key]),
                "JVM 签名无效",
            )
        text(site["class_sha256"], "类摘要", 64)
        require(re.fullmatch("[0-9a-f]{64}", site["class_sha256"]), "类摘要无效")
        require(
            type(site["offset"]) is int and 0 <= site["offset"] <= 65535, "调用偏移无效"
        )
        require(
            site["callee"] == target
            and type(site["wrapper_depth"]) is int
            and site["wrapper_depth"] == depth,
            "调用链断开",
        )
        seen.add(target)
        target = site["caller"]
        require(target not in seen, "调用链含循环")
    require(tool["revision"] == digest(line), "静态路径摘要不匹配")


def validate_candidate(value):
    shape(value, ("schema", "tool", "executable"), "工具候选")
    require(
        value["schema"] == "akg.tool-candidate/1" and value["executable"] is False,
        "仅允许静态候选",
    )
    validate_tool(value["tool"])
    require(value["tool"]["lineage"] is not None, "缺少静态调用路径")


def logic(doc):
    # Legacy drafts are read without modifying their stored content or revision.
    if "logic_ir" in doc:
        return doc["logic_ir"]
    return {
        "schema": "akg.logic-ir/1",
        "tools": [],
        "mappings": [],
        "access": "",
        "repair": "",
        "assembly": "",
        "rules": doc["rules"],
    }


def validate(doc):
    if isinstance(doc, dict) and "logic_ir" in doc:
        shape(doc, ("knowledge", "logic_ir"), "草稿")
    else:
        shape(doc, ("knowledge", "rules"), "草稿")
    ir = logic(doc)
    shape(
        ir,
        ("schema", "tools", "mappings", "access", "repair", "assembly", "rules"),
        "Logic IR",
        optional=("group",),
    )
    require(ir["schema"] == "akg.logic-ir/1", "Logic IR 版本无效")
    if "group" in ir:
        text(ir["group"], "业务分组", 64, optional=True)
    for key in ("access", "repair", "assembly"):
        text(ir[key], "逻辑规约", 2000, optional=True)
    for tool in items(ir["tools"], "工具", 20):
        validate_tool(tool)
    for mapping in items(ir["mappings"], "模型映射", 100):
        shape(mapping, ("model", "column", "field", "role"), "模型映射")
        for key in ("model", "column", "field"):
            text(mapping[key], "映射字段", 128)
        require(mapping["role"] in ("input", "output"), "映射方向无效")
    k = doc["knowledge"]
    base = card()["knowledge"]
    shape(k, base, "知识卡")
    for name in ("schema", "mode", "required_evidence"):
        require(k[name] == base[name], "不能更改知识模式、结构版本或取证要求")
    for key, label, limit in (
        ("unit", "业务编号", 64),
        ("title", "名称", 120),
        ("version", "版本", 40),
        ("question", "业务问题", 2000),
        ("guidance", "使用边界", 4000),
    ):
        text(k[key], label, limit, optional=key in ("question", "guidance"))
    for key, label in (("terms", "术语"), ("inputs", "输入"), ("unknowns", "待核问题")):
        for item in items(k[key], label):
            text(item, label)
            require("\n" not in item and "\r" not in item, f"{label}每行一项")
    for key, label, keys in (
        ("candidates", "候选数据源", ("object", "table", "caution")),
        ("evidence", "证据引用", ("project", "ref", "item", "scope")),
    ):
        for row in items(k[key], label):
            shape(row, keys, label)
            for field in keys:
                text(row[field], label, optional=field in ("caution", "item", "scope"))
    for i, rule in enumerate(items(ir["rules"], "规则", 30), 1):
        label = f"规则 {i}"
        shape(rule, ("name", "conditions", "decision", "source"), label)
        text(rule["name"], label + " 名称", 120)
        text(rule["source"], label + " 依据", optional=True)
        require(rule["decision"] in DECISIONS, label + " 结论无效")
        for c in items(rule["conditions"], label + " 条件", 12, 1):
            shape(c, ("field", "op", "value"), label)
            text(c["field"], label + " 字段名", 80)
            require(c["op"] in OPS, label + " 运算符无效")
            text(
                c["value"],
                label + " 比较值",
                optional=c["op"] in ("missing", "present"),
            )
            if c["op"] in NUMERIC:
                require(number(c["value"]) is not None, label + " 需要有效的数值")
    require(
        len(json.dumps(doc, ensure_ascii=False).encode()) <= 131072, "草稿超过 128 KiB"
    )


def check_condition(c, row):
    value = row.get(c["field"])
    op = c["op"]
    missing = value is None or value == ""
    if op in ("missing", "present"):
        return missing if op == "missing" else not missing
    if missing:
        return None
    if op in NUMERIC:
        a, b = number(value), number(c["value"])
        if a is None:
            return None
        return {"lt": a < b, "le": a <= b, "gt": a > b, "ge": a >= b}[op]
    actual = value if isinstance(value, str) else json.dumps(value)
    return (actual == c["value"]) == (op == "eq")


def evaluate(rules, case):
    trace = []
    decision, reason = "unresolved", "无规则命中"
    for i, rule in enumerate(rules, 1):
        checks = [check_condition(c, case["input"]) for c in rule["conditions"]]
        trace.append({"rule": i, "checks": checks})
        if False in checks:
            continue
        if None in checks:
            reason = f"规则 {i} 缺值或数值无效"
        else:
            decision, reason = rule["decision"], rule["name"]
        break
    return {
        "decision": decision,
        "reason": reason,
        "trace": trace,
        "passed": decision == case["expected"],
    }


def simulate(payload):
    shape(payload, ("document", "cases"), "测试")
    doc = payload["document"]
    validate(doc)
    rules = logic(doc)["rules"]
    require(rules, "请先在规则编排中添加规则")
    results = []
    for i, case in enumerate(items(payload["cases"], "测试用例", 100, 1), 1):
        label = f"用例 {i}"
        shape(case, ("input", "expected"), label)
        require(case["expected"] in DECISIONS, label + " 预期结果无效")
        row = case["input"]
        require(
            isinstance(row, dict) and len(row) <= 100,
            label + " 请输入最多 100 个字段的 JSON 对象",
        )
        for key, value in row.items():
            text(key, label + " 字段名", 80)
            require(
                value is None
                or isinstance(value, bool)
                or (isinstance(value, str) and len(value) <= 2048)
                or (type(value) in (int, float) and number(value) is not None),
                label + " 仅支持 2048 字符以内的文本、数字、布尔值或 null",
            )
        results.append(evaluate(rules, case))
    return {
        "revision": digest(doc),
        "cases_digest": digest(payload["cases"]),
        "executable": False,
        "results": results,
    }


class Drafts:
    def __init__(self, directory):
        self.path = directory / "drafts.sqlite3"

    def connect(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Readers use the file version to invalidate evidence-only updates.
        # Opening an existing store must not look like a write.
        if not self.path.exists():
            self.path.touch(mode=0o600, exist_ok=True)
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS drafts (
            id TEXT PRIMARY KEY, revision TEXT, updated TEXT, unit TEXT,
            title TEXT, version TEXT, document TEXT)""")
        return db

    def documents(self):
        with closing(self.connect()) as db:
            for row in db.execute(
                "SELECT id, document FROM drafts ORDER BY updated DESC"
            ):
                yield row["id"], json.loads(row["document"])

    def list(self):
        with closing(self.connect()) as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id, revision, updated, unit, title, version FROM drafts ORDER BY updated DESC"
                )
            ]

    def get(self, key):
        if not re.fullmatch("[0-9a-f]{32}", key):
            return None
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT id, revision, document FROM drafts WHERE id=?", (key,)
            ).fetchone()
            if row:
                return {**row, "document": json.loads(row["document"])}

    def expressions(self, draft):
        from .scan import matches, view_for
        from .metric_checks import checks
        from .claims import trial_for, replay_for
        from .catalog_review import bindings
        from .observations import latest
        from .catalog_links import comparison_for

        with closing(self.connect()) as db:
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovery_imports'"
            ).fetchone():
                return None
            row = db.execute(
                "SELECT i.revision,e.report,i.note FROM discovery_imports i JOIN discovery_evidence e "
                "ON e.revision=i.revision WHERE i.draft=?",
                (draft["id"],),
            ).fetchone()
            snapshots = checks(db, row["revision"]) if row else {}
            binding = bindings(db, draft["id"]).get(draft["id"]) if row else None
            experiments = latest(db, draft["id"]).get(draft["id"], []) if row else []
            trial = trial_for(db, draft["id"], row["revision"]) if row else None
            receipt = replay_for(db, draft["id"], row["revision"]) if row else None
        if not row:
            return None
        revision = row["revision"]
        report = json.loads(row["report"])
        if digest(report) != revision:
            return None
        # Only the original namespace, report and entry can reproduce this import ID.
        for item in draft["document"]["knowledge"]["evidence"]:
            if (
                item["ref"] == revision
                and digest([item["project"], item["item"], revision])[:32]
                == draft["id"]
            ):
                for unit in report["units"]:
                    if unit["entry"] == item["item"]:
                        if "returns" in report and not matches(
                            draft["document"], report, unit, item["project"]
                        ):
                            return None
                        note = json.loads(row["note"]) or {}
                        inference = note.get("inference", {})
                        inference = dict(
                            inference,
                            catalog_binding=binding,
                            experiments=experiments,
                            metric_check=snapshots.get(
                                (revision, inference.get("catalog"))
                            ),
                        )
                        return dict(
                            view_for(
                                report,
                                unit,
                                revision,
                                inference,
                                draft["document"]["knowledge"],
                                review=True, trial=trial, receipt=receipt,
                                comparison=comparison_for(
                                    draft["id"], draft["document"]["knowledge"],
                                    (revision, {unit["entry"]: unit}, inference),
                                ),
                            ),
                            project=item["project"],
                        )
        return None

    def save(self, payload):
        shape(payload, ("id", "revision", "document"), "保存请求")
        key, expected, doc = payload["id"], payload["revision"], payload["document"]
        validate(doc)
        creating = key is None and expected is None
        if creating:
            key = uuid4().hex
        else:
            text(key, "草稿标识", 32)
            text(expected, "草稿修订", 64)
        revision = digest(doc)
        k = doc["knowledge"]
        values = (
            revision,
            datetime.now(UTC).isoformat(),
            k["unit"],
            k["title"],
            k["version"],
            json.dumps(doc),
            key,
        )
        with closing(self.connect()) as db, db:
            if creating:
                db.execute(
                    "INSERT INTO drafts (revision,updated,unit,title,version,document,id) VALUES (?,?,?,?,?,?,?)",
                    values,
                )
            elif not db.execute(
                """UPDATE drafts SET revision=?,updated=?,unit=?,title=?,version=?,document=?
                                    WHERE id=? AND revision=?""",
                (*values, expected),
            ).rowcount:
                raise Conflict
        return {"id": key, "revision": revision, "executable": False}
