"""Copied to an isolated venv containing only the released Python client."""

import json
import sys
from sgai_bus_access import BusAccessClient, BusAccessError, OperationDescriptor


def main():
    op = OperationDescriptor.from_file(sys.argv[1])
    if len(sys.argv) == 4:
        client = BusAccessClient.remote(
            f"http://127.0.0.1:{int(sys.argv[3])}", input(), op
        )
        delegation = input()
    else:
        client = BusAccessClient.replay(sys.argv[2], op)
        delegation = "offline"
    for i, line in enumerate(sys.stdin, 1):
        params = json.loads(line)
        output = dict(wire=op.build_wire_request(params))
        try:
            r = client.invoke(
                call_id=f"akg-python-{i}",
                parent_execution_id="akg-check",
                delegation_token=delegation,
                remaining_deadline_ms=5000,
                params=params,
            )
            output.update(
                mode=r.execution_mode,
                operation_revision=r.operation_revision,
                source_calls=r.usage["source_calls"],
                source_status=r.source_status,
                completeness=r.completeness,
                payload=r.payload.to_wire(),
            )
        except BusAccessError as e:
            output.update(
                category=e.category,
                code=e.code,
                source_code=e.source_code,
                retryable=e.retryable,
            )
        print(json.dumps(output))


if __name__ == "__main__":
    main()
