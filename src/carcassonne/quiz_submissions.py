"""「この局面を問題に送る」（対戦ページ）で届いた局面を受け取り、AIで答えを調べる。

対戦中の自分の手番で、プレイヤーが「クイズにしたら面白そう」と思った局面を送る（2026-12-20 satou が
他サイトの調査から選んだ機能。Top Carcassonner の「局面を問題に提案」の考え方だけを参考にした）。

- 送り先は棋譜と同じ Google フォーム（data/human_games_form.json）。行の先頭が {"quiz" のものが局面で、
  棋譜の取り込み（human_games.ingest_rows）は読み飛ばし、ここで受け取る。
- 局面は「棋譜の途中まで」（山札・指し手・人の席・AIの強さ）。再生してルールどおりか、終局前で人の手番かを確かめる。
- 受け取った局面は data/quiz_submissions.jsonl に足すだけ（消さない・書き換えない）。ハンドルネームは任意で、
  クイズに載せたときの「問題提供」に使う。決まりは human_games.clean_name と同じ。
- scripts/quiz_submissions.py eval が、置けるすべての手をAIで評価して docs/results/quiz_submissions.json に書く。
  最善と次善の差が大きい局面から、人が解説を書いて data/puzzles.json に足す（自動では載せない）。

対局中の相手に使えるのはこのサイトのAIとの対局だけで、送った局面の答えはクイズに載るまで見えない
（対局中のカンニングに使える「任意の局面の解析」にはしない）。
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from .human_games import LEVELS, MAX_BODY, VERSION, RecordError, clean_name
from .state import Move, State
from .tiles import TileSet, load_tileset

TAG = '{"quiz"'
MIN_MOVES = 4  # 最初の数手は形がほとんど同じなので問題にしにくい（受け取らない）


def is_quiz(text: str) -> bool:
    """フォームの回答が「問題に送る」の局面か（棋譜・模試の答えと同じフォームで受け取る）。"""
    return text.lstrip().startswith(TAG)


def _full_deck(ts: TileSet) -> Counter:
    c = Counter({i: t.count for i, t in enumerate(ts.types)})
    c[ts.start] -= 1
    return c


def replay_position(deck: list[int], moves: list[list[int]], ts: TileSet) -> State:
    """山札と指し手から局面を作る（手はすでに検査済みとする）。"""
    st = State(list(deck), ts)
    for x, y, v, p in moves:
        st.apply(Move(x, y, v, None if p < 0 else p))
    return st


def normalize(obj, ts: TileSet | None = None) -> dict:
    """受け取った JSON を検査し、決まった項目だけの局面にする。受け取れなければ RecordError。"""
    ts = ts or load_tileset()
    if not isinstance(obj, dict) or obj.get("quiz") != 1:
        raise RecordError("問題の局面ではありません")
    if obj.get("v") != VERSION:
        raise RecordError(f"棋譜の版が違います（v={obj.get('v')!r}）")
    if obj.get("lesson"):
        raise RecordError("入門レッスンの対局は受け付けません")
    deck, moves = obj.get("deck"), obj.get("moves")
    if not (isinstance(deck, list) and all(isinstance(t, int) for t in deck)):
        raise RecordError("deck が整数の並びではありません")
    if Counter(deck) != _full_deck(ts):
        raise RecordError("山札が基本セットの71枚になっていません")
    if not (isinstance(moves, list) and MIN_MOVES <= len(moves) < len(deck)):
        raise RecordError(f"手数が {MIN_MOVES} 手より少ないか、多すぎます")
    seat, level = obj.get("human_seat"), obj.get("level")
    if seat not in (0, 1):
        raise RecordError("human_seat は 0 か 1")
    if level not in LEVELS:
        raise RecordError(f"level は {LEVELS} のどれか")
    st = State(list(deck), ts)
    norm = []
    for k, m in enumerate(moves):
        if not (isinstance(m, list) and len(m) == 4 and all(isinstance(v, int) for v in m)):
            raise RecordError(f"{k + 1}手目の形が [x, y, 向き, 断片] ではありません")
        if st.over:
            raise RecordError(f"{k + 1}手目: もう終局しています")
        x, y, v, p = m
        mv = Move(x, y, v, None if p < 0 else p)
        if mv not in st.legal_moves():
            raise RecordError(f"{k + 1}手目がルール上置けない手です")
        st.apply(mv)
        norm.append([x, y, v, -1 if p < 0 else p])
    if st.over:
        raise RecordError("終局した局面です")
    if st.player != seat:
        raise RecordError("人の手番の局面ではありません")
    out = {"v": VERSION, "deck": list(deck), "moves": norm, "human_seat": seat, "level": level}
    name = clean_name(obj.get("name"))
    if name:
        out["name"] = name
    return out


def key(pos: dict) -> str:
    """同じ局面を二重に足さないための見出し（山札と指し手と席のハッシュ）。"""
    s = json.dumps(["quiz", pos["deck"], pos["moves"], pos["human_seat"]], separators=(",", ":"))
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def load(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def ingest_rows(rows, path: str | Path, ts: TileSet | None = None) -> dict:
    """フォームの回答（(タイムスタンプ, 文字列) の並び）のうち局面の行を検査して足す。数を返す。"""
    ts = ts or load_tileset()
    out = {"added": 0, "duplicate": 0, "invalid": 0, "errors": []}
    known = {p["key"] for p in load(path)}
    new = []
    for row, (stamp, text) in enumerate(rows, start=1):
        if not is_quiz(text):
            continue
        try:
            if len(text) > MAX_BODY:
                raise RecordError("長すぎます")
            pos = normalize(json.loads(text), ts)
        except (RecordError, json.JSONDecodeError, TypeError) as e:
            out["invalid"] += 1
            out["errors"].append(f"{row}件目（問題の局面）: {e}"[:200])
            continue
        k = key(pos)
        if k in known:
            out["duplicate"] += 1
            continue
        known.add(k)
        new.append({"key": k, "t": stamp, **pos})
        out["added"] += 1
    if new:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            for pos in new:
                f.write(json.dumps(pos, ensure_ascii=False, separators=(",", ":")) + "\n")
    return out
