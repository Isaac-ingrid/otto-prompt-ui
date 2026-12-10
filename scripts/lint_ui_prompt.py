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


_ASCII_L = r"(?<![A-Za-z0-9])"
_ASCII_R = r"(?![A-Za-z0-9])"

CLAUSE_SPLIT_RE = re.compile(r"[。！？!?；;，,\n]")
NEGATION_PREFIX_RE = re.compile(
    r"(?:不(?:要|用|使用|采用|引入|依赖|绑定|限定|允许|需要|包含|出现|加|做|搞|堆砌|生造|编造|再)|"
    r"禁(?:止|用)|严禁|避免|杜绝|去除|去掉|弃用|移除|拆掉|拆除|消除|拒绝|严防|无(?:需|须)|"
    r"而非|而不是|别(?:用|做|搞|加|弄|带|整|再)|框架中立|"
    r"(?<![A-Za-z0-9])(?:no|not|never|avoid|without|forbid|forbids|forbidden|ban|banned|"
    r"banning|prohibit|prohibits|prohibited|don't|do\s+not|must\s+not|should\s+not|"
    r"instead\s+of|rather\s+than|framework[- ]agnostic|zero)(?![A-Za-z0-9]))",
    re.IGNORECASE,
)

DIMENSION_PATTERNS: dict[str, tuple[str, re.Pattern[str], str]] = {
    "layout_viewport": (
        "布局骨架与响应式断点",
        re.compile(
            r"(?:桌面端|移动端|窄屏|响应式|视口|双栏|网格|折叠|吸顶|安全区|"
            rf"{_ASCII_L}(?:100dvh|safe-area|@container|390px|768px|1024px|1440px|"
            r"bento|split\s*pane|master[- ]detail|sticky|drawer|bottom\s*sheet|"
            rf"responsive|mobile|desktop|viewport|breakpoint){_ASCII_R})",
            re.IGNORECASE,
        ),
        "补充桌面与窄屏视口（如 1440px / 390px）的容器折叠规则或 100dvh / safe-area 约束。",
    ),
    "interaction_states": (
        "交互与数据生命周期状态",
        re.compile(
            rf"(?:{_ASCII_L}(?:hover|active|disabled|loading|empty|error|skeleton|"
            rf"optimistic|pending|selected|overflow|truncate|ellipsis){_ASCII_R}|:user-invalid|"
            r"悬停|禁用|加载|骨架屏|空状态|空态|失败|报错|重试|防重|省略|截断|四态)",
            re.IGNORECASE,
        ),
        "补齐控件交互态（Hover/Active/Disabled）及视图数据态（Loading/Empty/Error/超长截断）。",
    ),
    "keyboard_a11y": (
        "键盘无障碍与焦点闭环",
        re.compile(
            rf"(?:{_ASCII_L}(?:focus-visible|focus\s*trap|escape|esc|tab|reduced-motion|"
            rf"prefers-reduced-motion|aria-[a-z-]+|screen\s*reader){_ASCII_R}|<dialog>|"
            r"键盘|焦点环|焦点闭环|焦点|回焦|无障碍|读屏|减弱动态)",
            re.IGNORECASE,
        ),
        "补充 :focus-visible 焦点环、浮层 Escape/Focus Trap 闭环或对比度（>=4.5:1 / >=3:1）基线。",
    ),
    "visual_restraint": (
        "视觉层级与去模板感约束",
        re.compile(
            r"(?:主按钮|唯一主|单一分组|单一分隔|留白|等宽数字|左对齐|同心圆角|"
            r"不编造|微差底色|对比度|表面层级|克制(?:配色|色阶|底色)|中性底色|单一品牌|发丝细线|阅读轴线|"
            rf"{_ASCII_L}(?:primary\s*cta|single\s+(?:primary|grouping|separation)|tabular-nums|"
            r"left[- ]align(?:ed|ment)?|concentric\s+(?:border\s+)?radius|whitespace|white\s+space|"
            r"surface\s+hierarchy|neutral\s+surface|subtle\s+surface|visual\s+hierarchy|"
            rf"accent\s+color|hairline|4\.5:1|3:1|contrast\s*(?:>=|≥|ratio)){_ASCII_R})",
            re.IGNORECASE,
        ),
        "补充唯一主动作按钮、单一分隔手段、左对齐/等宽数字或禁用廉价紫粉渐变与假数据约束。",
    ),
    "patch_boundary": (
        "存量修改保护边界",
        re.compile(
            r"(?:仅针对|只修改|只改|仅改|保持既有|保持现有|原样不变|不改动|不要改动|"
            r"不修改|不要修改|不重写|不要重写|无回归|保护边界|不涉及|"
            rf"{_ASCII_L}(?:only\s+modify|keep\s+existing|preserve|unchanged|no\s+regression|"
            rf"do\s+not\s+(?:modify|change|touch|rewrite)){_ASCII_R})",
            re.IGNORECASE,
        ),
        "局部微调须在首段锁住不改范围（保持既有接口、路由与未点名模块原样不变）。",
    ),
}

