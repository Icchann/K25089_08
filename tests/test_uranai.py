from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main


class UranaiAppTestCase(unittest.TestCase):
    """占いアプリの計算アルゴリズム・バリデーション・HTTPエンドポイントを検証するテスト。"""

    def setUp(self):
        main.app.config["TESTING"] = True
        main._recent_submissions.clear()
        self.client = main.app.test_client()

    def test_handout_calculation_example(self):
        """講義資料の具体例（現在日付 20261116、生年月日 2005-04-01、名前『愛工太郎』）で結果が 5 になることを確認する。"""
        result = main.evaluate_uranai(
            name_raw="愛工太郎",
            birthday_raw="2005-04-01",
            today_int=20261116,
        )
        self.assertTrue(result["is_valid"])
        self.assertEqual(result["rank"], 5)
        self.assertEqual(result["message"], main.URANAI_MESSAGES_BY_RANK[5])

    def test_all_five_ranks_are_reachable_by_changing_inputs(self):
        """生年月日または名前が変わると mod 5 の全インデックス（0〜4）に対応して 5, 1, 3, 2, 4 が返ることを確認する。"""
        # today_int = 20261127, name = "A" (1文字) のとき diff = 20261127 - birth_int
        expected_by_birth = {
            "2026-11-27": 5,  # diff=0 -> 0%5=0 -> 5
            "2026-11-26": 1,  # diff=1 -> 1%5=1 -> 1
            "2026-11-25": 3,  # diff=2 -> 2%5=2 -> 3
            "2026-11-24": 2,  # diff=3 -> 3%5=3 -> 2
            "2026-11-23": 4,  # diff=4 -> 4%5=4 -> 4
        }
        for birthday_str, expected_rank in expected_by_birth.items():
            result = main.evaluate_uranai(
                name_raw="A",
                birthday_raw=birthday_str,
                today_int=20261127,
            )
            self.assertTrue(result["is_valid"])
            self.assertEqual(result["rank"], expected_rank)
            self.assertEqual(result["message"], main.URANAI_MESSAGES_BY_RANK[expected_rank])

    def test_invalid_inputs_return_rank_1_and_error_message(self):
        """生年月日未入力・日付変換不可・名前未入力（空白のみ含む）のとき結果1と指定エラーメッセージになることを確認する。"""
        invalid_cases = [
            {"name": "愛工太郎", "birthday": ""},
            {"name": "愛工太郎", "birthday": None},
            {"name": "愛工太郎", "birthday": "invalid-date"},
            {"name": "愛工太郎", "birthday": "2026-02-30"},
            {"name": "愛工太郎", "birthday": "2026/04/01"},
            {"name": "愛工太郎", "birthday": "205-4-1"},
            {"name": "", "birthday": "2005-04-01"},
            {"name": "   ", "birthday": "2005-04-01"},
            {"name": None, "birthday": "2005-04-01"},
            {"name": "", "birthday": ""},
        ]
        for case in invalid_cases:
            with self.subTest(case=case):
                result = main.evaluate_uranai(
                    name_raw=case["name"],
                    birthday_raw=case["birthday"],
                    today_int=20261116,
                )
                self.assertFalse(result["is_valid"])
                self.assertEqual(result["rank"], 1)
                self.assertEqual(result["message"], "入力不備で占えませんでした")

    def test_uranai_http_endpoints(self):
        """GET /uranai および POST /uranai/play が正常に応答することを確認する。"""
        form_res = self.client.get("/uranai")
        self.assertEqual(form_res.status_code, 200)
        form_html = form_res.get_data(as_text=True)
        self.assertIn('action="/uranai/play"', form_html)
        self.assertIn("占う", form_html)

        valid_res = self.client.post(
            "/uranai/play",
            data={"name": "愛工太郎", "birthday": "2005-04-01"},
        )
        self.assertEqual(valid_res.status_code, 200)
        valid_html = valid_res.get_data(as_text=True)
        self.assertIn("愛工太郎", valid_html)
        self.assertIn("2005-04-01", valid_html)

        invalid_res = self.client.post(
            "/uranai/play",
            data={"name": "", "birthday": "not-a-date"},
        )
        self.assertEqual(invalid_res.status_code, 200)
        invalid_html = invalid_res.get_data(as_text=True)
        self.assertIn("入力不備で占えませんでした", invalid_html)
        self.assertIn('<strong class="rank_number">1</strong>', invalid_html)

    def test_uranai_css_asset_is_served(self):
        """占い画面用のカスタムCSS（/static/uranai.css）が配信され、5段階テーマとメーター定義を含むことを確認する。"""
        css_res = self.client.get("/static/uranai.css")
        self.assertEqual(css_res.status_code, 200)
        css_text = css_res.get_data(as_text=True)
        self.assertIn(".fortune_meter", css_text)
        self.assertIn(".rank_theme_5", css_text)
        css_res.close()

    def test_uranai_noscript_messages(self):
        """占い入力画面・結果画面の双方に JS 無効時の noscript 案内が含まれることを確認する。"""
        form_html = self.client.get("/uranai").get_data(as_text=True)
        self.assertIn("<noscript>", form_html)
        self.assertIn("JavaScriptが無効になっています。", form_html)

        play_html = self.client.post(
            "/uranai/play",
            data={"name": "愛工太郎", "birthday": "2005-04-01"},
        ).get_data(as_text=True)
        self.assertIn("<noscript>", play_html)
        self.assertIn("JavaScriptが無効になっています。", play_html)

    def test_uranai_rapid_click_guard_and_idempotent_post(self):
        """占い入力画面に連打防止スクリプトとトークンが含まれ、同一トークン連打時も一貫した結果が返ることを確認する。"""
        form_html = self.client.get("/uranai").get_data(as_text=True)
        self.assertIn("form_guard.js", form_html)
        self.assertIn('name="submission_token"', form_html)

        payload = {
            "name": "愛工太郎",
            "birthday": "2005-04-01",
            "submission_token": "uranai-token-1",
        }
        with patch("main.evaluate_uranai", wraps=main.evaluate_uranai) as wrapped_eval:
            first_html = self.client.post("/uranai/play", data=payload).get_data(as_text=True)
            second_html = self.client.post("/uranai/play", data=payload).get_data(as_text=True)
            self.assertEqual(wrapped_eval.call_count, 1)
            self.assertEqual(first_html, second_html)

    def test_uranai_invisible_characters_only_are_rejected(self):
        """ゼロ幅文字・BOM・制御文字・不可視フィラー・孤立結合文字のみの名前は未入力扱いで結果1になることを確認する。"""
        invisible_names = [
            "\u200b",          # ゼロ幅スペース
            "\u200c\u200d",    # ZWNJ + ZWJ
            "\ufeff",          # BOM
            "\u3164\uffa0",    # ハングルフィラー
            "\u2800",          # 点字空白
            "\x00\x07\x1f",    # C0制御文字
            "\u202e",          # 双方向制御文字 (RLO)
            "\u0301\u3099",    # 基底文字のない結合文字のみ
        ]
        for invisible_name in invisible_names:
            with self.subTest(invisible_name=repr(invisible_name)):
                result = main.evaluate_uranai(
                    name_raw=invisible_name,
                    birthday_raw="2005-04-01",
                    today_int=20261116,
                )
                self.assertFalse(result["is_valid"])
                self.assertEqual(result["rank"], 1)
                self.assertEqual(result["message"], "入力不備で占えませんでした")
                self.assertEqual(result["name"], "未入力")

    def test_uranai_out_of_utf8_bytes_and_surrogates_are_handled_safely(self):
        """UTF-8範囲外の生バイト列・パーセントエンコード非UTF-8・単独サロゲート・非文字で500エラーにならず結果1になることを確認する。"""
        # 1. 生の非UTF-8バイト列POST
        raw_invalid_res = self.client.post(
            "/uranai/play",
            data=b"name=\xff\xfe&birthday=2005-04-01",
            content_type="application/x-www-form-urlencoded",
        )
        self.assertEqual(raw_invalid_res.status_code, 200)
        raw_invalid_html = raw_invalid_res.get_data(as_text=True)
        self.assertIn("入力不備で占えませんでした", raw_invalid_html)

        # 2. Shift_JISバイト列がパーセントエンコードされたPOST (%82%A0 = 'あ' in Shift_JIS)
        percent_sjis_res = self.client.post(
            "/uranai/play",
            data="name=%82%A0&birthday=2005-04-01",
            content_type="application/x-www-form-urlencoded",
        )
        self.assertEqual(percent_sjis_res.status_code, 200)
        self.assertIn("入力不備で占えませんでした", percent_sjis_res.get_data(as_text=True))

        # 3. 単独サロゲート・置換文字・非文字が関数に直接渡された場合もクラッシュせず拒否される
        for corrupted_name in ["\ud800太郎", "太郎\ufffd", "太郎\ufffe"]:
            with self.subTest(corrupted_name=repr(corrupted_name)):
                result = main.evaluate_uranai(
                    name_raw=corrupted_name,
                    birthday_raw="2005-04-01",
                    today_int=20261116,
                )
                self.assertFalse(result["is_valid"])
                self.assertEqual(result["rank"], 1)
                self.assertEqual(result["name"], "不正な文字入力")

        # 4. UTF-8範囲内の追加漢字面（U+20A64 '𠩤' 等）は正常に占えてそのまま表示される
        supplementary_res = self.client.post(
            "/uranai/play",
            data={"name": "冨𠩤 樹", "birthday": "2005-04-01"},
        )
        self.assertEqual(supplementary_res.status_code, 200)
        supplementary_html = supplementary_res.get_data(as_text=True)
        self.assertIn("冨𠩤 樹", supplementary_html)
        self.assertNotIn("入力不備で占えませんでした", supplementary_html)

    def test_uranai_xss_escaping_and_invalid_birthday_no_echo(self):
        """名前のスクリプト文字列はエスケープ表示され、不正な birthday 文字列はそのまま反射表示されないことを確認する。"""
        xss_name_res = self.client.post(
            "/uranai/play",
            data={"name": '<script>alert("xss")</script>', "birthday": "2005-04-01"},
        )
        self.assertEqual(xss_name_res.status_code, 200)
        xss_name_html = xss_name_res.get_data(as_text=True)
        self.assertNotIn('<script>alert("xss")</script>', xss_name_html)
        self.assertIn("&lt;script&gt;alert(&#34;xss&#34;)&lt;/script&gt;", xss_name_html)
        self.assertIn("script-src 'self'", xss_name_res.headers.get("Content-Security-Policy", ""))

        xss_birth_res = self.client.post(
            "/uranai/play",
            data={"name": "愛工太郎", "birthday": "<img src=x onerror=alert(1)>"},
        )
        self.assertEqual(xss_birth_res.status_code, 200)
        xss_birth_html = xss_birth_res.get_data(as_text=True)
        self.assertIn("入力不備で占えませんでした", xss_birth_html)
        self.assertIn("不正な日付形式", xss_birth_html)
        self.assertNotIn("onerror", xss_birth_html)


if __name__ == "__main__":
    unittest.main()
