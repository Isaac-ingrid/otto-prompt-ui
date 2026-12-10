#!/usr/bin/env python3
"""otto-prompt-ui 命令行子进程与端到端文件输入集成测试。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent


class TestPromptUiCliIntegration(unittest.TestCase):
    def test_lookup_cli_category_filter_and_human_output(self) -> None:
        script = SKILL_ROOT / "scripts" / "lookup_terms.py"
        proc = subprocess.run(
            [
                sys.executable,
                str(script),
                "手机底部半屏抽屉",
                "--mode",
                "terms",
                "--category",
                "overlay_component",
                "--top",
                "2",
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["category"], "overlay_component")
        self.assertLessEqual(len(payload["terms"]), 2)
        self.assertTrue(
            any(entry["item"]["id"] == "drawer-bottom-sheet" for entry in payload["terms"])
        )

        human_proc = subprocess.run(
            [sys.executable, str(script), "--query", "表格金额个位十位上下对齐", "--top", "1"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("Tabular Figures", human_proc.stdout)
        self.assertIn("tabular-nums", human_proc.stdout)

    def test_scripts_work_from_external_cwd(self) -> None:
        lookup_script = SKILL_ROOT / "scripts" / "lookup_terms.py"
        lint_script = SKILL_ROOT / "scripts" / "lint_ui_prompt.py"
        with tempfile.TemporaryDirectory() as external_cwd:
            lookup_proc = subprocess.run(
                [sys.executable, str(lookup_script), "左边列表右边详情", "--json"],
                cwd=external_cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
            self.assertTrue(json.loads(lookup_proc.stdout)["terms"])

            lint_proc = subprocess.run(
                [
                    sys.executable,
                    str(lint_script),
                    "--text",
                    "仅针对头部操作栏微调，保持既有路由和接口原样不变。",
                    "--scope",
                    "patch",
                    "--strict",
                    "--json",
                ],
                cwd=external_cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
            self.assertTrue(json.loads(lint_proc.stdout)["passed"])

    def test_lint_cli_file_input_exit_codes_and_file_errors(self) -> None:
        script = SKILL_ROOT / "scripts" / "lint_ui_prompt.py"
        valid_component_prompt = (
            "实现删除确认模态框：使用原生 <dialog> 容器，"
            "覆盖 Hover / Active / Disabled 与提交 Pending 防重锁，失败保留输入并支持重试；"
            "打开时启用 Focus Trap 焦点闭环，提供清晰 :focus-visible 焦点环，支持 Escape 关闭回焦。"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            prompt_file = Path(tmpdir) / "candidate_prompt.md"
            prompt_file.write_text(valid_component_prompt, encoding="utf-8")

            ok_proc = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--file",
                    str(prompt_file),
                    "--scope",
                    "component",
                    "--original",
                    "做个确认删除的弹窗",
                    "--strict",
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(ok_proc.returncode, 0, ok_proc.stdout + ok_proc.stderr)
            report = json.loads(ok_proc.stdout)
            self.assertTrue(report["passed"])
            self.assertEqual(report["unrequested_stacks"], [])

            # 缺失文件：--json 返回可解析错误 JSON 且退出码为 2（无原始 traceback）
            missing_file = Path(tmpdir) / "does_not_exist.md"
            miss_proc = subprocess.run(
                [sys.executable, str(script), "--file", str(missing_file), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(miss_proc.returncode, 2)
            self.assertNotIn("Traceback", miss_proc.stderr)
            self.assertIn("error", json.loads(miss_proc.stdout))

            # 非 UTF-8 (GBK) 文件：优雅报错退出码 2（无原始 traceback）
            gbk_file = Path(tmpdir) / "gbk_prompt.md"
            gbk_file.write_bytes("仅针对顶部操作栏执行修改，保持既有路由原样不变。".encode("gbk"))
            gbk_proc = subprocess.run(
                [sys.executable, str(script), "--file", str(gbk_file)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(gbk_proc.returncode, 2)
            self.assertNotIn("Traceback", gbk_proc.stderr)
            self.assertIn("无法读取提示词文件", gbk_proc.stderr)


if __name__ == "__main__":
    unittest.main()
