"""Python からシャラクソンヌを使う仕組み（src/carcassonne/deep_agent.py・scripts/deep_server.mjs）。

網は使わず fake（一様な方策・価値0）で動かすので、onnxruntime-node は要らない。
"""

import random
import shutil

import pytest

from carcassonne.deep_agent import DeepAgent
from carcassonne.state import State

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が必要")


def test_moves_are_legal_in_python_state():
    """Python の局面（山札と着手列）から作った局面で、返る手が毎手 Python の合法手で、候補は合法手の中。"""
    agent = DeepAgent(sims=16, fake=True)
    try:
        for seed in (3, 8):
            st = State.new_game(seed)
            rng = random.Random(seed)
            plies = 0
            while not st.over:
                legal = set(st.legal_moves())
                res = agent.ask(st, seed=plies, sims=16)
                assert tuple(res["move"]) in {tuple(m) for m in legal}
                for o in res["options"]:
                    assert tuple(o["move"]) in {tuple(m) for m in legal}
                # 途中から乱択で進めて、捨て札や終盤の局面も通す
                mv = agent.act(st, rng) if plies % 3 == 0 else rng.choice(st.legal_moves())
                st.apply(mv)
                plies += 1
            assert plies > 60
    finally:
        agent.close()


def _midgame(seed: int, plies: int) -> State:
    st = State.new_game(seed)
    rng = random.Random(seed)
    for _ in range(plies):
        st.apply(rng.choice(st.legal_moves()))
    return st


def test_analyze_lists_legal_options_by_visits():
    """analyze（コツ集・人の手の採点に使う）: 候補は合法手で重複なく、訪問数の多い順、値は [-1, 1]。"""
    agent = DeepAgent(sims=64, fake=True)
    try:
        st = _midgame(5, 12)
        legal = {tuple(m) for m in st.legal_moves()}
        opts = agent.analyze(st, seed=1)
        assert len(opts) >= 2
        assert all(tuple(o.move) in legal for o in opts)
        assert len({tuple(o.move) for o in opts}) == len(opts)
        visits = [o.visits for o in opts]
        assert visits == sorted(visits, reverse=True) and sum(visits) > 0
        assert all(-1.0 <= o.q <= 1.0 for o in opts)
        # 同じ種と回数なら同じ結果（コツ集の作り直しで本文が揺れない）
        again = agent.analyze(st, seed=1)
        assert [(tuple(o.move), o.visits) for o in again] == [
            (tuple(o.move), o.visits) for o in opts
        ]
    finally:
        agent.close()


def test_read_gives_win_rates_for_both_points():
    """read（対戦ページの「読み」と同じ）: 網の価値が0なら、今の局面・直前の手の直後とも先手の勝率は 0.5。"""
    agent = DeepAgent(sims=16, fake=True)
    try:
        res = agent.read(_midgame(7, 9))
        assert res["now"] == pytest.approx(0.5) and res["after"] == pytest.approx(0.5)
        # 1手も指していない局面には「直後」が無い
        assert agent.read(State.new_game(7))["after"] is None
    finally:
        agent.close()


def _broken(kind: str) -> State:
    st = _midgame(2, 6)
    x, y, ti, vi, piece = st.history[-1]
    if kind == "short_deck":
        st.deck = st.deck[:5]
    elif kind == "far_cell":
        st.history[-1] = (40, 40, ti, vi, piece)
    elif kind == "wrong_tile":
        st.history[-1] = (x, y, (ti + 1) % 24, 0, None)
    elif kind == "bad_variant":
        st.history[-1] = (x, y, ti, 9, None)
    elif kind == "bad_piece":
        st.history[-1] = (x, y, ti, vi, 30)
    return st


@pytest.mark.parametrize(
    "kind", ["short_deck", "far_cell", "wrong_tile", "bad_variant", "bad_piece"]
)
def test_broken_position_is_refused_and_the_server_keeps_answering(kind: str):
    """壊れた局面は RuntimeError になり（黙ってそれらしい手を返さない）、子プロセスは落ちずに次に答える。

    WASM の局面は着手をそのまま置くので、以前は山札の枚数違いや置けないマスでも手を返していた（2026-12-10）。
    """
    agent = DeepAgent(sims=16, fake=True)
    try:
        with pytest.raises(RuntimeError):
            agent.ask(_broken(kind))
        with pytest.raises(RuntimeError):
            agent.read(_broken(kind))
        st = _midgame(2, 6)
        assert tuple(agent.ask(st, sims=16)["move"]) in {tuple(m) for m in st.legal_moves()}
    finally:
        agent.close()
