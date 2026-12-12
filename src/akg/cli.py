import argparse
import json
from pathlib import Path

from .compare import compare
from .knowledge import card
from .provider import registration


def main():
    parser = argparse.ArgumentParser(
        description="Offline application knowledge and comparison"
    )
    commands = parser.add_subparsers(required=True, dest="command")
    commands.add_parser("registration")
    show = commands.add_parser("card")
    show.add_argument("unit")
    show.add_argument("--expected-revision")
    diff = commands.add_parser("compare")
    diff.add_argument("reference", type=Path)
    diff.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "registration":
            result = registration()
        elif args.command == "card":
            result = card(args.unit, args.expected_revision)
        else:
            result = compare(
                *(
                    json.loads(p.read_text(encoding="utf-8"))
                    for p in (args.reference, args.candidate)
                )
            )
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("status") in (None, "sample_match") else 1
