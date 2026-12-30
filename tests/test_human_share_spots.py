"""人の棋譜で相乗りの口を作った手を拾う scripts/human_share_spots.py（R-051）。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import human_share_spots as hs
import theme_puzzles as tp

from carcassonne import human_games as hg


def test_spot_moves_are_human_turns_that_add_spots():
    """拾った手は人の手番で、その手のあとに口の数が増えている。state_at は同じ局面を作り直す。"""
    found = 0
    for g in hg.load(ROOT / "data" / "human_games.jsonl")[:15]:
        for hit in hs.spot_moves(g):
            st, _, history = hs.state_at(g, hit["ply"])
            assert len(history) == hit["ply"]
            assert st.player == g["human_seat"]
            assert tp.share_spots(st, st.player) == hit["before"] < hit["after"]
            found += 1
    assert found > 0
