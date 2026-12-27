"""テーマを決めて「次の一手クイズ」の候補を探し、2つの世代のAIで答えが動かないものだけを残す（R-010）。

テーマ close_farmer: 自分の都市を閉じる手番で、同じタイルの草原に農民を置くと
完成都市が接する草原になる局面（--min-done、閉じた都市を含む）（外した s7t11「都市を閉じたあと、もう一工夫」と同じ学びどころ）。
テーマ close_road（R-048）: 自分のミープルがいる道を閉じて、そのミープルを手元に戻す手（--max-supply 以下のとき、
ミープルが足りない局面だけ）。道は点が小さいので後回しにしがちだが、閉じれば次の手番でまた置ける、という学びどころ。
テーマ no_share（R-050）: 自分のミープルがいる都市を伸ばす手のうち、相手のミープルがいる未完成の都市と
1マス空けて向き合う口（そこに1枚置けば2つの都市がつながる空きマス）を増やさない手。同じ都市を伸ばす別の手には
口を増やすものがある局面だけを拾う。相手に相乗り・乗っ取りされる口を自分で作らない、という学びどころ。

1. 最新チャンピオン（軽い探索）同士で自己対戦し、テーマに当たる局面だけを拾う（探索は当たった局面だけ）。
2. 当たった局面を、問題を作るときと同じ深い探索（12000回×5・4決定化・10手のロールアウト）で解析する。
   最善手（訪問数最大）がテーマの手（閉じて農民）で、次点の選択肢との予想点差が --gap 以上なら残す。
3. 残った局面を、比べる世代のAI（--old、例: 2世代以上前のチャンピオン）でも同じ深さで解析し、
   同じ選択肢の中で正解の点差が一番大きく、次点との差が --gap 以上で、一番よく選ぶ手も正解なら合格。

例:
    python scripts/theme_puzzles.py --seeds 100-111 --old /tmp/gen1373.npy --out runs/puzzles/r010.jsonl
    python scripts/theme_puzzles.py --theme close_road --seeds 160-279 --old /tmp/gen1373.npy --out runs/puzzles/r048.jsonl
    python scripts/theme_puzzles.py --theme no_share --seeds 280-399 --old /tmp/gen1373.npy --out runs/puzzles/r050.jsonl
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
from carcassonne.state import DIRS, Move, State
from carcassonne.tiles import CITY, ROAD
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


def open_road_meeples(st: State, me: int) -> int:
    """自分のミープルがいる、まだ閉じていない道のミープルの数。"""
    roots = {st._find(r) for r in range(len(st.kind)) if st.kind[r] == ROAD}
    return sum(st.meeples[r][me] for r in roots if st.open_ends[r] > 0)


def closes_my_road(st: State, m) -> bool:
    """この手で、前から自分のミープルがいた道が閉じて、ミープルが手元に戻る。"""
    me = st.player
    before = open_road_meeples(st, me)
    nxt = st.copy()
    nxt.apply(m)
    placed = 0
    if m.piece is not None:
        r = nxt._find(nxt.tile_nodes[(m.x, m.y)][m.piece])
        placed = 1 if nxt.kind[r] == ROAD and nxt.meeples[r][me] > 0 else 0
    return open_road_meeples(nxt, me) - placed < before


def close_road_moves(st: State, max_supply: int) -> list:
    if st.supply[st.player] > max_supply:
        return []
    return [m for m in st.legal_moves() if closes_my_road(st, m)]


def _city_roots_at(st: State, pos: tuple[int, int]) -> dict[int, list[int]]:
    """空きマス pos の各辺が向き合う、未完成の都市の根 -> その辺（pos 側の辺番号）の一覧。"""
    out: dict[int, list[int]] = {}
    for s, (dx, dy) in enumerate(DIRS):
        npos = (pos[0] + dx, pos[1] + dy)
        nb = st.board.get(npos)
        if nb is None:
            continue
        nv = st.ts.types[nb[0]].variants[nb[1]]
        pi = nv.side_piece[(s + 2) % 4]
        if pi is None or nv.pieces[pi].kind != CITY:
            continue
        r = st._find(st.tile_nodes[npos][pi])
        if st.open_ends[r] > 0:
            out.setdefault(r, []).append(s)
    return out


def _joinable(st: State, pos: tuple[int, int], sa: list[int], sb: list[int]) -> bool:
    """残りのタイルのどれかを pos に置くと、辺 sa の都市と辺 sb の都市が1つにつながるか。"""
    rem = st.remaining_counts()
    for ti, n in enumerate(rem):
        if n <= 0:
            continue
        for vi in st._fitting_variants(ti, pos):
            v = st.ts.types[ti].variants[vi]
            if any(
                v.side_piece[a] is not None and v.side_piece[a] == v.side_piece[b]
                for a in sa
                for b in sb
            ):
                return True
    return False


def share_spots(st: State, me: int) -> int:
    """自分だけのミープルがいる未完成の都市と、相手のミープルがいる未完成の都市が、1マス空けて向き合い、
    残りのタイルでつながりうる空きマスの数。"""
    opp = 1 - me
    n = 0
    for pos in st.req:
        roots = _city_roots_at(st, pos)
        if len(roots) < 2:
            continue
        mine = [r for r in roots if st.meeples[r][me] > 0 and st.meeples[r][opp] == 0]
        theirs = [r for r in roots if st.meeples[r][opp] > 0]
        if any(a != b and _joinable(st, pos, roots[a], roots[b]) for a in mine for b in theirs):
            n += 1
    return n


def _my_city_roots(st: State, me: int) -> set[int]:
    opp = 1 - me
    roots = {st._find(r) for r in range(len(st.kind)) if st.kind[r] == CITY}
    return {
        r
        for r in roots
        if st.open_ends[r] > 0 and st.meeples[r][me] > 0 and st.meeples[r][opp] == 0
    }


def no_share_moves(st: State) -> list:
    """自分の都市を伸ばす配置のうち口を増やさないもの（ミープルの置き方は全部）。口を増やす配置が
    同じ局面に無ければ空。"""
    me = st.player
    mine = _my_city_roots(st, me)
    if not mine:
        return []
    before = share_spots(st, me)
    safe, risky = set(), False
    for x, y, vi in st.placements():
        if not any(r in mine for r in _city_roots_at(st, (x, y))):
            continue
        nxt = st.copy()
        nxt.apply(Move(x, y, vi, None))
        grows = any(
            nxt.kind[nxt._find(n)] == CITY
            and nxt.meeples[nxt._find(n)][me] > 0
            and nxt.open_ends[nxt._find(n)] > 0
            for n in nxt.tile_nodes[(x, y)]
        )
        if not grows:
            continue
        if share_spots(nxt, me) > before:
            risky = True
        else:
            safe.add((x, y, vi))
    if not risky:
        return []
    return [m for m in st.legal_moves() if (m.x, m.y, m.variant) in safe]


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
    hits = 0
    while not st.over:
        turn = len(st.history) + 1
        if args.min_turn <= turn <= args.max_turn and st.supply[st.player] > 0:
            if args.theme == "close_road":
                tm = close_road_moves(st, args.max_supply)
            elif args.theme == "no_share":
                tm = no_share_moves(st)
            else:
                tm = theme_moves(st, args.min_done)
            if tm:
                hits += 1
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
                                    "theme": args.theme,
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
    print(f"seed {seed} done: {len(out)} candidates, {hits} theme positions", flush=True)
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
    ap.add_argument(
        "--theme", choices=["close_farmer", "close_road", "no_share"], default="close_farmer"
    )
    ap.add_argument(
        "--max-supply", type=int, default=3, help="close_road: 手元のミープルがこの数以下の局面だけ"
    )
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
