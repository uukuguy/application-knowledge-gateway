"""Read the AKG worklist without starting the runtime or reading application data."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def report(worklist, snapshot):
    packages = {}
    for line in worklist.splitlines():
        if not re.match(r"^\|\s*A\d+\s*\|", line):
            continue
        fields = [cell.strip() for cell in line.strip("|").split("|")]
        if len(fields) != 5 or not all(fields):
            raise ValueError(f"工作包记录不完整 {line}")
        key, state, previous, scope, evidence = fields
        if key in packages or state not in {"planned", "active", "blocked", "done"}:
            raise ValueError(f"重复编号或无效状态 {key} {state}")
        packages[key] = (state, previous, scope, evidence)

    for key in packages:
        seen = set()
        previous = key
        while previous != "—":
            if previous in seen or previous not in packages:
                raise ValueError(f"{key} 的前置链无效 {previous}")
            seen.add(previous)
            previous = packages[previous][1]

    current = []
    for key, (state, previous, _, _) in packages.items():
        if previous != "—" and state in {"active", "done"}:
            if packages[previous][0] != "done":
                raise ValueError(f"{key} 的前置包 {previous} 未完成")
        if state in {"active", "blocked"}:
            current.append(key)
    markers = re.findall(r"^- Active work package: (\S+)$", snapshot, re.M)
    actions = re.findall(r"^下一项：(.+)$", worklist, re.M)
    if not packages:
        raise ValueError("未找到工作包")
    summary = "  ".join(f"{key} {row[0]}" for key, row in packages.items())
    if all(row[0] == "done" for row in packages.values()) and markers == ["none"]:
        if actions:
            raise ValueError("工作包均已完成，请核对残留的下一项")
        return summary
    if len(current) != 1 or markers != current:
        raise ValueError(f"请核对唯一当前包 {current} 和结构快照 {markers}")
    key = current[0]
    if len(actions) != 1 or not re.match(rf"{key}(?:\.\d+)?\s+\S", actions[0]):
        raise ValueError(f"请为 {key} 指定唯一下一项或阻碍及恢复条件")
    _, _, scope, evidence = packages[key]
    return f"{summary}\n{key} {scope}\n验收依据  {evidence}\n下一项  {actions[0]}"


if __name__ == "__main__":
    try:
        worklist = (ROOT / "docs/WORKLIST.md").read_text(encoding="utf-8")
        snapshot = (ROOT / "docs/status/CURRENT-STATE.md").read_text(encoding="utf-8")
        print(report(worklist, snapshot))
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
