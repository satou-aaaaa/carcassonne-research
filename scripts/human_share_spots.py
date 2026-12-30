"""人の棋譜で「相手に相乗りされる口を作った手」を探し、クイズの材料にする（R-051）。

1. data/human_games.jsonl の人の手番ごとに、theme_puzzles.share_spots（自分だけの未完成の都市と、相手のいる
   未完成の都市が1マス空けて向き合い、残りのタイルでつながりうる空きマスの数）を手の前後で数え、
   人の手で口が増えた局面を拾う。
2. 拾った局面を、問題を作るときと同じ深い探索（最新チャンピオン、12000回×5・4決定化・10手のロールアウト）で
   解析し、最善手（訪問数最大）が口を増やさない手で、人の手との予想点差が --gap 以上なら一覧に残す
   （人の手を探索がほとんど調べなかったときは、点差なしとして別に数える）。
3. 残った局面を、問題の基準（R-010・R-050 と同じ）で確かめる: 選択肢（pick_options）が3つ以上で、
   最新とひとつ前の世代（--old）の両方で最善と次点の差が --gap 以上、--old の一番よく選ぶ手も同じ。

例:
    python scripts/human_share_spots.py --old /tmp/gen1373.npy --workers 4 --out runs/puzzles/r051.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from theme_puzzles import deep_agent, diffs_for, margin, share_spots

from carcassonne import human_games as hg
from carcassonne.puzzles import analyze, move_facts, pick_options, snapshot, track_meeples
from carcassonne.state import Move, State
from carcassonne.webplay import champion_eval_path


def spot_moves(rec: dict) -> list[dict]:
    """人の手で口が増えた局面（手数・前後の口の数）。"""
    st = State(rec["deck"])
    me = rec["human_seat"]
    out = []
    for ply, (x, y, v, p) in enumerate(rec["moves"]):
        if st.over:
            break
        mv = Move(x, y, v, None if p < 0 else p)
        if st.player == me:
            before = share_spots(st, me)
            nxt = st.copy()
            nxt.apply(mv)
            after = share_spots(nxt, me)
            if after > before:
                out.append({"ply": ply, "before": before, "after": after})
        st.apply(mv)
    return out


def state_at(rec: dict, ply: int) -> tuple[State, list[dict], list[list]]:
    st = State(rec["deck"])
    meeples: list[dict] = []
    history = []
    for x, y, v, p in rec["moves"][:ply]:
        mv = Move(x, y, v, None if p < 0 else p)
        player = st.player
        history.append([x, y, st.current, v, mv.piece])
        st.apply(mv)
        meeples = track_meeples(st, meeples, mv, player)
    return st, meeples, history


def grows_spots(st: State, mv) -> bool:
    nxt = st.copy()
    nxt.apply(Move(*mv) if not isinstance(mv, Move) else mv)
    return share_spots(nxt, st.player) > share_spots(st, st.player)


def check(task) -> dict:
    rec, hit, args = task
    st, meeples, history = state_at(rec, hit["ply"])
    x, y, v, p = rec["moves"][hit["ply"]]
    hmove = (x, y, v, None if p < 0 else p)
    new = deep_agent(champion_eval_path(), args.sims)
    seed = int(hg.key(rec)[:6], 16) + hit["ply"]
    dopts = analyze(new, st, seed)
    best = dopts[0]
    by = {tuple(o.move): o for o in dopts}
    h = by.get(hmove)
    total = sum(o.visits for o in dopts) or 1
    out = {
        "id": f"hg_{hg.key(rec)[:8]}_p{hit['ply']}",
        "key": hg.key(rec),
        **hit,
        "best": list(best.move),
        "best_grows": grows_spots(st, best.move),
        "best_diff": round(best.diff, 2),
        "human": list(hmove),
        "human_diff": round(h.diff, 2) if h else None,
        "human_visits": round(h.visits / total, 4) if h else 0.0,
    }
    out["loss"] = round(best.diff - h.diff, 2) if h else None
    out["listed"] = (
        not out["best_grows"]
        and tuple(best.move) != hmove
        and (out["loss"] is None or out["loss"] >= args.gap)
    )
    if not out["listed"]:
        return out
    ch = pick_options(dopts)
    moves = [list(o.move) for o in ch]
    dn, vn = diffs_for(dopts, moves)
    out["n_opts"] = len(ch)
    out["margin_new"] = round(margin(dn), 2) if moves else None
    if len(ch) >= 3 and margin(dn) >= args.gap:
        old = deep_agent(args.old, args.sims)
        oopts = analyze(old, st, seed)
        do, vo = diffs_for(oopts, moves)
        out["margin_old"] = round(margin(do), 2)
        out["top_old"] = tuple(oopts[0].move) == tuple(moves[0])
        if margin(do) >= args.gap and out["top_old"]:
            out["puzzle"] = {
                "history": history,
                "deck": rec["deck"],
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
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--games", default=str(ROOT / "data" / "human_games.jsonl"))
    ap.add_argument("--old", required=True, help="比べる世代のAIの評価関数（.npy）")
    ap.add_argument("--sims", type=int, default=12000, help="深い解析の基準（×5・4決定化）")
    ap.add_argument("--gap", type=float, default=2.0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--count-only", action="store_true", help="口を増やした手を数えるだけ")
    ap.add_argument("--out", default="runs/puzzles/r051.jsonl")
    args = ap.parse_args()
    games = hg.load(args.games)
    tasks, per_game = [], Counter()
    human_turns = 0
    for rec in games:
        human_turns += sum(1 for i in range(len(rec["moves"])) if i % 2 == rec["human_seat"])
        for hit in spot_moves(rec):
            tasks.append((rec, hit, args))
            per_game[hg.key(rec)] += 1
    print(
        f"{len(games)} 局・人の手番 約{human_turns}・口を増やした手 {len(tasks)}（{len(per_game)} 局）",
        flush=True,
    )
    if args.count_only:
        return
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    with Pool(args.workers) as pool, path.open("w", encoding="utf-8") as f:
        for r in pool.imap_unordered(check, tasks):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            print(
                r["id"], "listed" if r["listed"] else "-", r.get("loss"), r.get("margin_new"),
                r.get("margin_old"), "PUZZLE" if "puzzle" in r else "", flush=True,
            )  # fmt: skip


if __name__ == "__main__":
    main()
