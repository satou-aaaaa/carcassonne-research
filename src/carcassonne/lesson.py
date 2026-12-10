"""対戦ページの入門レッスン（play.html#lesson）の山札と手順。

元は data/lesson.json。人（先手）とAI（後手）が決まった手を交互に置き、都市・道・修道院・草原の点の入り方を
1つずつ見せる。山札は手順のタイルを先に、残りを seed で混ぜて後ろに並べる（レッスンのあとはそのままAIと対局する）。
ブラウザ（web/play_local.js の LessonGame）には build_play_page.py が lesson_data() を渡す。
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from .state import Move, State
from .tiles import TileSet, load_tileset

ROOT = Path(__file__).resolve().parents[2]
LESSON = ROOT / "data" / "lesson.json"


def load_lesson() -> dict:
    return json.loads(LESSON.read_text(encoding="utf-8"))


def lesson_deck(lesson: dict, ts: TileSet) -> list[int]:
    """開始タイルを除く71枚の山札（種別index）。手順のタイルが先頭に、その順で並ぶ。"""
    index = {t.id: i for i, t in enumerate(ts.types)}
    head = [index[m["tile"]] for m in lesson["moves"]]
    rest = [i for i, t in enumerate(ts.types) for _ in range(t.count)]
    rest.remove(ts.start)
    for t in head:
        rest.remove(t)
    random.Random(lesson["seed"]).shuffle(rest)
    return head + rest


def play_lesson(lesson: dict | None = None, ts: TileSet | None = None):
    """手順を順に置き、各手のあとの (State の複製, 手の前の予想点, 手のあとの予想点) を返す。合法でなければ止める。"""
    lesson = lesson or load_lesson()
    ts = ts or load_tileset()
    st = State(lesson_deck(lesson, ts), ts)
    out = []
    for i, m in enumerate(lesson["moves"]):
        seat = 0 if m["who"] == "human" else 1
        if st.player != seat:
            raise ValueError(f"{i}手目: 手番が違う")
        if ts.types[st.current].id != m["tile"]:
            raise ValueError(f"{i}手目: 引いたタイルが {m['tile']} でない")
        mv = Move(m["x"], m["y"], m["v"], m["piece"])
        if mv not in st.legal_moves():
            raise ValueError(f"{i}手目: 置けない手 {mv}")
        if (
            m.get("kind")
            and ts.types[st.current].variants[m["v"]].pieces[m["piece"]].kind != m["kind"]
        ):
            raise ValueError(f"{i}手目: ミープルの種類が {m['kind']} でない")
        before = st.projected_scores()
        st.apply(mv)
        out.append((st.copy(), before, st.projected_scores()))
    return out


def lesson_data(ts: TileSet | None = None) -> dict:
    """ブラウザ用: 山札と手（[x, y, 向き, 断片 or null, 人なら 1]）と、レッスン後のAIの強さ。"""
    ts = ts or load_tileset()
    lesson = load_lesson()
    play_lesson(lesson, ts)  # 置けない手順は公開しない
    return {
        "deck": lesson_deck(lesson, ts),
        "moves": [
            [m["x"], m["y"], m["v"], m["piece"], 1 if m["who"] == "human" else 0]
            for m in lesson["moves"]
        ],
        "level": lesson["after_level"],
        "seed": lesson["seed"],
    }
