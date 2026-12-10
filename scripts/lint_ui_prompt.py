#!/usr/bin/env python3
"""前端提示词（UI Prompt）结构完整性、空泛模板词与越权技术栈静态检查器。

仅使用 Python 3.10+ 标准库，支持按 page / component / patch 三档粒度校验候选提示词，
并在传入用户原始口语（--original）时自动拦截未经授权塞入的前端框架或第三方组件库。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


DIMENSION_PATTERNS: dict[str, tuple[str, re.Pattern[str], str]] = {
    "layout_viewport": (
        "布局骨架与响应式断点",
        re.compile(
            r"(?:桌面端|移动端|窄屏|响应式|视口|双栏|网格|折叠|吸顶|100dvh|safe-area|"
            r"@container|390px|768px|1024px|1440px|bento|split\s*pane|sticky|drawer|bottom\s*sheet|"
            r"responsive|mobile|desktop|viewport)",
            re.IGNORECASE,
        ),
        "补充桌面与窄屏视口（如 1440px / 390px）的容器折叠规则或 100dvh / safe-area 约束。",
    ),
    "interaction_states": (
        "交互与数据生命周期状态",
        re.compile(
            r"(?:hover|active|disabled|loading|empty|error|skeleton|optimistic|pending|"
            r"悬停|禁用|加载|骨架屏|空状态|空态|失败|报错|重试|防重|省略|截断|四态|:user-invalid)",
            re.IGNORECASE,
        ),
        "补齐控件交互态（Hover/Active/Disabled）及视图数据态（Loading/Empty/Error/超长截断）。",
    ),
    "keyboard_a11y": (
        "键盘无障碍与焦点闭环",
        re.compile(
            r"(?:focus-visible|focus\s*trap|escape|\besc\b|\btab\b|reduced-motion|<dialog>|"
            r"键盘|焦点环|焦点闭环|回焦|无障碍|对比度|减弱动态)",
            re.IGNORECASE,
        ),
        "补充 :focus-visible 焦点环、浮层 Escape/Focus Trap 闭环或对比度（>=4.5:1 / >=3:1）基线。",
    ),
    "visual_restraint": (
        "视觉层级与去模板感约束",
        re.compile(
            r"(?:主按钮|唯一主|primary\s*cta|单一分组|留白|套娃|tabular-nums|等宽数字|"
            r"左对齐|同心圆角|渐变|虚假|不编造|微差底色|对比度)",
            re.IGNORECASE,
        ),
        "补充唯一主动作按钮、单一分隔手段、左对齐/等宽数字或禁用廉价紫粉渐变与假数据约束。",
    ),
    "patch_boundary": (
        "存量修改保护边界",
        re.compile(
            r"(?:仅针对|只修改|保持既有|原样不变|不改动|不重写|无回归|保护边界|"
            r"only\s+modify|keep\s+existing|preserve|unchanged|no\s+regression)",
            re.IGNORECASE,
        ),
        "局部微调须在首段锁住不改范围（保持既有接口、路由与未点名模块原样不变）。",
    ),
}

REQUIRED_BY_SCOPE: dict[str, tuple[str, ...]] = {
    "page": (
        "layout_viewport",
        "interaction_states",
        "keyboard_a11y",
        "visual_restraint",
    ),
    "component": (
        "interaction_states",
        "keyboard_a11y",
    ),
    "patch": (
        "patch_boundary",
    ),
}

VAGUE_BUZZWORDS: tuple[tuple[str, str], ...] = (
    ("高端大气", "改用具体表面色阶、字号对比层级与组间留白数值描述。"),
    ("科技感十足", "容易诱导紫蓝霓虹塑料风；请指明具体深/浅底色与单一品牌强调色。"),
    ("赛博朋克", "除非产品明确为游戏潮玩，否则请改用克制深色分层表面与高对比文字。"),
    ("满满呼吸感", "改写为具体分组规则：拆除非交互外框，用 24px/32px 组间留白替代套娃卡片。"),
    ("炫酷动效", "改写为 150–220ms ease-out 合成层微过渡（transform/opacity）及 reduced-motion 降级。"),
    ("设计得更高级", "使用 quieter / distill / clarify / contrast 等具体方向动作替代空泛形容词。"),
    ("make it pop", "明确唯一 Primary CTA 主按钮与正文/边界对比度阈值，避免满屏高饱和色块。"),
    ("ultra modern", "替换为具体排版骨架（如 Bento Grid / Master-Detail）与原生交互规范。"),
)

STACK_KEYWORDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("React", re.compile(r"\breact(?:\.js|js)?\b", re.IGNORECASE)),
    ("Vue", re.compile(r"\bvue(?:\.js|js|3)?\b", re.IGNORECASE)),
    ("Svelte", re.compile(r"\bsvelte(?:kit)?\b", re.IGNORECASE)),
    ("Next.js", re.compile(r"\bnext\.?js\b", re.IGNORECASE)),
    ("Nuxt", re.compile(r"\bnuxt(?:\.?js)?\b", re.IGNORECASE)),
    ("Angular", re.compile(r"\bangular\b", re.IGNORECASE)),
    ("Tailwind CSS", re.compile(r"\btailwind(?:css)?\b", re.IGNORECASE)),
    ("shadcn/ui", re.compile(r"\bshadcn(?:/ui)?\b", re.IGNORECASE)),
    ("Ant Design", re.compile(r"\b(?:ant\s*design|antd)\b", re.IGNORECASE)),
    ("MUI", re.compile(r"\b(?:material[\s-]*ui|mui)\b", re.IGNORECASE)),
    ("Chakra UI", re.compile(r"\bchakra(?:\s*ui)?\b", re.IGNORECASE)),
    ("Element Plus", re.compile(r"\belement[\s-]*(?:plus|ui)\b", re.IGNORECASE)),
    ("Framer Motion", re.compile(r"\bframer\s+motion\b", re.IGNORECASE)),
    ("GSAP", re.compile(r"\bgsap\b", re.IGNORECASE)),
    ("Three.js", re.compile(r"\bthree\.?js\b", re.IGNORECASE)),
)


def lint_prompt(
    prompt_text: str,
    *,
    scope: str = "page",
    original_text: str = "",
) -> dict[str, Any]:
    if scope not in REQUIRED_BY_SCOPE:
        raise ValueError(f"不支持的 scope：{scope}")

    findings: list[dict[str, str]] = []
    covered_dimensions: list[str] = []
    missing_dimensions: list[str] = []

    for dim_key, (label, pattern, suggestion) in DIMENSION_PATTERNS.items():
        matched = bool(pattern.search(prompt_text))
        if matched:
            covered_dimensions.append(dim_key)
        elif dim_key in REQUIRED_BY_SCOPE[scope]:
            missing_dimensions.append(dim_key)
            findings.append(
                {
                    "severity": "warning",
                    "code": f"missing.{dim_key}",
                    "label": label,
                    "message": f"当前 {scope} 级提示词未检出「{label}」约束：{suggestion}",
                }
            )

    lowered_prompt = prompt_text.lower()
    for phrase, fix_hint in VAGUE_BUZZWORDS:
        if phrase.lower() in lowered_prompt:
            findings.append(
                {
                    "severity": "warning",
                    "code": "slop.vague-buzzword",
                    "label": phrase,
                    "message": f"包含易诱导模板感的空泛词「{phrase}」：{fix_hint}",
                }
            )

    injected_stacks: list[str] = []
    if original_text.strip():
        for stack_name, pattern in STACK_KEYWORDS:
            if pattern.search(prompt_text) and not pattern.search(original_text):
                injected_stacks.append(stack_name)
        if injected_stacks:
            joined = ", ".join(injected_stacks)
            findings.append(
                {
                    "severity": "warning",
                    "code": "boundary.unrequested-stack",
                    "label": joined,
                    "message": (
                        f"检测到用户原需求未提及的技术栈名称（{joined}）；"
                        "若未确认目标仓库真实依赖，请改为框架中立的语义化结构与样式约束。"
                    ),
                }
            )

    passed = len(findings) == 0
    return {
        "scope": scope,
        "passed": passed,
        "covered_dimensions": covered_dimensions,
        "missing_required_dimensions": missing_dimensions,
        "unrequested_stacks": injected_stacks,
        "finding_count": len(findings),
        "findings": findings,
    }


def _format_human(report: dict[str, Any]) -> str:
    status = "PASS（结构完整，无空泛词或越权栈告警）" if report["passed"] else "WARN（存在待补全或待收敛项）"
    lines = [
        f"UI 提示词体检结果 [{report['scope']}]：{status}",
        f"已覆盖维度：{', '.join(report['covered_dimensions']) or '无'}",
    ]
    for idx, item in enumerate(report["findings"], start=1):
        lines.append(f"{idx}. [{item['code']}] {item['message']}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="检查候选前端提示词的维度完整性、空泛模板词与技术栈越权注入"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", help="直接传入待检查的提示词文本")
    group.add_argument("--file", type=Path, help="待检查的提示词文件路径（UTF-8）")
    parser.add_argument(
        "--scope",
        choices=("page", "component", "patch"),
        default="page",
        help="提示词改动粒度：page（新建整页）/ component（单组件）/ patch（存量微调）",
    )
    parser.add_argument(
        "--original",
        default="",
        help="可选：传入用户原始需求文本，用于检测是否擅自塞入了未指定的前端框架或组件库",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="严格门禁模式：存在任何缺失维度或告警时返回非零退出码 1",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式报告")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.file is not None:
        prompt_text = args.file.read_text(encoding="utf-8")
    else:
        prompt_text = args.text or ""

    report = lint_prompt(
        prompt_text,
        scope=args.scope,
        original_text=args.original,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(_format_human(report))

    if args.strict and not report["passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
