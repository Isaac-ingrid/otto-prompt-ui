import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts.lookup_terms import (
    VALID_CATEGORIES,
    load_lexicon,
    main,
    sanitize_query,
    search_lexicon,
)


class TestLookupTerms(unittest.TestCase):
    def test_lexicon_schema_integrity(self) -> None:
        data = load_lexicon()
        self.assertGreaterEqual(len(data.get("terms", [])), 20)
        self.assertGreaterEqual(len(data.get("anti_slop", [])), 8)

        valid_nonempty_cats = {cat for cat in VALID_CATEGORIES if cat}
        seen_term_ids: set[str] = set()
        for item in data["terms"]:
            self.assertNotIn(item["id"], seen_term_ids)
            seen_term_ids.add(item["id"])
            self.assertIn(
                item.get("category"),
                valid_nonempty_cats,
                f"term {item['id']} category 不在 CLI 白名单中",
            )
            for key in (
                "id",
                "category",
                "term_en",
                "term_zh",
                "colloquial",
                "plain_explain",
                "prompt_snippet",
                "boundary",
            ):
                self.assertTrue(item.get(key), f"term {item['id']} 缺少 {key}")

        seen_slop_ids: set[str] = set()
        seen_slop_codes: set[str] = set()
        for item in data["anti_slop"]:
            self.assertNotIn(item["id"], seen_slop_ids)
            seen_slop_ids.add(item["id"])
            self.assertNotIn(item.get("code"), seen_slop_codes)
            seen_slop_codes.add(item["code"])
            for key in (
                "id",
                "code",
                "name_zh",
                "name_en",
                "symptoms",
                "directive_verb",
                "prompt_fix",
            ):
                self.assertTrue(item.get(key), f"anti_slop {item['id']} 缺少 {key}")

    def test_sanitize_query_strips_code_secrets_and_paths(self) -> None:
        dynamic_token = "s" + "k-" + ("a" * 26)
        dynamic_unix_path = "/" + "Users" + "/demo_acct/project/view.tsx"
        dynamic_win_path = "D:" + "\\workspace\\secret_view.tsx"
        raw = (
            f"帮我看看 {dynamic_unix_path} 和 {dynamic_win_path} 里 "
            f"token={dynamic_token} 的左边列表右边详情 ```const x = 1;```"
        )
        cleaned = sanitize_query(raw)
        self.assertNotIn(dynamic_token, cleaned)
        self.assertNotIn("demo_acct", cleaned)
        self.assertNotIn("secret_view.tsx", cleaned)
        self.assertNotIn("const x = 1", cleaned)
        self.assertIn("左边列表右边详情", cleaned)

    def test_sanitize_cjk_adjacent_secrets_paths_urls_and_unclosed_fence(self) -> None:
        sk_tok = "s" + "k-" + ("a" * 26)
        gh_tok = "gh" + "p_" + ("b" * 24)
        aiza_tok = "AI" + "za" + ("c" * 24)
        bearer_tok = "eyJ" + ("d" * 24)

        self.assertNotIn(sk_tok, sanitize_query(f"我的密钥{sk_tok}报错了"))
        self.assertNotIn(gh_tok, sanitize_query(f"泄露了{gh_tok}怎么办"))
        self.assertNotIn(aiza_tok, sanitize_query(f"带有{aiza_tok}密钥"))
        self.assertNotIn(bearer_tok, sanitize_query(f"请求头带Bearer {bearer_tok}失败"))
        self.assertNotIn("supersecret12345", sanitize_query("配置token=supersecret12345后失败"))

        # URL 不得被 Windows 盘符正则破坏
        url_cleaned = sanitize_query("参考 https://example.com/demo 和 http://foo.bar/a 做一个双栏页面")
        self.assertIn("https://example.com/demo", url_cleaned)
        self.assertIn("http://foo.bar/a", url_cleaned)

        # 路径紧接中文时不吞掉后续查询词，且支持常见含空格 Windows 目录
        win_cjk_path = "D:" + "\\work\\app.tsx"
        win_cjk = sanitize_query(f"看看{win_cjk_path}里的左边列表右边详情")
        self.assertNotIn("app.tsx", win_cjk)
        self.assertIn("左边列表右边详情", win_cjk)

        unix_cjk_path = "/" + "Users" + "/demo_user/app.tsx"
        unix_cjk = sanitize_query(f"看看{unix_cjk_path}里的底部抽屉")
        self.assertNotIn("demo_user", unix_cjk)
        self.assertIn("底部抽屉", unix_cjk)

        win_spaces_path = "C:" + "\\Program Files\\Demo App\\view.tsx"
        win_spaces = sanitize_query(f"检查 {win_spaces_path} 的按钮样式")
        self.assertNotIn("Program Files", win_spaces)
        self.assertNotIn("view.tsx", win_spaces)
        self.assertIn("按钮样式", win_spaces)

        # 未闭合围栏代码块也要脱敏
        unclosed = sanitize_query("做个卡片 ```ts\nconst leaked_secret = 42;")
        self.assertNotIn("leaked_secret", unclosed)
        self.assertIn("做个卡片", unclosed)

    def test_colloquial_lookup_hits_expected_term(self) -> None:
        res = search_lexicon("左边点列表右边直接看详情不用跳页", mode="terms", top_k=3)
        self.assertTrue(res["terms"])
        top_ids = [entry["item"]["id"] for entry in res["terms"]]
        self.assertIn("split-pane", top_ids)

    def test_domain_cjk_and_hyphenated_en_queries(self) -> None:
        for query in ("动效", "桌面端", "点击", "断点", "单页", "对比度", "焦点"):
            res = search_lexicon(query, mode="all", top_k=3)
            self.assertTrue(
                res["terms"] or res["anti_slop"],
                f"核心中文术语 {query!r} 不应返回空结果",
            )

        res_md = search_lexicon("master detail layout", mode="terms", top_k=3)
        self.assertTrue(res_md["terms"])
        self.assertEqual(res_md["terms"][0]["item"]["id"], "split-pane")

        res_fv = search_lexicon("add focus visible ring", mode="terms", top_k=3)
        self.assertTrue(res_fv["terms"])
        self.assertEqual(res_fv["terms"][0]["item"]["id"], "focus-visible-ring")

        # 2 字符英文停用/噪音子串不得误命中无关词条
        for short_noise in ("in", "to", "on"):
            res_noise = search_lexicon(short_noise, mode="terms", top_k=3)
            self.assertEqual(res_noise["terms"], [], f"{short_noise!r} 产生噪音命中: {res_noise['terms']}")

    def test_anti_slop_lookup_hits_purple_gradient_and_nested_cards(self) -> None:
        res = search_lexicon("配色一股AI味全是紫蓝粉渐变和框套框", mode="anti-slop", top_k=3)
        self.assertTrue(res["anti_slop"])
        slop_ids = [entry["item"]["id"] for entry in res["anti_slop"]]
        self.assertIn("purple-neon-gradient", slop_ids)
        self.assertIn("nested-card-matryoshka", slop_ids)

        # 人类可读输出应展示 anti_slop 编号（如 [S1]）
        human_buf = io.StringIO()
        with redirect_stdout(human_buf):
            code = main(["紫蓝粉渐变", "--mode", "anti-slop", "--top", "1"])
        self.assertEqual(code, 0)
        self.assertIn("[S1]", human_buf.getvalue())

    def test_malformed_lexicon_raises_clean_error_and_cli_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_lex = Path(tmpdir) / "bad.json"
            bad_lex.write_text("{broken json", encoding="utf-8")
            with self.assertRaises(json.JSONDecodeError):
                load_lexicon(bad_lex)

            non_dict = Path(tmpdir) / "list.json"
            non_dict.write_text("[]", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_lexicon(non_dict)

            # 模拟 CLI 加载异常时的结构化 JSON 报错与退出码 2
            import scripts.lookup_terms as mod

            orig_path = mod.DEFAULT_LEXICON_PATH
            try:
                mod.DEFAULT_LEXICON_PATH = bad_lex
                out_buf = io.StringIO()
                with redirect_stdout(out_buf):
                    rc = main(["双栏", "--json"])
                self.assertEqual(rc, 2)
                self.assertIn("error", json.loads(out_buf.getvalue()))
            finally:
                mod.DEFAULT_LEXICON_PATH = orig_path

    def test_category_mode_validation_and_empty_phrase_guard(self) -> None:
        with self.assertRaises(ValueError):
            search_lexicon("双栏", mode="invalid")
        with self.assertRaises(ValueError):
            search_lexicon("双栏", top_k=0)

        # category 过滤时跳过无 category 的 anti_slop
        cat_res = search_lexicon("紫粉渐变", mode="all", category="layout", top_k=3)
        self.assertEqual(cat_res["anti_slop"], [])

        # 脱敏占位符不得污染检索词元；空 phrase 不得产生全量误命中
        with tempfile.TemporaryDirectory() as tmpdir:
            custom_lex = Path(tmpdir) / "lex.json"
            custom_lex.write_text(
                json.dumps(
                    {
                        "terms": [
                            {
                                "id": "dummy",
                                "category": "layout",
                                "term_en": "Dummy",
                                "term_zh": "占位",
                                "colloquial": [""],
                                "plain_explain": "path secret code block",
                                "prompt_snippet": "x",
                                "boundary": "y",
                            }
                        ],
                        "anti_slop": [],
                    }
                ),
                encoding="utf-8",
            )
            res_empty = search_lexicon(r"D:\work\secret.tsx", lexicon_path=custom_lex)
            self.assertEqual(res_empty["terms"], [])

    def test_cli_json_output_respects_top_limit_and_zero_hit_human_fallback(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["弹窗按Tab别跑到背景里去", "--mode", "terms", "--top", "2", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertLessEqual(len(payload["terms"]), 2)
        self.assertEqual(payload["terms"][0]["item"]["id"], "focus-trap-return")

        miss_buf = io.StringIO()
        with redirect_stdout(miss_buf):
            miss_code = main(["zzzzUnmatchedQueryToken999", "--mode", "all"])
        self.assertEqual(miss_code, 0)
        self.assertIn("未命中高置信离线词条", miss_buf.getvalue())

    def test_cli_rejects_invalid_top_and_conflicting_query_args(self) -> None:
        for bad_argv in (
            ["双栏", "--top", "0"],
            ["双栏", "--query", "骨架屏"],
            ["紫粉渐变", "--mode", "anti-slop", "--category", "layout"],
        ):
            err_buf = io.StringIO()
            with redirect_stderr(err_buf), self.assertRaises(SystemExit) as ctx:
                main(bad_argv)
            self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
