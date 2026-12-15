"""Conservative checks on multi-source names, independent of model wording in the audit."""

from decimal import Decimal
import re
from unicodedata import normalize

from workbench import operation_scope
from . import argument_flow

POLICY = "akg.result-scope/1"
REASONS = {
    **operation_scope.REASONS,
    "missing_link": "一个输入只传递集合判空结果，另一个标量未携带成员标识，无法确认所属对象。",
    "comparison_binding": "阈值或单位与实参来源不符，请对照判定条件核实。",
    "argument_source": "判空对象与该实参的直接来源不符。",
    "argument_count": "集合只参与判空，不能用元素数量或计数解释该实参。",
    "citations": "建议未引用全部筛选与返回来源，需核实结果范围。",
    "subset": "建议只提及部分返回来源，需核实合并结果的整体含义。",
    "ambiguous": "多个来源的目录名称相同，无法从建议区分结果范围。",
    "operation": "建议未明确多路来源或合并操作，需核实结果范围。",
}


def scope(candidate, catalog):
    """Use verified return columns only. A filter table does not supply result rows."""
    reads = [
        r
        for group in candidate.get("synthetic_collections", ())
        if group["method"] == candidate["entry"]
        for r in group["reads"]
    ]
    outputs = sorted({r["term"] for r in reads if r["role"] == "result"})
    if len(outputs) > 1:
        return dict(
            policy=POLICY,
            outputs={key: catalog[key]["label"] for key in outputs},
            required_refs=sorted({r["term"] for r in reads}),
        )


def compact(value):
    return "".join(normalize("NFKC", value).casefold().split())


def unlinked_label(evidence, text, *, full=False):
    """Flag a newly combined object and field label only where a binding key is absent."""
    permitted = {compact(s) for s in evidence["objects"] + evidence["fields"]}
    names = [compact(s) for s in evidence["objects"]]
    fields = [compact(s) for s in evidence["fields"]]
    if not fields:
        return False
    for label in names:
        for size in range(2, len(label) + 1):
            noun = label[-size:]
            if not (full and noun == label) and not all(
                s.startswith(noun) for s in fields
            ):
                continue
            for raw in evidence["contributors"]:
                contributor = compact(raw)
                for length in range(2, len(contributor) + 1):
                    claim = contributor[:length] + noun
                    if claim in text and claim not in permitted:
                        return True
    return False


def comparison_conflict(guards, text):
    """Check explicit numeric threshold claims with a unique local subject.

    Accept only names from the bound fields/subjects or a parameter position.
    Do not attach an isolated number in a different clause to a previous name.
    """
    by_name = {}
    for g in guards:
        if g["transform"] != "value":
            continue
        fields = [compact(x) for x in g["fields"]]
        names = {compact(s) for s in g["subjects"]} | set(fields)
        # A shared field prefix may abbreviate the end of a catalog label.
        for label in g["subjects"]:
            word = compact(label)
            for n in range(2, len(word)):
                if fields and all(v.startswith(word[-n:]) for v in fields):
                    names.add(word[-n:])
        names.add("参数" + str(g["parameter"]))
        for name in names:
            if len(name) >= 2:
                by_name.setdefault(name, []).append(g)
    if not by_name:
        return False
    labels = "|".join(re.escape(s) for s in sorted(by_name, key=lambda s: (-len(s), s)))
    pattern = (
        rf"({labels})(?:的|差值|差额|差|偏差|平衡|结果|绝对值|判断|判定|比较){{0,5}}"
        r"(?:阈值|门槛|分界值|临界值|比较值)(?:为|是|等于|=|:)?"
        r"([+-]?[0-9]{1,12}(?:\.[0-9]{1,8})?)(?![0-9.])([a-z]+)?"
    )
    for m in re.finditer(pattern, text):
        matches = by_name[m[1]]
        if len(matches) != 1:
            continue
        checked = matches[0]
        if Decimal(m[2]) != checked["constant"] or (
            m[3] and m[3] != compact(checked["unit"])
        ):
            return True
    return False


