from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main


class JankenAppTestCase(unittest.TestCase):
    """じゃんけんアプリのルーティング・通常モード・接待モードを検証するテスト。"""

    def setUp(self):
        main.app.config["TESTING"] = True
        main._recent_submissions.clear()
        self.client = main.app.test_client()

    def test_index_and_janken_form_pages(self):
        """トップページとじゃんけん入力画面に接待モードチェックボックスが存在することを確認する。"""
        index_res = self.client.get("/")
        self.assertEqual(index_res.status_code, 200)
        self.assertIn("/janken", index_res.get_data(as_text=True))

        form_res = self.client.get("/janken")
        self.assertEqual(form_res.status_code, 200)
        form_html = form_res.get_data(as_text=True)
        self.assertIn('id="is_settai"', form_html)
        self.assertIn('name="is_settai"', form_html)

    def test_normal_mode_late_hand_and_default_name(self):
        """通常モードで手未選択・名前空白のみの場合、『名無しさん』かつ『後出しはダメです。』になることを確認する。"""
        res = self.client.post("/janken/play", data={"name": "   "})
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("名無しさん", html)
        self.assertIn("後出しはダメです。", html)
        self.assertIn("mark_batsu.png", html)

    def test_normal_mode_win_lose_draw(self):
        """通常モードで乱数を固定し、勝ち・負け・あいこの判定が正しいことを確認する。"""
        with patch("main.random.choice", return_value="scissor"):
            win_res = self.client.post("/janken/play", data={"name": "太郎", "hand": "rock"})
            self.assertIn("太郎の勝ち", win_res.get_data(as_text=True))

            draw_res = self.client.post("/janken/play", data={"name": "太郎", "hand": "scissor"})
            self.assertIn("あいこ", draw_res.get_data(as_text=True))

            lose_res = self.client.post("/janken/play", data={"name": "太郎", "hand": "paper"})
            self.assertIn("太郎の負け", lose_res.get_data(as_text=True))

    def test_settai_mode_always_wins_for_each_hand(self):
        """接待モードONのとき、グー・チョキ・パーいずれを出してもCPUが負ける手を出しプレイヤーが勝つことを確認する。"""
        expected_cpu_img = {
            "rock": "janken_choki.png",
            "scissor": "janken_pa.png",
            "paper": "janken_gu.png",
        }
        for hand, cpu_img in expected_cpu_img.items():
            res = self.client.post(
                "/janken/play",
                data={"name": "花子", "hand": hand, "is_settai": "on"},
            )
            self.assertEqual(res.status_code, 200)
            html = res.get_data(as_text=True)
            self.assertIn("花子の勝ち", html)
            self.assertIn(cpu_img, html)

    def test_settai_mode_late_hand_defaults_to_rock_and_wins(self):
        """接待モードONかつ手未選択（後出し）のとき、グーが出た扱いになりCPUがチョキを出して勝つことを確認する。"""
        res = self.client.post(
            "/janken/play",
            data={"name": "社長", "is_settai": "on"},
        )
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("社長の勝ち", html)
        self.assertIn("janken_gu.png", html)
        self.assertIn("janken_choki.png", html)
        self.assertNotIn("mark_batsu.png", html)

    def test_win_message_is_red_only_when_player_wins(self):
        """プレイヤーが勝った場合のみ結果メッセージの h2 タグが赤文字になり、それ以外では赤文字にならないことを確認する。"""
        with patch("main.random.choice", return_value="scissor"):
            win_html = self.client.post("/janken/play", data={"name": "太郎", "hand": "rock"}).get_data(as_text=True)
            self.assertIn('<h2 style="color: red;">太郎の勝ち</h2>', win_html)

            draw_html = self.client.post("/janken/play", data={"name": "太郎", "hand": "scissor"}).get_data(as_text=True)
            self.assertIn("<h2>あいこ</h2>", draw_html)
            self.assertNotIn('style="color: red;"', draw_html)

            lose_html = self.client.post("/janken/play", data={"name": "太郎", "hand": "paper"}).get_data(as_text=True)
            self.assertIn("<h2>太郎の負け</h2>", lose_html)
            self.assertNotIn('style="color: red;"', lose_html)

        late_html = self.client.post("/janken/play", data={"name": "太郎"}).get_data(as_text=True)
        self.assertIn("<h2>後出しはダメです。</h2>", late_html)
        self.assertNotIn('style="color: red;"', late_html)

    def test_noscript_messages_and_fallback_navigation(self):
        """JS無効環境向けにトップ・入力・結果画面に noscript 案内と代替戻るリンクが含まれることを確認する。"""
        index_html = self.client.get("/").get_data(as_text=True)
        self.assertIn("<noscript>", index_html)
        self.assertIn("JavaScriptが無効", index_html)

        form_html = self.client.get("/janken").get_data(as_text=True)
        self.assertIn("<noscript>", form_html)
        self.assertIn("JavaScriptが無効になっています。", form_html)

        play_html = self.client.post("/janken/play", data={"name": "太郎", "hand": "rock"}).get_data(as_text=True)
        self.assertIn("<noscript>", play_html)
        self.assertIn("JavaScriptが無効になっています。", play_html)
        self.assertIn('<a href="/janken" id="history_back_btn" class="action_button">戻る</a>', play_html)
        self.assertIn('<a href="/janken">じゃんけん入力画面へ戻る</a>', play_html)

    def test_rapid_click_guard_assets_and_idempotent_submission(self):
        """外部JSによる連打ガード配信・非disabledロック制御と、同一トークン短時間連打時にCPUの手が引き直されないことを確認する。"""
        form_html = self.client.get("/janken").get_data(as_text=True)
        self.assertIn("form_guard.js", form_html)
        self.assertIn('name="submission_token"', form_html)

        js_res = self.client.get("/static/form_guard.js")
        self.assertEqual(js_res.status_code, 200)
        js_text = js_res.get_data(as_text=True)
        self.assertIn("attachFormSubmitGuard", js_text)
        self.assertIn("attachHistoryBackGuard", js_text)
        self.assertIn("resetHistoryBackState", js_text)
        self.assertIn("history_back_btn", js_text)
        self.assertNotIn(".disabled = true", js_text)
        js_res.close()

        # 初回が勝ち(cpu=scissor)、2回目に乱数が呼ばれた場合は負け(cpu=paper)になるよう設定する
        with patch("main.random.choice", side_effect=["scissor", "paper"]) as mocked_choice:
            first_html = self.client.post(
                "/janken/play",
                data={"name": "太郎", "hand": "rock", "submission_token": "token-rapid-1"},
            ).get_data(as_text=True)
            second_html = self.client.post(
                "/janken/play",
                data={"name": "太郎", "hand": "rock", "submission_token": "token-rapid-1"},
            ).get_data(as_text=True)

            self.assertEqual(mocked_choice.call_count, 1)
            self.assertIn("太郎の勝ち", first_html)
            self.assertIn("太郎の勝ち", second_html)
            self.assertIn('id="history_back_btn"', first_html)
            self.assertNotIn("onclick=", first_html)

            # 別トークン（通常の再プレイ）では新しく抽選されることを確認する
            third_html = self.client.post(
                "/janken/play",
                data={"name": "太郎", "hand": "rock", "submission_token": "token-rapid-2"},
            ).get_data(as_text=True)
            self.assertEqual(mocked_choice.call_count, 2)
            self.assertIn("太郎の負け", third_html)

    def test_rapid_submission_cache_expires_after_window(self):
        """連打判定ウィンドウ経過後は同一トークンでも新規抽選されることを確認する。"""
        base_monotonic_seconds = 100.0
        within_window_offset_seconds = 0.5
        after_window_margin_seconds = 0.5
        expired_monotonic_seconds = (
            base_monotonic_seconds
            + main.RAPID_SUBMIT_WINDOW_SECONDS
            + after_window_margin_seconds
        )
        cache_key = ("janken_play", "token-expire", ("太郎", "rock", False))
        main.store_rapid_submission(
            cache_key,
            {"result_message": "太郎の勝ち"},
            now_monotonic=base_monotonic_seconds,
        )

        self.assertIsNotNone(
            main.get_cached_rapid_submission(
                cache_key,
                now_monotonic=base_monotonic_seconds + within_window_offset_seconds,
            )
        )
        self.assertIsNone(
            main.get_cached_rapid_submission(
                cache_key,
                now_monotonic=expired_monotonic_seconds,
            )
        )

    def test_janken_xss_payload_is_escaped_and_name_preserved(self):
        """名前にスクリプト断片が含まれても実行不能にエスケープされた上で文字列としてそのまま表示されることを確認する。"""
        xss_name = '<script>alert("xss")</script>'
        with patch("main.random.choice", return_value="scissor"):
            res = self.client.post("/janken/play", data={"name": xss_name, "hand": "rock"})

        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;alert(&#34;xss&#34;)&lt;/script&gt;の勝ち", html)

        csp_header = res.headers.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self'", csp_header)
        self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(res.headers.get("X-Frame-Options"), "DENY")

    def test_janken_tampered_hand_and_invisible_only_name(self):
        """hand パラメータ改ざん時に後出し扱いへ正規化され、不可視文字のみの名前は『名無しさん』になることを確認する。"""
        tampered_res = self.client.post(
            "/janken/play",
            data={"name": "\u200b\u200d\u3164", "hand": "<img src=x onerror=alert(1)>"},
        )
        self.assertEqual(tampered_res.status_code, 200)
        tampered_html = tampered_res.get_data(as_text=True)
        self.assertIn("名無しさん", tampered_html)
        self.assertIn("後出しはダメです。", tampered_html)
        self.assertIn("mark_batsu.png", tampered_html)
        self.assertNotIn("onerror", tampered_html)

        # 可視文字と不可視文字が混在する場合は不可視文字のみ除去して名前を残す
        mixed_res = self.client.post(
            "/janken/play",
            data={"name": "<太郎>\u200b", "hand": "rock", "is_settai": "on"},
        )
        mixed_html = mixed_res.get_data(as_text=True)
        self.assertIn("&lt;太郎&gt;の勝ち", mixed_html)


if __name__ == "__main__":
    unittest.main()
