"""対戦ページの「この局面を問題に送る」で届く局面の受け取り（src/carcassonne/quiz_submissions.py）。"""

from __future__ import annotations

import json
import random
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from carcassonne import human_games as hg
from carcassonne import quiz_submissions as qs
from carcassonne.state import State
from carcassonne.tiles import load_tileset

TS = load_tileset()
ROOT = Path(__file__).resolve().parents[1]


def make_position(seed: int, plies: int = 20, human_seat: int | None = None) -> dict:
    """Python 版でランダムに途中まで指し、対戦ページが送るのと同じ形の局面にする（手番の人が human_seat）。"""
    rng = random.Random(seed)
    deck = [i for i, t in enumerate(TS.types) for _ in range(t.count)]
    deck.remove(TS.start)
    rng.shuffle(deck)
    st = State(deck, TS)
    moves = []
    for _ in range(plies):
        m = st.random_move(rng, 0.5)
        moves.append([m.x, m.y, m.variant, -1 if m.piece is None else m.piece])
        st.apply(m)
    seat = st.player if human_seat is None else human_seat
    return {"quiz": 1, "v": 1, "deck": deck, "moves": moves, "human_seat": seat, "level": "strong",
            "ai": "gen1", "coach": False, "hints": 0, "undos": 0, "scores": list(st.scores),
            "name": "山田"}  # fmt: skip


def test_normalize_accepts_human_turn_position():
    pos = make_position(1)
    out = qs.normalize(pos, TS)
    assert out["moves"] == pos["moves"] and out["name"] == "山田"
    assert set(out) == {"v", "deck", "moves", "human_seat", "level", "name"}
    assert qs.key(out) == qs.key(qs.normalize(json.loads(json.dumps(pos)), TS))


@pytest.mark.parametrize(
    ("change", "msg"),
    [
        (lambda p: p.update(human_seat=1 - p["human_seat"]), "人の手番"),
        (lambda p: p.update(lesson=True), "レッスン"),
        (lambda p: p.update(moves=p["moves"][:2], human_seat=0), "手数"),
        (lambda p: p.update(quiz=2), "問題の局面"),
        (lambda p: p["moves"].__setitem__(5, [40, 40, 0, -1]), "6手目"),
        (lambda p: p.update(level="god"), "level"),
    ],
)
def test_normalize_rejects_bad_positions(change, msg):
    pos = make_position(2)
    change(pos)
    with pytest.raises(hg.RecordError, match=msg):
        qs.normalize(pos, TS)


def test_finished_game_is_not_a_position():
    from tests.test_human_games import make_record

    rec = {"quiz": 1, **make_record(3)}
    with pytest.raises(hg.RecordError):
        qs.normalize(rec, TS)


def test_form_rows_split_games_and_positions(tmp_path):
    """同じフォームに棋譜と局面が混ざっても、それぞれの置き場に1回だけ入る。待たせた棋譜にも数えない。"""
    from tests.test_human_games import make_record

    game = json.dumps(make_record(7))
    pos = json.dumps(make_position(8), ensure_ascii=False)
    assert qs.is_quiz(pos) and hg.is_quiz(pos) and not qs.is_quiz(game)
    rows = [("2026/12/01 3:00:00", game), ("2026/12/01 3:01:00", pos), ("2026/12/01 3:02:00", pos),
            ("2026/12/01 3:03:00", '{"quiz":1,"v":1}')]  # fmt: skip
    got = hg.ingest_rows([t for _, t in rows], tmp_path / "g.jsonl", TS)
    assert (got["added"], got["invalid"], got["quiz"]) == (1, 0, 3)
    q = qs.ingest_rows(rows, tmp_path / "q.jsonl", TS)
    assert (q["added"], q["duplicate"], q["invalid"]) == (1, 1, 1)
    saved = qs.load(tmp_path / "q.jsonl")
    assert len(saved) == 1 and saved[0]["t"] == "2026/12/01 3:01:00" and saved[0]["name"] == "山田"
    again = qs.ingest_rows(rows, tmp_path / "q.jsonl", TS)  # 表には残り続けるので、次の日も足さない
    assert again["added"] == 0 and len(qs.load(tmp_path / "q.jsonl")) == 1
    late = hg.late_rows(rows[1:3], set(), datetime(2026, 12, 9, tzinfo=UTC))
    assert late == []


def test_report_lists_candidates():
    sys.path.insert(0, str(ROOT / "scripts"))
    import quiz_submissions as script

    p = {"key": "abc", "t": "2026/12/01 3:01:00", **qs.normalize(make_position(9), TS)}
    ev = {"abc": {"key": "abc", "gap": 3.2, "n_moves": 12, "top": [{"move": [1, 2, 0, None]}]}}
    md = script.report_md([p], ev)
    assert "| ◎ | `abc` | 2026/12/01 | 21 | strong | 山田 | 12 | 3.2 | [1, 2, 0, None] |" in md
    assert "未評価" in script.report_md([p], {})


@pytest.mark.slow
def test_evaluate_gives_best_moves():
    sys.path.insert(0, str(ROOT / "scripts"))
    import quiz_submissions as script

    p = {"key": "0123abcd", **qs.normalize(make_position(4, plies=30), TS)}
    r = script.evaluate(p, sims=60)
    assert r["n_moves"] >= 2 and r["top"][0]["diff"] >= r["top"][1]["diff"]
    assert r["gap"] == round(r["top"][0]["diff"] - r["top"][1]["diff"], 2) and r["ply"] == 31


@pytest.mark.skipif(__import__("shutil").which("node") is None, reason="node が必要")
def test_browser_position_record_is_accepted():
    """公開ページ（JavaScript）が「問題に送る」で書き出す局面を、Python 側がそのまま受け取れる。"""
    from tests.test_play_js import run_js

    for pos in run_js({"cmd": "position", "seeds": [5, 6]}):
        out = qs.normalize(pos, TS)
        assert out["moves"] == pos["moves"]
