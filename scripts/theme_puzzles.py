"""テーマを決めて「次の一手クイズ」の候補を探し、2つの世代のAIで答えが動かないものだけを残す（R-010）。

テーマ close_farmer: 自分の都市を閉じる手番で、同じタイルの草原に農民を置くと
完成都市が接する草原になる局面（--min-done、閉じた都市を含む）（外した s7t11「都市を閉じたあと、もう一工夫」と同じ学びどころ）。

1. 最新チャンピオン（軽い探索）同士で自己対戦し、テーマに当たる局面だけを拾う（探索は当たった局面だけ）。
2. 当たった局面を、問題を作るときと同じ深い探索（12000回×5・4決定化・10手のロールアウト）で解析する。
   最善手（訪問数最大）がテーマの手（閉じて農民）で、次点の選択肢との予想点差が --gap 以上なら残す。
3. 残った局面を、比べる世代のAI（--old、例: 2世代以上前のチャンピオン）でも同じ深さで解析し、
   同じ選択肢の中で正解の点差が一番大きく、次点との差が --gap 以上で、一番よく選ぶ手も正解なら合格。

例:
    python scripts/theme_puzzles.py --seeds 100-111 --old /tmp/gen1373.npy --out runs/puzzles/r010.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from carcassonne.fast_mcts import FastMCTSAgent
from carcassonne.puzzles import analyze, move_facts, pick_options, snapshot, track_meeples
from carcassonne.state import State
from carcassonne.webplay import champion_eval_path


def parse_seeds(s: str) -> list[int]:
    if "-" in s:
        a, b = s.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in s.split(",")]


def is_theme(facts: dict, min_done: int = 1) -> bool:
    """自分の都市を閉じて（その場で4点以上）、完成都市が min_done 個以上接する草原に農民を置く手。"""
    mp = facts["meeple"]
    return (
        facts["gain_me"] >= 4
        and mp is not None
        and mp["kind"] == "F"
        and mp.get("done_cities", 0) >= min_done
        and not mp.get("shared", False)
    )


def theme_moves(st: State, min_done: int = 1) -> list:
    out = []
    for m in st.legal_moves():
        if m.piece is None:
            continue
        v = st.ts.types[st.current].variants[m.variant]
        if v.pieces[m.piece].kind != "F":
            continue
        if is_theme(move_facts(st, m), min_done):
            out.append(m)
    return out


def deep_agent(path: str, sims: int) -> FastMCTSAgent:
    return FastMCTSAgent(n_sims=sims * 5, n_det=4, rollout_depth=10, eval_path=path)


def diffs_for(opts, moves) -> tuple[list, list]:
    total = sum(o.visits for o in opts) or 1
    by = {tuple(o.move): o for o in opts}
    d, v = [], []
    for m in moves:
        h = by.get(tuple(m))
        d.append(round(h.diff, 2) if h else None)
        v.append(round(h.visits / total, 4) if h else 0.0)
    return d, v


def margin(diffs: list) -> float:
    if diffs[0] is None:
        return -99.0
    rest = [x if x is not None else -99.0 for x in diffs[1:]]
    return diffs[0] - max(rest)


def run_seed(seed: int, args) -> list[dict]:
    play = FastMCTSAgent(n_sims=args.play_sims, rollout_depth=10, eval_path=champion_eval_path())
    new = deep_agent(champion_eval_path(), args.sims)
    old = deep_agent(args.old, args.sims)
    st = State.new_game(seed)
    meeples: list[dict] = []
    out: list[dict] = []
    while not st.over:
        turn = len(st.history) + 1
        if args.min_turn <= turn <= args.max_turn and st.supply[st.player] > 0:
            tm = theme_moves(st, args.min_done)
            if tm:
                dopts = analyze(new, st, seed * 1000 + turn + 500)
                ch = pick_options(dopts)
                tkeys = {tuple(m) for m in tm}
                if len(ch) >= 3 and tuple(ch[0].move) in tkeys:
                    moves = [list(o.move) for o in ch]
                    dn, vn = diffs_for(dopts, moves)
                    ok_new = margin(dn) >= args.gap
                    rec = f"seed {seed} turn {turn}: new margin {margin(dn):.2f}"
                    if ok_new:
                        oopts = analyze(old, st, seed * 1000 + turn + 500)
                        do, vo = diffs_for(oopts, moves)
                        top_old = tuple(oopts[0].move) == tuple(moves[0])
                        rec += f" old margin {margin(do):.2f} top_old {top_old}"
                        if margin(do) >= args.gap and top_old:
                            out.append(
                                {
                                    "id": f"s{seed}t{turn}",
                                    "seed": seed,
                                    "gap": round(margin(dn), 2),
                                    "gap_old": round(margin(do), 2),
                                    "share": vn[0],
                                    "history": [list(h) for h in st.history],
                                    **snapshot(st, meeples),
                                    "options": [
                                        {
                                            "move": m,
                                            "visits": vn[i],
                                            "diff": dn[i],
                                            "diff_old": do[i],
                                            "visits_old": vo[i],
                                            "facts": move_facts(st, ch[i].move),
                                        }
                                        for i, m in enumerate(moves)
                                    ],
                                }
                            )
                            rec += " -> OK"
                    print(rec, flush=True)
        opts = analyze(play, st, seed * 1000 + turn)
        mv = opts[0].move if opts else st.legal_moves()[0]
        player = st.player
        st.apply(mv)
        meeples = track_meeples(st, meeples, mv, player)
    print(f"seed {seed} done: {len(out)} candidates", flush=True)
    return out


def _run(a):
    return run_seed(*a)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--seeds", default="100-103")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--sims", type=int, default=12000, help="深い解析の基準（×5・4決定化）")
    ap.add_argument("--play-sims", type=int, default=3000, help="自己対戦で指す手の探索回数")
    ap.add_argument("--old", required=True, help="比べる世代のAIの評価関数（.npy）")
    ap.add_argument("--gap", type=float, default=2.0, help="正解と次点の予想点差の下限（両世代）")
    ap.add_argument("--min-done", type=int, default=1, help="農民の草原に接する完成都市の数の下限")
    ap.add_argument("--min-turn", type=int, default=3)
    ap.add_argument("--max-turn", type=int, default=60)
    ap.add_argument("--out", default="runs/puzzles/theme.jsonl")
    args = ap.parse_args()
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    with Pool(args.workers) as pool, path.open("a", encoding="utf-8") as f:
        for recs in pool.imap_unordered(_run, [(s, args) for s in parse_seeds(args.seeds)]):
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()


if __name__ == "__main__":
    main()
