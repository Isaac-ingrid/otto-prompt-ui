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
SECRET_REDACT_PATTERNS = (
    re.compile(r"\b(?:sk|glpat|xox[baprs])-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\b(?:gh[pousr]|npm)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]+=*", re.IGNORECASE),
    re.compile(
        r"(?i)\b(?:api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?[A-Za-z0-9_./+=:@-]{8,}['\"]?"
    ),
)
PATH_REDACT_PATTERNS = (
    re.compile(r"[A-Za-z]:[\\/][^\s'\"`]+"),
    re.compile(r"(?<![A-Za-z0-9])/(?:Users|home|root|var|etc|opt)/[^\s'\"`]+"),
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
ZH_STOP_CHARS = set("的了是在有和与及把被让给做个一下一点那种怎么什么比较页面界面前端效果")


def sanitize_query(raw: str) -> str:
    """剥离围栏代码块、疑似密钥与本机路径，防止隐私字段进入检索回显。"""
    cleaned = FENCED_CODE_RE.sub(" [CODE_BLOCK] ", raw)
    for pattern in SECRET_REDACT_PATTERNS:
        cleaned = pattern.sub("[REDACTED_SECRET]", cleaned)
    for pattern in PATH_REDACT_PATTERNS:
        cleaned = pattern.sub("[REDACTED_PATH]", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_tokens(text: str) -> tuple[set[str], set[str]]:
    lowered = text.lower()
    en_tokens = {
        tok for tok in EN_WORD_RE.findall(lowered) if len(tok) >= 2 and tok not in EN_STOP
    }
    cjk_bigrams: set[str] = set()
    for chunk in CJK_RUN_RE.findall(lowered):
        filtered = "".join(ch for ch in chunk if ch not in ZH_STOP_CHARS)
        source = filtered if len(filtered) >= 2 else chunk
        if len(source) == 1:
            cjk_bigrams.add(source)
        else:
            for idx in range(len(source) - 1):
                cjk_bigrams.add(source[idx : idx + 2])
    return en_tokens, cjk_bigrams


def load_lexicon(lexicon_path: Path | None = None) -> dict[str, Any]:
    path = lexicon_path or DEFAULT_LEXICON_PATH
    return json.loads(path.read_text(encoding="utf-8"))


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
        if fl in query_lower or (len(query_lower) >= 2 and query_lower in fl):
            score += 12
            reasons.append(f"核心词匹配:{field}")

    for phrase in phrase_list:
        pl = phrase.lower()
        if pl in query_lower or (len(query_lower) >= 3 and query_lower in pl):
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
    sanitized = sanitize_query(raw_query)
    q_lower = sanitized.lower()
    q_en, q_bi = _extract_tokens(sanitized)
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
        term_matches.sort(key=lambda entry: (-entry["score"], entry["item"]["id"]))

    slop_matches: list[dict[str, Any]] = []
    if mode in {"all", "anti-slop"}:
        for item in data.get("anti_slop", []):
            score, reasons = _score_text_fields(
                q_lower,
                q_en,
                q_bi,
                [
                    item.get("id", ""),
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
        slop_matches.sort(key=lambda entry: (-entry["score"], entry["item"]["id"]))

    limit = max(1, top_k)
    return {
        "sanitized_query": sanitized,
        "mode": mode,
        "category": category or None,
        "top_k": limit,
        "terms": term_matches[:limit],
        "anti_slop": slop_matches[:limit],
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
                f"{idx}. {item['term_zh']} / {item['term_en']} "
                f"(category={item['category']}, score={match['score']})"
            )
            lines.append(f"   - 白话解释：{item['plain_explain']}")
            lines.append(f"   - 提示词片段：{item['prompt_snippet']}")
            lines.append(f"   - 误用边界：{item['boundary']}")

    if slops:
        lines.append("\n[匹配去模板感（Anti-Slop）修正指令]")
        for idx, match in enumerate(slops, start=1):
            item = match["item"]
            lines.append(
                f"{idx}. {item['name_zh']} [{item['directive_verb']}] (score={match['score']})"
            )
            lines.append(f"   - 修正条款：{item['prompt_fix']}")

    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="离线检索前端与交互双语术语及去模板感修正指令"
    )
    parser.add_argument("query", nargs="?", default="", help="用户口语描述或待查前端术语")
    parser.add_argument("--query", dest="query_flag", default="", help="显式传入查询文本")
    parser.add_argument(
        "--mode",
        choices=("all", "terms", "anti-slop"),
        default="all",
        help="检索范围：全部 / 仅术语 / 仅去模板感指令",
    )
    parser.add_argument(
        "--category",
        choices=(
            "",
            "layout",
            "overlay_component",
            "interaction_state",
            "motion",
            "typography_a11y",
        ),
        default="",
        help="按术语分类过滤",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=3,
        help="每类最多返回条数（默认 3，契合克制注入上限）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 结构")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    raw_query = (args.query_flag or args.query).strip()
    if not raw_query:
        parser.error("请提供查询文本，例如：lookup_terms.py \"左边列表右边详情\"")

    result = search_lexicon(
        raw_query,
        mode=args.mode,
        category=args.category,
        top_k=args.top,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(_format_human(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
