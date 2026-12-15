"""Read-only binding for a discovery assessment on a single imported result."""

from akg.knowledge import digest


def citation(inference, entry, report):
    return dict(
        project="AKG-Discovery",
        item=entry,
        ref=digest(
            [
                "akg.discovery-assessment/1",
                report,
                entry,
                inference["audit"],
                inference["catalog"],
                inference["source_hints"],
                inference["discovery_review"],
            ]
        ),
        scope="合成应用，静态与补充观察累计评估，未授予执行权",
    )


def bound(inference, knowledge, entry, report):
    if "discovery_review" not in inference:
        return None
    evidence = knowledge["evidence"]
    if citation(inference, entry, report) not in evidence:
        return None
    refs = {(e["project"], e["ref"]) for e in evidence}
    if (
        not {("AKG-LLM", inference["audit"]), ("AKG-Catalog", inference["catalog"])}
        <= refs
    ):
        return None
    assessment = inference["discovery_review"]
    extra = inference.get("boundary_review")
    if (
        extra
        and extra["report"] == report
        and extra["entry"] == entry
        and extra["base"] == inference["audit"]
        and "boundaries" not in assessment
    ):
        return dict(
            assessment, boundaries=extra["boundaries"], boundary_audit=extra["audit"]
        )
    return assessment
