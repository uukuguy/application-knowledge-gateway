"""Convert only Witness's fixed synthetic rows to single-stack receipts."""

from hashlib import sha256


def traces(root, output):
    sources = ("Feed", "First", "Second", "Local", "Unrelated")
    entries = [
        ("dispatch/Deferred.result:(I)I", ("Deferred", *sources)),
        (
            "dispatch/Layered.result:(Ljava/lang/String;)I",
            ("Layered", "Reader", "Parsed", "Fixed", "Marker", *sources),
        ),
    ]

    def jar_digest(name):
        return sha256((root / (name + ".jar")).read_bytes()).hexdigest()

    for i, row in zip(range(8), output.splitlines(), strict=True):
        entry, jars = entries[int(i >= 3)]
        value, anchor, *fields = row.split("\t")
        if value != "14" or len(fields) % 2:
            raise ValueError("unexpected witness output")
        frames = []
        for method, offset in zip(fields[::2], fields[1::2], strict=True):
            owner = method.split(".", 1)[0]
            if owner not in {"dispatch/" + name for name in jars}:
                raise ValueError("unexpected witness class")
            data = (root / (owner + ".class")).read_bytes()
            frames.append(
                dict(
                    method=method,
                    offset=int(offset),
                    class_sha256=sha256(data).hexdigest(),
                )
            )
        yield dict(
            schema="akg.dispatch-trace/1",
            sdk_origin="synthetic",
            artifacts=[jar_digest(name) for name in jars],
            sdk_artifacts=[jar_digest("Bus")],
            entry=entry,
            event_sha256=sha256(f"fixed-witness/1/{i}".encode()).hexdigest(),
            anchor=anchor or None,
            frames=frames[::-1],
        )


def bundle(*samples):
    """Keep one entry and one independently enumerated deployment per batch."""
    batch = {}
    events = []
    for item in samples:
        scope = item.copy()
        event = {k: scope.pop(k) for k in ("event_sha256", "frames", "anchor")}
        if batch and scope != batch:
            raise ValueError("mixed deployment or entry")
        batch = scope
        events.append(event)
    return dict(batch, events=events)
