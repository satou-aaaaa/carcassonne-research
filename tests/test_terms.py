"""画面の用語の決まり（「悪手」=最善手より10点以上の損、「最善手」=AIが一番よいと見た手）を守る。

みんなの対局は3点以上の損を数えるので「損した手」と呼ぶ（同じ言葉で別の基準を数えて食い違っていた、2026-12-22）。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_games_page_does_not_call_3_point_losses_blunders():
    html = (ROOT / "web" / "games_template.html").read_text(encoding="utf-8")
    # 対戦ページの悪手との違いを説明する1か所だけ
    assert html.count("悪手") == 1
    assert "対戦ページの「悪手」は10点以上の損" in html


def test_exam_uses_best_move_term():
    html = (ROOT / "web" / "exam_template.html").read_text(encoding="utf-8")
    assert "AIの一番の手" not in html
    assert "AIの答え" not in html
