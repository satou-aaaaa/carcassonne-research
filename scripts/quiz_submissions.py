"""「この局面を問題に送る」で届いた局面（data/quiz_submissions.jsonl）を、AIで評価して一覧にする。

    py scripts/quiz_submissions.py eval [--max 8] [--sims 3000] [--workers 4]   # まだ評価していない局面だけ
    py scripts/quiz_submissions.py report                                      # 一覧 docs/results/quiz_submissions.md

置けるマス・向きごとに根をその置き方に絞った探索（模試の scripts/exam_eval.py と同じ形）で、ミープルの置き方まで
含めたすべての手の予想点差を出し、最善と次善の差（gap）を付ける。差が大きい局面ほど「答えがはっきりした問題」に
なる（模試と同じく2点以上を目安）。クイズに足すのは人が解説を書いてから（data/puzzles.json、
.claude/skills や docs/BACKLOG.md の手順）。評価は Actions の human-games.yml（form ジョブ）が新しい局面だけ行う。
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from carcassonne import quiz_submissions as qs
from carcassonne.tiles import load_tileset

SRC = ROOT / "data" / "quiz_submissions.jsonl"
EVAL = ROOT / "docs" / "results" / "quiz_submissions.json"
REPORT = ROOT / "docs" / "results" / "quiz_submissions.md"
GOOD_GAP = 2.0  # 最善と次善の差がこれ以上なら問題の候補（模試の決まりと同じ）
KEEP = 5  # 一覧に残す上位の手の数


def evaluate(pos: dict, sims: int) -> dict:
    """置けるすべての手を評価する（diff の高い順）。"""
    from carcassonne.fast import C0, G
    from carcassonne.fast_mcts import FastMCTSAgent
    from carcassonne.puzzles import analyze, move_facts
    from carcassonne.webplay import champion_eval_path

    ts = load_tileset()
    st = qs.replay_position(pos["deck"], pos["moves"], ts)
    agent = FastMCTSAgent(n_sims=sims, n_det=4, rollout_depth=10, eval_path=champion_eval_path())
    base = int(agent.fast.T[11][st.current])
    legal = {tuple(m) for m in st.legal_moves()}
    places = sorted({(m.x, m.y, m.variant) for m in st.legal_moves()})
    seed = int(pos["key"][:8], 16)
    moves = []
    for x, y, v in places:
        code = ((x + C0) * G + (y + C0)) * 256 + base + v
        agent.root_allow = lambda S, c=code: np.array([c], np.int64)
        for o in analyze(agent, st, seed):
            if tuple(o.move) in legal and o.move[:3] == (x, y, v):
                moves.append(
                    {
                        "move": list(o.move),
                        "diff": round(o.diff, 2),
                        "facts": move_facts(st, o.move),
                    }
                )
    moves.sort(key=lambda m: -m["diff"])
    gap = round(moves[0]["diff"] - moves[1]["diff"], 2) if len(moves) > 1 else 0.0
    print(pos["key"], len(moves), "手", "差", gap, flush=True)
    return {
        "key": pos["key"],
        "ply": len(pos["moves"]) + 1,
        "level": pos["level"],
        "name": pos.get("name"),
        "n_moves": len(moves),
        "gap": gap,
        "sims": sims,
        "top": moves[:KEEP],
    }


def load_eval() -> dict:
    return json.loads(EVAL.read_text(encoding="utf-8")) if EVAL.exists() else {}


def cmd_eval(a) -> int:
    done = load_eval()
    todo = [p for p in qs.load(a.src) if p["key"] not in done][: a.max]
    if not todo:
        print("新しい局面はありません")
        return 0
    with Pool(min(a.workers, len(todo))) as pool:
        out = pool.starmap(evaluate, [(p, a.sims) for p in todo])
    for r in out:
        done[r["key"]] = r
    EVAL.parent.mkdir(parents=True, exist_ok=True)
    EVAL.write_text(json.dumps(done, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(out)} 局面を評価しました（残り {len(qs.load(a.src)) - len(done)}）")
    return 0


def report_md(subs: list[dict], ev: dict) -> str:
    lines = [
        "# 問題に送られた局面",
        "",
        "対戦ページの「この局面を問題に送る」で届いた局面と、AIの評価（置けるすべての手を同じ回数ずつ読んだ予想点差）。",
        f"最善と次善の差が {GOOD_GAP:g} 点以上なら、答えがはっきりした問題の候補（◎）。クイズに足すときは解説を書き、",
        "送ってくれた人のハンドルネームを「問題提供」に載せる。`scripts/quiz_submissions.py` が作る（手で直さない）。",
        "",
        f"届いた局面: {len(subs)}・評価済み: {sum(p['key'] in ev for p in subs)}",
        "",
        "| 候補 | key | 届いた日 | 手数 | AI | 送った人 | 置ける手 | 最善と次善の差 | 最善手 [x, y, 向き, 断片] |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    rows = []
    for p in subs:
        r = ev.get(p["key"])
        gap = r["gap"] if r else None
        best = r["top"][0]["move"] if r and r["top"] else None
        rows.append((gap if gap is not None else -1, p, r, best))
    for gap, p, r, best in sorted(rows, key=lambda t: -t[0]):
        mark = "◎" if r and gap >= GOOD_GAP else ""
        lines.append(
            f"| {mark} | `{p['key']}` | {str(p.get('t', ''))[:10]} | {len(p['moves']) + 1} | {p['level']} "
            f"| {p.get('name') or '匿名'} | {r['n_moves'] if r else '−'} "
            f"| {f'{gap:.1f}' if r else '未評価'} | {best if best else '−'} |"
        )
    return "\n".join(lines) + "\n"


def cmd_report(a) -> int:
    if not Path(
        a.src
    ).exists():  # まだ1つも届いていなければ一覧を作らない（空の一覧のために自動の PR を作らない）
        print("届いた局面はありません")
        return 0
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report_md(qs.load(a.src), load_eval()), encoding="utf-8")
    print(f"{REPORT} を書きました")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--src", default=str(SRC))
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("eval")
    p.add_argument("--max", type=int, default=20, help="1回で評価する局面の上限（残りは次の回）")
    p.add_argument("--sims", type=int, default=10000)  # 1局面およそ20秒（4コア）
    p.add_argument("--workers", type=int, default=4)
    p.set_defaults(func=cmd_eval)
    p = sub.add_parser("report")
    p.set_defaults(func=cmd_report)
    a = ap.parse_args()
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
