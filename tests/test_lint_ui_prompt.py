import io
import json
import unittest
from contextlib import redirect_stdout

from scripts.lint_ui_prompt import lint_prompt, main


class TestLintUiPrompt(unittest.TestCase):
    def test_complete_page_prompt_passes(self) -> None:
        good_prompt = (
            "桌面端 1440px 采用 Master-Detail 左右双栏，移动端 390px 切换为 Bottom Sheet 并使用 100dvh 与 safe-area。"
            "单屏仅保留唯一主按钮，遵循单一分组与 tabular-nums 等宽数字，不使用廉价紫粉渐变。"
            "完整覆盖 Hover/Active/Disabled 与 Skeleton 加载、Empty 空状态、Error 原位重试。"
            "所有控件支持 :focus-visible 键盘焦点环、Escape 退出与 prefers-reduced-motion 降级。"
        )
        report = lint_prompt(good_prompt, scope="page", original_text="做个订单核销工作台")
        self.assertTrue(report["passed"], report)
        self.assertEqual(report["finding_count"], 0)

    def test_missing_dimensions_and_vague_buzzwords_flagged(self) -> None:
        weak_prompt = "帮我做一个高端大气、科技感十足、炫酷动效的设置页面。"
        report = lint_prompt(weak_prompt, scope="page")
        self.assertFalse(report["passed"])
        codes = {item["code"] for item in report["findings"]}
        self.assertIn("missing.layout_viewport", codes)
        self.assertIn("missing.interaction_states", codes)
        self.assertIn("missing.keyboard_a11y", codes)
        self.assertIn("slop.vague-buzzword", codes)

    def test_unrequested_stack_injection_detected(self) -> None:
        candidate = (
            "使用 React、Tailwind CSS 和 shadcn/ui 实现移动端 390px 底部抽屉，"
            "包含 Hover/Disabled/Empty/Error 状态、唯一主按钮以及 :focus-visible 与 Escape 焦点闭环。"
        )
        report = lint_prompt(
            candidate,
            scope="page",
            original_text="帮我做个手机上也能用的筛选抽屉",
        )
        self.assertFalse(report["passed"])
        self.assertIn("React", report["unrequested_stacks"])
        self.assertIn("Tailwind CSS", report["unrequested_stacks"])
        self.assertIn("shadcn/ui", report["unrequested_stacks"])

        # 用户原需求已显式指定时不应告警
        allowed_report = lint_prompt(
            candidate,
            scope="page",
            original_text="帮我用 React + Tailwind + shadcn 做个手机上也能用的筛选抽屉",
        )
        self.assertTrue(allowed_report["passed"], allowed_report)

    def test_patch_scope_requires_preservation_boundary(self) -> None:
        bad_patch = "把顶部按钮改成单一主按钮并去掉多余边框。"
        res_bad = lint_prompt(bad_patch, scope="patch")
        self.assertFalse(res_bad["passed"])
        self.assertIn("patch_boundary", res_bad["missing_required_dimensions"])

        good_patch = "仅针对顶部操作栏执行修改，保持既有路由、接口数据与未点名模块原样不变：只保留 1 个主按钮。"
        res_good = lint_prompt(good_patch, scope="patch")
        self.assertTrue(res_good["passed"])

    def test_cli_strict_exit_code(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--text", "做一个高端大气的弹窗", "--scope", "component", "--strict", "--json"])
        self.assertEqual(code, 1)
        payload = json.loads(buf.getvalue())
        self.assertFalse(payload["passed"])


if __name__ == "__main__":
    unittest.main()
