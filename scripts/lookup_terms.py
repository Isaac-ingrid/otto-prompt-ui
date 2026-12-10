#!/usr/bin/env python3
"""离线检索前端与交互双语术语及去模板感（Anti-Slop）修正指令。

仅使用 Python 3.10+ 标准库，自动脱敏输入中的代码块、本地路径与疑似凭据，
默认按克制注入原则返回得分最高的前 3 条匹配项。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


DEFAULT_LEXICON_PATH = (
    Path(__file__).resolve().parent.parent / "references" / "lexicon.json"
)

FENCED_CODE_RE = re.compile(r"```[\s\S]*?```")
UNCLOSED_FENCE_RE = re.compile(r"```[\s\S]*$")
PLACEHOLDER_RE = re.compile(r"\[(?:CODE_BLOCK|REDACTED_SECRET|REDACTED_PATH)\]")

SECRET_REDACT_PATTERNS = (
    re.compile(r"(?<![A-Za-z0-9_])(?:sk|glpat|xox[baprs])-[A-Za-z0-9_-]{16,}(?![A-Za-z0-9_])"),
    re.compile(r"(?<![A-Za-z0-9_])(?:gh[pousr]|npm)_[A-Za-z0-9]{20,}(?![A-Za-z0-9_])"),
    re.compile(r"(?<![A-Za-z0-9_])AIza[0-9A-Za-z_-]{20,}(?![A-Za-z0-9_])"),
    re.compile(r"(?<![A-Za-z0-9_])Bearer\s+[A-Za-z0-9._~+/-]+=*(?![A-Za-z0-9_])", re.IGNORECASE),
    re.compile(
        r"(?i)(?<![A-Za-z0-9_])(?:api[_-]?key|token|secret|password)\s*[:=]\s*"
        r"['\"]?[A-Za-z0-9_./+=:@-]{8,}['\"]?(?![A-Za-z0-9_])"
    ),
)

_PATH_BODY = r"[^\s'\"`\u4e00-\u9fff，。！？；：、（）【】《》「」『』,;:()\[\]{}]"
PATH_REDACT_PATTERNS = (
    re.compile(
        rf"(?<![A-Za-z0-9_])[A-Za-z]:(?:\\|/(?!/)){_PATH_BODY}+"
        rf"(?:[ ][A-Za-z0-9._-]+[\\/]{_PATH_BODY}*)*"
    ),
    re.compile(
        rf"(?<![A-Za-z0-9_])/(?:Users|home|root|var|etc|opt)/{_PATH_BODY}+"
    ),
)

EN_WORD_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
EN_STOP = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "into",
    "make",
    "page",
    "ui",
    "web",
    "app",
    "css",
    "html",
}
ZH_PARTICLES = set("的了是在有和与及把被让给个那种")
ZH_FILLER_RE = re.compile(r"(?:怎么|什么|一下|一点|比较|那个|这个|那种|这种)")
VALID_MODES = ("all", "terms", "anti-slop")
VALID_CATEGORIES = (
    "",
    "layout",
    "overlay_component",
    "interaction_state",
    "motion",
    "typography_a11y",
)


def sanitize_query(raw: str) -> str:
    """剥离围栏代码块、疑似密钥与本机路径，防止隐私字段进入检索回显。"""
    cleaned = FENCED_CODE_RE.sub(" [CODE_BLOCK] ", raw)
    cleaned = UNCLOSED_FENCE_RE.sub(" [CODE_BLOCK] ", cleaned)
    for pattern in SECRET_REDACT_PATTERNS:
        cleaned = pattern.sub("[REDACTED_SECRET]", cleaned)
    for pattern in PATH_REDACT_PATTERNS:
        cleaned = pattern.sub("[REDACTED_PATH]", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_tokens(text: str) -> tuple[set[str], set[str]]:
    cleaned_text = PLACEHOLDER_RE.sub(" ", text)
    lowered = cleaned_text.lower()
    en_tokens: set[str] = set()
    for tok in EN_WORD_RE.findall(lowered):
        if len(tok) >= 2 and tok not in EN_STOP:
            en_tokens.add(tok)
        if "-" in tok:
            for part in tok.split("-"):
                if len(part) >= 2 and part not in EN_STOP:
                    en_tokens.add(part)

    cjk_bigrams: set[str] = set()
    for chunk in CJK_RUN_RE.findall(lowered):
        if len(chunk) == 1:
            if chunk not in ZH_PARTICLES:
                cjk_bigrams.add(chunk)
        else:
            for idx in range(len(chunk) - 1):
                bg = chunk[idx : idx + 2]
                if not (bg[0] in ZH_PARTICLES and bg[1] in ZH_PARTICLES):
                    cjk_bigrams.add(bg)

        stripped = ZH_FILLER_RE.sub("", chunk)
        stripped = "".join(ch for ch in stripped if ch not in ZH_PARTICLES)
        if len(stripped) >= 2:
            for idx in range(len(stripped) - 1):
                cjk_bigrams.add(stripped[idx : idx + 2])
    return en_tokens, cjk_bigrams


def load_lexicon(lexicon_path: Path | None = None) -> dict[str, Any]:
    path = lexicon_path or DEFAULT_LEXICON_PATH
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("terms", []), list) or not isinstance(
        data.get("anti_slop", []), list
    ):
        raise ValueError(f"词表文件格式非法（需包含 terms 与 anti_slop 列表）：{path}")
    return data


def _ascii_bounded_contains(needle: str, haystack: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", haystack))


def _matches_field(query_lower: str, field_lower: str, *, min_cjk_len: int = 2) -> bool:
    if not query_lower or not field_lower:
        return False
    if field_lower.isascii() and len(field_lower) < 4:
        if _ascii_bounded_contains(field_lower, query_lower):
            return True
    elif field_lower in query_lower:
        return True

    if query_lower.isascii():
        if len(query_lower) >= 4 and query_lower in field_lower:
            return True
        if len(query_lower) >= 2 and _ascii_bounded_contains(query_lower, field_lower):
            return True
        return False

    return len(query_lower) >= min_cjk_len and query_lower in field_lower


def _score_text_fields(
    query_lower: str,
    q_en: set[str],
    q_bi: set[str],
    primary_fields: list[str],
    phrase_list: list[str],
    body_fields: list[str],
) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []

    for field in primary_fields:
        fl = field.lower()
        if not fl:
            continue
        if _matches_field(query_lower, fl, min_cjk_len=2):
            score += 12
            reasons.append(f"核心词匹配:{field}")

    for phrase in phrase_list:
        pl = phrase.lower()
        if not pl:
            continue
        if _matches_field(query_lower, pl, min_cjk_len=3):
            score += 10
            reasons.append(f"口语/症状匹配:{phrase}")

    combined_primary = " ".join(primary_fields + phrase_list)
    p_en, p_bi = _extract_tokens(combined_primary)
    en_hits = sorted(q_en & p_en)
    bi_hits = sorted(q_bi & p_bi)
    if en_hits:
        score += 4 * len(en_hits)
        reasons.append("英文词元:" + ",".join(en_hits[:4]))
    if bi_hits:
        score += 3 * len(bi_hits)
        reasons.append("中文语义片:" + ",".join(bi_hits[:5]))

    combined_body = " ".join(body_fields)
    b_en, b_bi = _extract_tokens(combined_body)
    body_en_hits = (q_en & b_en) - set(en_hits)
    body_bi_hits = (q_bi & b_bi) - set(bi_hits)
    score += 2 * len(body_en_hits) + len(body_bi_hits)

    return score, reasons


def search_lexicon(
    raw_query: str,
    *,
    mode: str = "all",
    category: str = "",
    top_k: int = 3,
    lexicon_path: Path | None = None,
) -> dict[str, Any]:
    if mode not in VALID_MODES:
        raise ValueError(f"不支持的 mode：{mode}")
    if category not in VALID_CATEGORIES:
        raise ValueError(f"不支持的 category：{category}")
    if top_k < 1:
        raise ValueError(f"top_k 必须 >= 1，收到：{top_k}")

    sanitized = sanitize_query(raw_query)
    search_text = re.sub(r"\s+", " ", PLACEHOLDER_RE.sub(" ", sanitized)).strip()
    q_lower = search_text.lower()
    q_en, q_bi = _extract_tokens(search_text)
    data = load_lexicon(lexicon_path)

    term_matches: list[dict[str, Any]] = []
    if mode in {"all", "terms"}:
        for item in data.get("terms", []):
            if category and item.get("category") != category:
                continue
            score, reasons = _score_text_fields(
                q_lower,
                q_en,
                q_bi,
                [item.get("id", ""), item.get("term_en", ""), item.get("term_zh", "")],
                list(item.get("colloquial", [])),
                [
                    item.get("plain_explain", ""),
                    item.get("prompt_snippet", ""),
                    item.get("boundary", ""),
                ],
            )
            if score > 0:
                term_matches.append(
                    {
                        "score": score,
                        "reasons": reasons[:3],
                        "item": item,
                    }
                )
        term_matches.sort(key=lambda entry: (-entry["score"], entry["item"].get("id", "")))

    slop_matches: list[dict[str, Any]] = []
    if mode in {"all", "anti-slop"} and not category:
        for item in data.get("anti_slop", []):
            score, reasons = _score_text_fields(
                q_lower,
                q_en,
                q_bi,
                [
                    item.get("id", ""),
                    item.get("code", ""),
                    item.get("name_zh", ""),
                    item.get("name_en", ""),
                    item.get("directive_verb", ""),
                ],
                list(item.get("symptoms", [])),
                [item.get("prompt_fix", "")],
            )
            if score > 0:
                slop_matches.append(
                    {
                        "score": score,
                        "reasons": reasons[:3],
                        "item": item,
                    }
                )
        slop_matches.sort(key=lambda entry: (-entry["score"], entry["item"].get("id", "")))

    return {
        "sanitized_query": sanitized,
        "mode": mode,
        "category": category or None,
        "top_k": top_k,
        "terms": term_matches[:top_k],
        "anti_slop": slop_matches[:top_k],
    }


def _format_human(result: dict[str, Any]) -> str:
    lines = [f"检索词（已脱敏）：{result['sanitized_query']}"]
    terms = result.get("terms", [])
    slops = result.get("anti_slop", [])

    if not terms and not slops:
        lines.append("未命中高置信离线词条；请查阅 references/ui-lexicon.md 或换用具体交互动作描述。")
        return "\n".join(lines)

    if terms:
        lines.append("\n[匹配术语（建议单次注入不超过 3 个）]")
        for idx, match in enumerate(terms, start=1):
            item = match["item"]
            lines.append(
                f"{idx}. {item.get('term_zh', '')} / {item.get('term_en', '')} "
                f"(category={item.get('category', '')}, score={match['score']})"
            )
            lines.append(f"   - 白话解释：{item.get('plain_explain', '')}")
            lines.append(f"   - 提示词片段：{item.get('prompt_snippet', '')}")
            lines.append(f"   - 误用边界：{item.get('boundary', '')}")

    if slops:
        lines.append("\n[匹配去模板感（Anti-Slop）修正指令]")
        for idx, match in enumerate(slops, start=1):
            item = match["item"]
            code_prefix = f"[{item['code']}] " if item.get("code") else ""
            lines.append(
                f"{idx}. {code_prefix}{item.get('name_zh', '')} "
                f"[{item.get('directive_verb', '')}] (score={match['score']})"
            )
            lines.append(f"   - 修正条款：{item.get('prompt_fix', '')}")

    return "\n".join(lines)


def _positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"必须为正整数：{raw}") from exc
    if value < 1:
        raise argparse.ArgumentTypeError("--top 必须为 >= 1 的正整数")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="离线检索前端与交互双语术语及去模板感修正指令"
    )
    parser.add_argument("query", nargs="?", default="", help="用户口语描述或待查前端术语")
    parser.add_argument("--query", dest="query_flag", default="", help="显式传入查询文本")
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default="all",
        help="检索范围：全部 / 仅术语 / 仅去模板感指令",
    )
    parser.add_argument(
        "--category",
        choices=VALID_CATEGORIES,
        default="",
        help="按术语分类过滤（仅对术语生效；传入后跳过 anti-slop）",
    )
    parser.add_argument(
        "--top",
        type=_positive_int,
        default=3,
        help="每类最多返回条数（默认 3，必须 >= 1，契合克制注入上限）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 结构")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.query.strip() and args.query_flag.strip():
        parser.error("位置参数 query 与 --query 不可同时传入")
    if args.mode == "anti-slop" and args.category:
        parser.error("--category 仅适用于 terms 或 all 模式，不可与 --mode anti-slop 同时使用")
    raw_query = (args.query_flag or args.query).strip()
    if not raw_query:
        parser.error("请提供查询文本，例如：lookup_terms.py \"左边列表右边详情\"")

    try:
        result = search_lexicon(
            raw_query,
            mode=args.mode,
            category=args.category,
            top_k=args.top,
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        msg = f"词表加载或检索失败：{exc}"
        if args.json:
            print(json.dumps({"error": msg}, ensure_ascii=False, indent=2))
        else:
            print(f"错误：{msg}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(_format_human(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
