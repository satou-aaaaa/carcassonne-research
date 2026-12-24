"""テーマ局面を拾う scripts/theme_puzzles.py の判定（R-048 close_road）。"""

from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import theme_puzzles as tp

from carcassonne.state import State


def test_close_road_returns_my_meeple():
    """close_road の手は、前からいた自分の道のミープルを手元に戻す（置いた分を差し引いて増える）。"""
    found = 0
    for seed in range(4):
        st = State.new_game(seed)
        rng = random.Random(seed)
        while not st.over:
            me = st.player
            for m in st.legal_moves():
                nxt = st.copy()
                nxt.apply(m)
                placed = 1 if m.piece is not None else 0
                back = nxt.supply[me] - (st.supply[me] - placed)
                if tp.closes_my_road(st, m):
                    found += 1
                    assert back >= 1
                    assert tp.open_road_meeples(st, me) >= 1
                elif tp.open_road_meeples(st, me) == 0:
                    assert not tp.closes_my_road(st, m)
            st.apply(st.random_move(rng, 0.5))
    assert found > 0


def test_close_road_respects_max_supply():
    st = State.new_game(0)
    assert st.supply[st.player] == 7
    assert tp.close_road_moves(st, 6) == []
