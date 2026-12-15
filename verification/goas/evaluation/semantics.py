"""Post-hoc diagnostic only. This module must never be imported by the predictor."""

import argparse
import os
import json
from pathlib import Path
import re
from analyzer.semantic import annotations

# The second expression checks whether a distinguishing concept is mentioned.
# It cannot establish correctness or prove that a rule was reconstructed.
TERMS = {
    "B01": ("站", "站号|站名|标识|名称"),
    "B02": ("线路", "电压|kV"),
    "B03": ("负荷", "区域|分区|分组"),
    "B04": ("机组|发电机", "质量|出力"),
    "B05": ("重载|过载", "额定"),
    "B06": ("潮流", "方向|符号"),
    "B07": ("通道", "去重|有效期|归属"),
    "B08": ("裕度", "临时|常规|限额回退"),
    "B09": ("电量平衡", "备用|回退"),
    "B10": ("风险", "重载|超载"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("audit", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    audit = json.loads(args.audit.read_text())
    notes, _ = annotations(
        report,
        audit,
        json.loads(Path(os.environ["CATALOG"]).read_text())
        if "stages" in audit
        else None,
    )
    truth = json.loads(
        (
            Path(__file__).resolve().parents[1] / "ground-truth/business-units.json"
        ).read_text()
    )
    by_name = {
        report["units"][item["id"]]["entry"].split(":")[0]: item
        for item in audit["items"]
    }
    for group in ("suggested", "abstained", "topic", "detail"):
        matches = []
        for key, method in truth.items():
            item = by_name.get("goas/Analysis." + method)
            if not item:
                continue
            title, detail = TERMS[key]
            suggest = report["units"][item["id"]]["entry"] in notes["notes"]
            topic = bool(suggest and re.search(title, item["title"]))
            if {
                "suggested": suggest,
                "abstained": not suggest,
                "topic": topic,
                "detail": topic and re.search(detail, item["basis"], re.I),
            }[group]:
                matches.append(key)
        print(group, len(matches), "/", len(truth), ",".join(matches))


if __name__ == "__main__":
    main()
