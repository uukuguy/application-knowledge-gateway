from unittest import TestCase

from workbench.business_review import review_sheet, signature


class ReviewTests(TestCase):
    def test_internal_arguments_are_not_tool_inputs(self):
        node = dict(
            label="合成",
            revision="v1",
            derived=dict(
                entry="app.Test.compute:()I",
                report="source",
                candidate=2,
                discovery_review=dict(
                    audit="a",
                    latest=dict(role="unit", operator="按参数判断", gap="单位未知"),
                ),
            ),
        )
        dep = dict(candidate_id=1, label="下层")
        brief = review_sheet(
            node, [dict(label="对象", catalog_fields=["候选量"])], [dep, dep], []
        )
        business, design = dict(brief["business"]), dict(brief["design"])
        self.assertEqual(business["请业务人员确认"], "单位未知")
        self.assertIn("候选量", business["对象与字段候选"])
        self.assertIn("无字段映射", design["取数与字段"])
        self.assertIn("无显式", design["应用入口"])
        self.assertIn("不能直接", design["参数辨析"])
        self.assertEqual(design["内部依赖 · 由实现获取"], "#1 下层")
        self.assertIn("v1", brief["source"])

    def test_unreviewed_or_unknown(self):
        self.assertIsNone(review_sheet({}, [], [], []))
        self.assertIn("未恢复", signature("unknown")[0])
        self.assertIn("3 个形参", signature("x:(ILjava/lang/String;I)V")[0])
