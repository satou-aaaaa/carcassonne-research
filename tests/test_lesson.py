"""入門レッスン（play.html#lesson）の手順がエンジンで合法で、画面の説明文の点数と合うこと。"""

import re
from pathlib import Path

import pytest

from carcassonne import human_games as hg
from carcassonne.lesson import lesson_data, lesson_deck, load_lesson, play_lesson
from carcassonne.tiles import load_tileset

ROOT = Path(__file__).resolve().parents[1]
TS = load_tileset()


def test_lesson_moves_are_legal_and_scores_match():
    lesson = load_lesson()
    steps = play_lesson(lesson, TS)
    assert len(steps) == len(lesson["moves"])
    for m, (st, before, after) in zip(lesson["moves"], steps):
        exp = m.get("expect")
        if not exp:
            continue
        assert list(st.scores) == exp["scores"]
        if "projected_gain" in exp:
            assert after[0] - before[0] == exp["projected_gain"]


def test_lesson_deck_is_a_full_deck():
    deck = lesson_deck(load_lesson(), TS)
    assert len(deck) == sum(t.count for t in TS.types) - 1
    assert lesson_deck(load_lesson(), TS) == deck  # 決まった山札


def test_lesson_text_numbers_follow_the_engine():
    """説明文の「◯点」は、エンジンで検算した点と同じ数でなければならない。"""
    html = (ROOT / "web" / "play.html").read_text(encoding="utf-8")
    block = html[html.index("const LESSON = [") : html.index("];", html.index("const LESSON = ["))]
    steps = re.findall(r"\{title:.*?(?=\{title:|\Z)", block, re.DOTALL)
    human = [m for m in load_lesson()["moves"] if m["who"] == "human"]
    assert len(steps) == len(human) == 5
    want = [4, 2, 3, 4, 3]  # 都市の完成・道の見込み・道の完成・修道院の見込み・草原の見込み
    for i, (text, m) in enumerate(zip(steps, human)):
        exp = m["expect"]
        got = exp.get("gain", exp.get("projected_gain", exp["scores"][0]))
        assert got == want[i]
        if i != 1:
            assert f"{got}点" in text, (i, got)


def test_lesson_data_for_browser():
    d = lesson_data(TS)
    assert d["level"] == "greedy"
    assert [mv[4] for mv in d["moves"]] == [1, 0, 1, 0, 1, 0, 1, 0, 1]


def test_lesson_games_are_not_collected():
    from tests.test_human_games import make_record

    rec = make_record(1)
    hg.normalize(dict(rec), TS)  # レッスンの印がなければ受け付ける
    with pytest.raises(hg.RecordError, match="入門レッスン"):
        hg.normalize({**rec, "lesson": True}, TS)
