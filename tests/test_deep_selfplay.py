"""シャラクソンヌ同士の自己対戦（scripts/deep_selfplay.mjs）の記録の形。網は使わず fake で動かす。"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from carcassonne.state import Move, State

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node が必要")


def test_selfplay_record_replays_in_python(tmp_path):
    out = tmp_path / "sp.jsonl"
    args = {
        "games": 2,
        "seed0": 5,
        "full": 16,
        "fast": 8,
        "pFull": 0.5,
        "fake": True,
        "out": str(out),
    }
    subprocess.run([NODE, str(ROOT / "scripts/deep_selfplay.mjs"), json.dumps(args)], check=True, timeout=600,
                   capture_output=True, text=True)  # fmt: skip
    games = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [g["seed"] for g in games] == [5, 6]
    for g in games:
        st = State(g["deck"])
        for x, y, ti, vi, piece in g["moves"]:
            assert st.current == ti
            st.apply(Move(x, y, vi, piece))
        assert st.over and list(st.scores) == g["scores"]
        assert g["targets"] and all(len(t["moves"]) == len(t["visits"]) for t in g["targets"])
        assert all(sum(t["visits"]) >= 16 for t in g["targets"])