VISUAL_RESTRAINT_NEGATED_SLOP_RE = re.compile(
    r"(?:渐变|套娃|虚假|毛玻璃|霓虹|"
    rf"{_ASCII_L}(?:gradients?|nested\s+cards?|fabricated|fake\s+metrics?|"
    rf"vanity\s+metrics?|glassmorphism|neon){_ASCII_R})",
    re.IGNORECASE,
)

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

VAGUE_BUZZWORDS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("高端大气", re.compile(r"高端大气"), "改用具体表面色阶、字号对比层级与组间留白数值描述。"),
    ("大气", re.compile(r"(?<!高端)大气"), "改用具体表面色阶、字号对比层级与组间留白数值描述。"),
    ("科技感", re.compile(r"科技感(?:十足)?"), "容易诱导紫蓝霓虹塑料风；请指明具体深/浅底色与单一品牌强调色。"),
    ("赛博朋克", re.compile(r"赛博朋克"), "除非产品明确为游戏潮玩，否则请改用克制深色分层表面与高对比文字。"),
    ("呼吸感", re.compile(r"(?:满满)?呼吸感"), "改写为具体分组规则：拆除非交互外框，用 24px/32px 组间留白替代套娃卡片。"),
    ("炫酷动效", re.compile(r"炫酷(?:动效)?"), "改写为 150–220ms ease-out 合成层微过渡（transform/opacity）及 reduced-motion 降级。"),
    ("高级感", re.compile(r"(?:设计得)?更高级|高级感"), "使用 quieter / distill / clarify / contrast 等具体方向动作替代空泛形容词。"),
    ("现代感", re.compile(r"现代感|更现代"), "替换为具体排版骨架（如 Bento Grid / Master-Detail）与原生交互规范。"),
    (
        "make it pop",
        re.compile(rf"{_ASCII_L}make\s+it\s+pop{_ASCII_R}", re.IGNORECASE),
        "明确唯一 Primary CTA 主按钮与正文/边界对比度阈值，避免满屏高饱和色块。",
    ),
    (
        "ultra modern",
        re.compile(rf"{_ASCII_L}ultra[-\s]+modern{_ASCII_R}", re.IGNORECASE),
        "替换为具体排版骨架（如 Bento Grid / Master-Detail）与原生交互规范。",
    ),
)

