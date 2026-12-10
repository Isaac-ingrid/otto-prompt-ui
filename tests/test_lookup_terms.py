import io
import json
import unittest
from contextlib import redirect_stdout

from scripts.lookup_terms import load_lexicon, main, sanitize_query, search_lexicon


class TestLookupTerms(unittest.TestCase):
    def test_lexicon_schema_integrity(self) -> None:
        data = load_lexicon()
        self.assertGreaterEqual(len(data.get("terms", [])), 20)
        self.assertGreaterEqual(len(data.get("anti_slop", [])), 8)
        seen_ids: set[str] = set()
        for item in data["terms"]:
            self.assertNotIn(item["id"], seen_ids)
            seen_ids.add(item["id"])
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

    def test_colloquial_lookup_hits_expected_term(self) -> None:
        res = search_lexicon("左边点列表右边直接看详情不用跳页", mode="terms", top_k=3)
        self.assertTrue(res["terms"])
        top_ids = [entry["item"]["id"] for entry in res["terms"]]
        self.assertIn("split-pane", top_ids)

    def test_anti_slop_lookup_hits_purple_gradient_and_nested_cards(self) -> None:
        res = search_lexicon("配色一股AI味全是紫蓝粉渐变和框套框", mode="anti-slop", top_k=3)
        self.assertTrue(res["anti_slop"])
        slop_ids = [entry["item"]["id"] for entry in res["anti_slop"]]
        self.assertTrue(
            "purple-neon-gradient" in slop_ids or "nested-card-matryoshka" in slop_ids
        )

    def test_cli_json_output_respects_top_limit(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["弹窗按Tab别跑到背景里去", "--mode", "terms", "--top", "2", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertLessEqual(len(payload["terms"]), 2)
        self.assertEqual(payload["terms"][0]["item"]["id"], "focus-trap-return")


if __name__ == "__main__":
    unittest.main()
