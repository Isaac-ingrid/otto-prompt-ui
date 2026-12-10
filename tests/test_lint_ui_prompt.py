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

    def test_complete_english_page_prompt_passes(self) -> None:
        english_prompt = (
            "Responsive 1440px desktop and 390px mobile layout with sticky action bar. "
            "Cover hover, active, disabled, loading skeleton, empty, and error retry states. "
            "Provide keyboard :focus-visible ring, Escape to dismiss, and prefers-reduced-motion fallback. "
            "Use generous whitespace, subtle surface hierarchy, left-aligned body copy, contrast >= 4.5:1, "
            "and avoid neon purple gradients or nested cards. The layout should react smoothly to resizing."
        )
        report = lint_prompt(english_prompt, scope="page", original_text="Build a billing dashboard")
        self.assertTrue(report["passed"], report)
        self.assertEqual(report["unrequested_stacks"], [])

    def test_missing_dimensions_and_vague_buzzwords_flagged(self) -> None:
        weak_prompt = "帮我做一个高端大气、科技感十足、炫酷动效、有呼吸感和现代感的设置页面。"
        report = lint_prompt(weak_prompt, scope="page")
        self.assertFalse(report["passed"])
        codes = {item["code"] for item in report["findings"]}
        self.assertIn("missing.layout_viewport", codes)
        self.assertIn("missing.interaction_states", codes)
        self.assertIn("missing.keyboard_a11y", codes)
        self.assertIn("missing.visual_restraint", codes)
        self.assertIn("slop.vague-buzzword", codes)
        buzz_labels = {item["label"] for item in report["findings"] if item["code"] == "slop.vague-buzzword"}
        self.assertTrue({"高端大气", "科技感", "炫酷动效", "呼吸感", "现代感"}.issubset(buzz_labels))

        en_buzz = lint_prompt("Make it pop with an ultra-modern layout", scope="component")
        en_labels = {item["label"] for item in en_buzz["findings"] if item["code"] == "slop.vague-buzzword"}
        self.assertEqual(en_labels, {"make it pop", "ultra modern"})

    def test_ascii_boundaries_prevent_cjk_bypass_and_substring_false_positives(self) -> None:
        # CJK 无空格紧接技术栈名称必须被拦截
        cjk_stack = lint_prompt(
            "用React、TailwindCSS、Vue3、Next.js、Antd和framer-motion实现390px页面，"
            "含hover、focus-visible、唯一主按钮。",
            scope="page",
            original_text="做个手机端页面",
        )
        self.assertFalse(cjk_stack["passed"])
        for expected in ("React", "Tailwind CSS", "Vue", "Next.js", "Ant Design", "Framer Motion"):
            self.assertIn(expected, cjk_stack["unrequested_stacks"])

        # CJK 无空格紧接 Esc / Tab 必须识别为 keyboard_a11y
        esc_tab = lint_prompt("弹窗覆盖hover态，按Esc关闭，按Tab切换", scope="component")
        self.assertIn("keyboard_a11y", esc_tab["covered_dimensions"])
        self.assertTrue(esc_tab["passed"], esc_tab)

        # interactive / spending / uploading 不得误命中 active / pending / loading
        false_state = lint_prompt(
            "Build an interactive spending tracker for uploading files",
            scope="component",
        )
        self.assertNotIn("interaction_states", false_state["covered_dimensions"])
        self.assertIn("interaction_states", false_state["missing_required_dimensions"])

        # 仅提对比度不得满足 keyboard_a11y
        contrast_only = lint_prompt("正文对比度 >= 4.5:1，覆盖 hover 与 error 态", scope="component")
        self.assertIn("keyboard_a11y", contrast_only["missing_required_dimensions"])

    def test_negation_awareness_for_slop_buzzwords_and_stacks(self) -> None:
        # 正向要求紫粉渐变/套娃/假数据不得算作 visual_restraint
        bad_slop = lint_prompt("使用炫酷紫粉渐变和套娃卡片，生成虚假数据", scope="page")
        self.assertNotIn("visual_restraint", bad_slop["covered_dimensions"])
        self.assertIn("visual_restraint", bad_slop["missing_required_dimensions"])

        # 明确禁止赛博朋克/炫酷渐变/绑定特定框架时不应误报
        defensive_prompt = (
            "桌面端 1440px 与移动端 390px 响应式布局；覆盖 Hover/Disabled/Empty/Error；"
            "支持 :focus-visible 与 Escape 焦点闭环；单屏唯一主按钮，"
            "严禁赛博朋克风格，不要炫酷紫粉渐变，保持框架中立不绑定 React 或 Vue。"
        )
        report = lint_prompt(defensive_prompt, scope="page", original_text="做个后台配置页")
        self.assertTrue(report["passed"], report)

    def test_unrequested_stack_injection_and_allowed_stacks(self) -> None:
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
        allowed_by_orig = lint_prompt(
            candidate,
            scope="page",
            original_text="帮我用 React + Tailwind + shadcn 做个手机上也能用的筛选抽屉",
        )
        self.assertTrue(allowed_by_orig["passed"], allowed_by_orig)

        # 通过 allowed_stacks 放行仓库已确认技术栈（支持逗号分隔与列表混用）
        allowed_by_flag = lint_prompt(
            candidate,
            scope="page",
            original_text="帮我做个手机上也能用的筛选抽屉",
            allowed_stacks=["React,Tailwind", "shadcn/ui"],
        )
        self.assertTrue(allowed_by_flag["passed"], allowed_by_flag)
        self.assertEqual(allowed_by_flag["unrequested_stacks"], [])

    def test_patch_scope_requires_preservation_boundary(self) -> None:
        bad_patch = "把顶部按钮改成单一主按钮并去掉多余边框。"
        res_bad = lint_prompt(bad_patch, scope="patch")
        self.assertFalse(res_bad["passed"])
        self.assertIn("patch_boundary", res_bad["missing_required_dimensions"])

        good_patch = "仅针对顶部操作栏执行修改，保持既有路由、接口数据与未点名模块原样不变：只保留 1 个主按钮。"
        res_good = lint_prompt(good_patch, scope="patch")
        self.assertTrue(res_good["passed"])

    def test_invalid_scope_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            lint_prompt("测试", scope="unknown")

    def test_cli_strict_nonstrict_and_human_output(self) -> None:
        buf_strict = io.StringIO()
        with redirect_stdout(buf_strict):
            code_strict = main(
                ["--text", "做一个高端大气的弹窗", "--scope", "component", "--strict", "--json"]
            )
        self.assertEqual(code_strict, 1)
        payload = json.loads(buf_strict.getvalue())
        self.assertFalse(payload["passed"])

        # 非 --strict 即使有告警也返回 0，并输出人类可读报告
        buf_warn = io.StringIO()
        with redirect_stdout(buf_warn):
            code_warn = main(["--text", "做一个高端大气的弹窗", "--scope", "component"])
        self.assertEqual(code_warn, 0)
        self.assertIn("WARN（存在待补全或待收敛项）", buf_warn.getvalue())
        self.assertIn("[slop.vague-buzzword]", buf_warn.getvalue())

        # --allowed-stack CLI 参数生效
        buf_allowed = io.StringIO()
        with redirect_stdout(buf_allowed):
            code_allowed = main(
                [
                    "--text",
                    "使用 React 与 Tailwind 实现弹窗，含 Hover/Error 与 :focus-visible / Escape。",
                    "--scope",
                    "component",
                    "--original",
                    "做个弹窗",
                    "--allowed-stack",
                    "React,Tailwind",
                    "--strict",
                    "--json",
                ]
            )
        self.assertEqual(code_allowed, 0)
        self.assertTrue(json.loads(buf_allowed.getvalue())["passed"])


if __name__ == "__main__":
    unittest.main()
