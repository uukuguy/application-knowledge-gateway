"""Compare early rankings without reclassifying reviewed graph edges."""

from akg.knowledge import digest
from verification.probes.guard import check


def compare(runs, reference):
    original = runs["work"]
    check(
        original["audits"]
        == {
            name: digest(reference["bus"]["bus_" + name])
            for name in ("objects", "metrics")
        },
        "stale ranking comparison",
    )
    check(
        original["request"] == runs["fixed"]["request"]
        and original["audits"]["objects"] == runs["fixed"]["audits"]["objects"],
        "object pass changed",
    )
    for name in ("repeat", "fixed"):
        row = runs[name]
        keys = set(original["objects"])
        check(
            keys
            == set(row["objects"])
            == set(original["metrics"])
            == set(row["metrics"]),
            "ranking coverage",
        )
        changed = [
            k for k in sorted(keys) if original["objects"][k] != row["objects"][k]
        ]
        decisions = [
            k for k in sorted(keys) if original["metrics"][k][0] != row["metrics"][k][0]
        ]
        metrics = [
            k
            for k in sorted(keys)
            if set(original["metrics"][k][1]) != set(row["metrics"][k][1])
        ]
        print(
            name,
            "reads",
            len(keys),
            "object changes",
            changed,
            "decision changes",
            decisions,
            "metric set changes",
            metrics,
        )


def compare_rankings(root, work, reference):
    """Reconstruct each model request including the negative scope control."""
    from analyzer.field import encode
    from .site_directory import offline_root
    from .site_review import read
    from .site_rank_trial import run

    runs = read(root / "ranking.json")
    source = read(root / "stability.json")
    for variant in ("rank", "blind", "split"):
        valid = []
        for suffix, prior in (("1", "work"), ("repeat", "repeat")):
            key = variant + "-" + suffix
            target = work / key
            target.mkdir()
            (target / "build").mkdir()
            for name in ("build/report", "bus_catalog"):
                (target / (name + ".json")).write_bytes(
                    (work / (name + ".json")).read_bytes()
                )
            objects = (
                reference["bus"]["bus_objects"]
                if prior == "work"
                else runs["repeat_objects"]
            )
            check(
                digest(objects) == source[prior]["audits"]["objects"],
                "different object pass",
            )
            audits = {"bus_objects": objects, "bus_metrics": runs[key]}
            if variant == "blind":
                audits.update(
                    {
                        k: a
                        for k, a in reference["bus"].items()
                        if k.startswith("bus_role_")
                    }
                )
            for name, a in audits.items():
                check(
                    a["profile"] == reference["passes"]["static"]["profile"],
                    "mixed profile",
                )
                (target / (name + ".json")).write_bytes(encode(a))
            token = offline_root.set(target)
            try:
                rows = run(
                    replay=True,
                    variant=variant,
                    expected_invalid=runs["rejections"].get(key, []),
                )
            finally:
                offline_root.reset(token)
            if rows is not None:
                valid.append({r["id"]: r for r in rows})
            else:
                print(key, "rejected", runs["rejections"][key])
        if len(valid) == 2:
            left, right = valid
            retained = [
                i
                for i in left
                if left[i]["decision"] == right[i]["decision"] == "object"
                and source["work"]["objects"][str(i)]
                == source["repeat"]["objects"][str(i)]
            ]
            overlap = [
                i for i in retained if set(left[i]["picks"]) & set(right[i]["picks"])
            ]
            print(
                variant,
                "same object retained",
                retained,
                "with shared metric candidates",
                overlap,
            )
            print(
                variant,
                "decision changes",
                [i for i in left if left[i]["decision"] != right[i]["decision"]],
                "metric changes",
                [i for i in left if set(left[i]["picks"]) != set(right[i]["picks"])],
                "nonempty",
                [[i for i in v if v[i]["picks"]] for v in valid],
            )