# (规范名称, 候选提示词检出正则, 原需求/白名单放行正则)
STACK_KEYWORDS: tuple[tuple[str, re.Pattern[str], re.Pattern[str]], ...] = (
    (
        "React",
        re.compile(
            rf"(?:{_ASCII_L}(?:React|REACT)(?:\.js|JS|js)?(?!\s+to{_ASCII_R}){_ASCII_R}"
            rf"|{_ASCII_L}react(?:\.js|js|-dom|-router|-native){_ASCII_R}"
            rf"|{_ASCII_L}react(?=\s*(?:components?|hooks?|state|app|ui|tsx|jsx|组件|框架|项目|生态)){_ASCII_R}"
            rf"|(?:使用|采用|基于|用|改用|引入|写|搭建)\s*react{_ASCII_R})"
        ),
        re.compile(rf"{_ASCII_L}react(?:\.js|js)?{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Vue",
        re.compile(rf"{_ASCII_L}vue(?:\.js|js|2|3)?{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}vue(?:\.js|js|2|3)?{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Svelte",
        re.compile(rf"{_ASCII_L}svelte(?:kit)?{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}svelte(?:kit)?{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Next.js",
        re.compile(rf"{_ASCII_L}next\.?js{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}next\.?js{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Nuxt",
        re.compile(rf"{_ASCII_L}nuxt(?:\.?js)?{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}nuxt(?:\.?js)?{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Angular",
        re.compile(rf"{_ASCII_L}angular{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}angular{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Tailwind CSS",
        re.compile(rf"{_ASCII_L}tailwind(?:[\s-]*css)?{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}tailwind(?:[\s-]*css)?{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "shadcn/ui",
        re.compile(rf"{_ASCII_L}shadcn(?:/ui)?{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}shadcn(?:/ui)?{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Ant Design",
        re.compile(rf"{_ASCII_L}(?:ant[\s-]*design|antd){_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}(?:ant[\s-]*design|antd){_ASCII_R}", re.IGNORECASE),
    ),
    (
        "MUI",
        re.compile(rf"{_ASCII_L}(?:material[\s-]*ui|mui){_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}(?:material[\s-]*ui|mui){_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Chakra UI",
        re.compile(rf"{_ASCII_L}chakra(?:[\s-]*ui)?{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}chakra(?:[\s-]*ui)?{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Element Plus",
        re.compile(rf"{_ASCII_L}element[\s-]*(?:plus|ui){_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}element[\s-]*(?:plus|ui){_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Framer Motion",
        re.compile(rf"{_ASCII_L}framer[\s-]+motion{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}framer[\s-]+motion{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "GSAP",
        re.compile(rf"{_ASCII_L}gsap{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}gsap{_ASCII_R}", re.IGNORECASE),
    ),
    (
        "Three.js",
        re.compile(rf"{_ASCII_L}three\.?js{_ASCII_R}", re.IGNORECASE),
        re.compile(rf"{_ASCII_L}three\.?js{_ASCII_R}", re.IGNORECASE),
    ),
)


def _is_negated_match(text: str, start: int) -> bool:
    """判断位于 start 处的匹配是否处于同一子句的否定/禁用前缀作用域内。"""
    window = text[max(0, start - 36) : start]
    clause = CLAUSE_SPLIT_RE.split(window)[-1]
    return bool(NEGATION_PREFIX_RE.search(clause))


def _has_positive_match(pattern: re.Pattern[str], text: str) -> bool:
    for match in pattern.finditer(text):
        if not _is_negated_match(text, match.start()):
            return True
    return False


def _has_negated_match(pattern: re.Pattern[str], text: str) -> bool:
    for match in pattern.finditer(text):
        if _is_negated_match(text, match.start()):
            return True
    return False


def _parse_allowed_stacks(raw_values: list[str] | tuple[str, ...] | None) -> list[str]:
    if not raw_values:
        return []
    parsed: list[str] = []
    for entry in raw_values:
        for part in re.split(r"[,，;；]+", entry):
            cleaned = part.strip()
            if cleaned:
                parsed.append(cleaned)
    return parsed


def lint_prompt(
    prompt_text: str,
    *,
    scope: str = "page",
    original_text: str = "",
    allowed_stacks: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    if scope not in REQUIRED_BY_SCOPE:
        raise ValueError(f"不支持的 scope：{scope}")

    findings: list[dict[str, str]] = []
    covered_dimensions: list[str] = []
    missing_dimensions: list[str] = []

    for dim_key, (label, pattern, suggestion) in DIMENSION_PATTERNS.items():
        matched = bool(pattern.search(prompt_text))
        if not matched and dim_key == "visual_restraint":
            matched = _has_negated_match(VISUAL_RESTRAINT_NEGATED_SLOP_RE, prompt_text)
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

    for phrase, pattern, fix_hint in VAGUE_BUZZWORDS:
        if _has_positive_match(pattern, prompt_text):
            findings.append(
                {
                    "severity": "warning",
                    "code": "slop.vague-buzzword",
                    "label": phrase,
                    "message": f"包含易诱导模板感的空泛词「{phrase}」：{fix_hint}",
                }
            )

    allowed_list = _parse_allowed_stacks(allowed_stacks)
    allowed_lower = {item.lower() for item in allowed_list}
    allowed_context = " ".join(allowed_list)

    injected_stacks: list[str] = []
    if original_text.strip() or allowed_list:
        for stack_name, detect_pattern, allow_pattern in STACK_KEYWORDS:
            if not _has_positive_match(detect_pattern, prompt_text):
                continue
            allowed_by_original = bool(original_text.strip() and allow_pattern.search(original_text))
            allowed_by_flag = bool(
                allowed_list
                and (stack_name.lower() in allowed_lower or allow_pattern.search(allowed_context))
            )
            if not allowed_by_original and not allowed_by_flag:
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
        "allowed_stacks": allowed_list,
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
        "--allowed-stack",
        action="append",
        default=[],
        help="可选：显式放行已确认的仓库技术栈（支持重复传参或逗号分隔，如 React,Tailwind）",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="严格门禁模式：存在任何缺失维度或告警时返回非零退出码 1",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式报告")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.file is not None:
        try:
            prompt_text = args.file.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            msg = f"无法读取提示词文件 {args.file}：{exc}"
            if args.json:
                print(json.dumps({"error": msg}, ensure_ascii=False, indent=2))
            else:
                print(f"错误：{msg}", file=sys.stderr)
            return 2
    else:
        prompt_text = args.text or ""

    report = lint_prompt(
        prompt_text,
        scope=args.scope,
        original_text=args.original,
        allowed_stacks=args.allowed_stack,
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
