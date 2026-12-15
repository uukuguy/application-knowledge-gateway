"""Accumulate observations from already validated synthetic trials over frozen Logic IR."""

from copy import deepcopy
from itertools import combinations
import re

from akg.knowledge import digest
from . import grounding, logic, metrics, runtime_evidence, semantic


class Evidence:
    """Keep trial-local ordinals separate. Never replace a clause or infer its truth value."""

    def __init__(self, report, catalog, inputs):
        self.report = deepcopy(report)
        self.catalog = deepcopy(catalog)
        self.inputs = deepcopy(inputs)
        self.base = [u["logic"] for u in logic.derive(report)["units"]]
        self.scope = digest([report, catalog, inputs, self.base])
        self._records = {}
        self._bindings = {}

    def validate(self, trial, revision):
        data = semantic.contextual_data(self.report, "", True)
        metrics.attach(self.report, self.catalog, self.inputs, data)
        grounding.prepare(self.report, data, self.catalog, self.inputs)
        runtime_evidence.attach(
            self.report, self.catalog, self.inputs, data, trial, revision, True
        )
        return tuple(
            (i, j, digest(case))
            for i, cases in enumerate(trial["units"])
            for j, case in enumerate(cases)
        )

    def add(self, trial, revision, selected=None, *, plan=None):
        """Select from the whole verified manifest, never validate a fragment in isolation."""
        refs = self.validate(trial, revision)
        if selected is not None:
            requested = set(selected)
            if not requested.issubset(refs):
                raise ValueError("unknown sample")
            refs = [x for x in refs if x in requested]
        # Only an independently fixed input schedule permits comparison across receipts.
        schedule = revision if plan is None else plan
        if not isinstance(schedule, str) or not re.fullmatch("[a-f0-9]{64}", schedule):
            raise ValueError("invalid schedule")
        for i, j, _ in refs:
            case = trial["units"][i][j]
            self._records[(i, revision, j)] = deepcopy(case)
            # A receipt binds the group numbers. Never compare group numbers across runs.
            self._bindings.setdefault(
                (i, digest([schedule, trial["observer"], trial["schema"]]), j), set()
            ).add(
                digest(
                    [
                        case["outcome"],
                        case["branches"],
                        case["callbacks"],
                        [r[:2] for r in case["reads"]],
                        case.get("steps", []),
                    ]
                )
            )

    def snapshot(self):
        units = []
        for i, ir in enumerate(self.base):
            methods = self.report["units"][i]["evidence_methods"]
            sites = {
                (c["source"]["method"], c["source"]["offset"]): c["id"]
                for c in ir["clauses"]
                if c["kind"] in ("branch", "repair", "predicate")
            }
            hits = {key: {"jump": [], "fallthrough": []} for key in sites.values()}
            samples = []
            for (entry, revision, index), case in sorted(self._records.items()):
                if entry != i:
                    continue
                ref = [revision, index]
                samples.append(dict(ref=ref, observation=deepcopy(case)))
                for m, pc, jump, fallthrough in case["branches"]:
                    clause = sites.get((methods[m], pc))
                    if clause:
                        if jump:
                            hits[clause]["jump"].append(ref)
                        if fallthrough:
                            hits[clause]["fallthrough"].append(ref)
            contrasts = []
            for a, b in combinations(samples, 2):
                if a["ref"][0] != b["ref"][0]:
                    continue
                left, right = a["observation"], b["observation"]
                if left["outcome"] != "returned" or right["outcome"] != "returned":
                    continue

                def paths(c):
                    return [x[0] for x in c["reads"]]

                if left["result"] == right["result"] and paths(left) != paths(right):
                    contrasts.append(
                        dict(
                            samples=[a["ref"], b["ref"]],
                            kind="same_output_different_reads",
                        )
                    )
                x, y = left["arguments"], right["arguments"]
                if (
                    x
                    and len(x) == len(y)
                    and len(x[0]) == 3
                    and left["result"] != right["result"]
                ):
                    changed = [v[:2] for v, w in zip(x, y, strict=True) if v[2] != w[2]]
                    if len(changed) == 1:
                        contrasts.append(
                            dict(
                                samples=[a["ref"], b["ref"]],
                                kind="single_argument_difference",
                                site=changed[0],
                            )
                        )
            conflicts = sorted(
                [observer, j]
                for (entry, observer, j), values in self._bindings.items()
                if entry == i and len(values) > 1
            )
            units.append(
                dict(
                    logic=deepcopy(ir),
                    samples=samples,
                    contrasts=contrasts,
                    branches=hits,
                    conflicts=conflicts,
                    review_required=bool(conflicts),
                )
            )
        return dict(
            schema="akg.synthetic-logic-evidence/1",
            scope=self.scope,
            units=units,
            executable=False,
            production_verified=False,
        )


def counts(snapshot):
    units = snapshot["units"]
    branches = [d for u in units for d in u["branches"].values()]
    return dict(
        clauses=sum(len(u["logic"]["clauses"]) for u in units),
        samples=sum(len(u["samples"]) for u in units),
        branch_sites=len(branches),
        directions=sum(bool(v) for d in branches for v in d.values()),
        both=sum(all(d.values()) for d in branches),
        same_result_different_reads=sum(
            c["kind"] == "same_output_different_reads"
            for u in units
            for c in u["contrasts"]
        ),
        single_argument_pairs=sum(
            c["kind"] == "single_argument_difference"
            for u in units
            for c in u["contrasts"]
        ),
        conflicts=sum(len(u["conflicts"]) for u in units),
    )
