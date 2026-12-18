"""クイズの1問をシャラクソンヌで seed を変えて何度か読み、選択肢ごとの訪問と勝つ見込みを出す（R-047）。

外した問題（retired）を戻せるかを見るときに使う。recheck_puzzles.recheck_deep は seed が1つに決まっているので、
seed を変えても答えが動かないかを確かめる。

    py scripts/read_puzzle_deep.py s7t11 --seeds 7511 7512 7513 --out docs/results/r047_s7t11_deep.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from carcassonne.deep_agent import DeepAgent
from carcassonne.state import Move, State

SRC = ROOT / "data" / "puzzles.json"


def read(p: dict, seeds: list[int], sims: int, threads: int) -> list[dict]:
    st = State.new_game(p["seed"])
    for x, y, _ti, vi, piece in p["history"]:
        st.apply(Move(x, y, vi, piece))
    agent = DeepAgent(sims=sims, threads=threads)
    out = []
    try:
        for seed in seeds:
            t = time.time()
            opts = agent.analyze(st, seed)
            total = sum(o.visits for o in opts) or 1
            by_move = {tuple(o.move): o for o in opts}
            rows = []
            for o in p["options"]:
                hit = by_move.get(tuple(o["move"]))
                n = hit.visits if hit else 0
                rows.append(
                    {
                        "move": o["move"],
                        "visits": n,
                        "share": round(n / total, 4),
                        "win": round((hit.q + 1) / 2, 4) if n else None,
                    }
                )
            out.append(
                {
                    "id": p["id"],
                    "seed": seed,
                    "sims": sims,
                    "sec": round(time.time() - t, 1),
                    "ai_top": list(opts[0].move) if opts else None,
                    "options": rows,
                }
            )
    finally:
        agent.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("id")
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--sims", type=int, default=12800)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out")
    args = ap.parse_args()
    p = next(q for q in json.loads(SRC.read_text(encoding="utf-8")) if q["id"] == args.id)
    rows = read(p, args.seeds, args.sims, args.threads)
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    for r in rows:
        wins = [o["win"] for o in r["options"]]
        share = [o["share"] for o in r["options"]]
        rest = [w for w in wins[1:] if w is not None]
        gap = (wins[0] - max(rest)) * 100 if wins[0] is not None and rest else None
        g = "—" if gap is None else f"{gap:.2f}"
        print(f"seed {r['seed']}: 訪問 {share} 勝つ見込み {wins} 正解と次点の差 {g} ポイント")


if __name__ == "__main__":
    main()