def input_conflict(bound, item):
    title = compact(item["title"])
    question = compact(item.get("question", ""))
    extended = (
        bound.get("scope_policy", bound.get("policy")) in operation_scope.CLAIM_POLICIES
    )
    claims = [title, question]
    if extended:
        claims.extend(compact(s) for s in item.get("unknowns", ()))
    text = "。".join(claims)
    if bound.get("scope_policy") == operation_scope.POLICY and any(
        unlinked_label(evidence, text, full=True)
        for evidence in bound.get("missing_links", ())
    ):
        return "missing_link"
    if bound.get(
        "scope_policy"
    ) in operation_scope.COMPARISON_POLICIES and comparison_conflict(
        bound.get("comparisons", ()), text
    ):
        return "comparison_binding"
    for constraint in [bound, *bound.get("input_limits", ())]:
        if owner := constraint.get("unlinked_scalar"):
            if unlinked_label(owner, text, full=extended):
                return "unlinked"
        if boundary := constraint.get("boundary"):
            if boundary.get("below_example") and (
                re.search("越限|超限|过载|超载|超额定|超过额定|超出额定", title)
                or re.search("越限集合|越限筛选|超限集合|超额定|超过额定", question)
                or (
                    extended
                    and re.search(
                        r"(?:越限|超限|过载|超载)(?:标记|标志|标识|状态|集合|布尔值|信号)",
                        text,
                    )
                )
                or any(
                    re.search(
                        r"(?:越限|超限|过载|超载)" + re.escape(compact(s)), question
                    )
                    for s in boundary["subjects"]
                )
            ):
                return "below_reference"
            if boundary["includes_equality"] and re.search(
                "超阈值|超过阈值|高于阈值", title
            ):
                return "inclusive"


def conflict(bound, item):
    """Flag exact, detectable scope loss. Passing is not proof of a correct name."""
    if (
        bound
        and bound.get("policy") == argument_flow.POLICY
        and bound["detail"]["tested"]
    ):
        # A question can assert an incorrect premise even when the model abstains.
        text = "。".join(
            compact(x)
            for x in [
                item["title"],
                item.get("question", ""),
                *item.get("unknowns", []),
            ]
        )
        for name in bound["detail"]["other"]:
            label = re.escape(compact(name))
            if re.search(
                label + r"(?:结果|集合|标识集合)?(?:是否)?(?:为|非|不为)?空", text
            ):
                return "argument_source"
        if re.search(r"计数|个数|数量|条数|总数|数目|集合大小", text) or any(
            re.search(re.escape(compact(name)) + r"数(?!据|值|组|字)", text)
            for name in bound["detail"]["tested"]
        ):
            return "argument_count"
    if bound and (
        bound.get("policy") in operation_scope.WITNESS_POLICIES
        or "input_limits" in bound
        or "comparisons" in bound
        or "missing_links" in bound
    ):
        if reason := input_conflict(bound, item):
            return reason
    if not bound or item.get("decision", "suggest") != "suggest":
        return
    if "catalog_refs" in item and not set(bound["required_refs"]) <= set(
        item["catalog_refs"]
    ):
        return "citations"
    if bound.get("policy") == argument_flow.POLICY:
        return
    if bound.get("policy") in operation_scope.VERSIONS:
        return operation_scope.conflict(bound, compact(item["title"]))
    outputs = bound["outputs"]
    names = {}
    for term, label in outputs.items():
        for value in (term, label):
            text = compact(value)
            if text:
                names.setdefault(text, set()).add(term)
    title = compact(item["title"])
    seen = set()
    # Match longest first, so a compound label cannot also count for its suffix.
    pattern = "|".join(re.escape(k) for k in sorted(names, key=len, reverse=True))
    for match in re.finditer(pattern, title):
        keys = names[match.group()]
        if len(keys) != 1:
            return "ambiguous"
        seen.update(keys)
    if seen and seen != set(outputs):
        return "subset"
    if not seen and not re.search(
        "合并|归并|并集|去重|多源|多路|多类|多表|多种|多来源", title
    ):
        return "operation"


def reviewed(bound, item):
    """Keep the original in the audit. Never supply a replacement business title."""
    reason = conflict(bound, item)
    if reason in ("unlinked", "inclusive", "below_reference"):
        return dict(
            item,
            decision="abstain",
            title="",
            question="请按核验依据复核业务口径。",
            unknowns=[REASONS[reason]],
        )
    if reason in (
        "argument_count",
        "argument_source",
        "comparison_binding",
        "missing_link",
    ):
        return dict(
            item,
            decision="abstain",
            title="",
            question="请复核判定方法的实参含义。",
            unknowns=[REASONS[reason]],
        )
    if reason:
        return dict(
            item,
            decision="abstain",
            title="",
            unknowns=[REASONS[reason], *item["unknowns"][:11]],
        )
    return item
