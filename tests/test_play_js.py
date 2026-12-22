"""ブラウザ版（docs/ の JavaScript）のエンジンとAIが Python 版と一致するかの検証。

node で tests/play_js_harness.js を実行し、その記録を Python 版で再生して比べる。
node が無い環境では飛ばす（GitHub Actions の ubuntu-latest には入っている）。
"""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from carcassonne import State, load_tileset
from carcassonne.fast import C0, Fast, G, gen_placements
from carcassonne.fast_eval import NF, features, load_eval
from carcassonne.state import Move

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node が必要")
TS = load_tileset()


def run_js(args: dict, timeout: int = 600):
    r = subprocess.run(
        [NODE, str(ROOT / "tests" / "play_js_harness.js"), json.dumps(args)],
        capture_output=True, text=True, check=True, timeout=timeout,
    )  # fmt: skip
    return json.loads(r.stdout)


def py_snap(st: State) -> dict:
    return {
        "scores": list(st.scores),
        "supply": list(st.supply),
        "over": st.over,
        "player": st.player,
        "cur": -1 if st.current is None else st.current,
        "disc": len(st.discarded),
    }


def test_engine_matches_python():
    """同じ山札・同じ着手列で、毎手の合法手・得点・手持ち・予測得点・特徴量が Python 版と一致する。"""
    fast = Fast()
    f = np.zeros(NF)
    # 48・159 は、置けないタイルを除外して引き直す局面が出る山札（除外の処理も Python と比べる）
    games = run_js({"cmd": "games", "seeds": [*range(8), 48, 159], "meeple_prob": 0.6})
    n_meeple_moves = 0
    for game in games:
        st = State(game["deck"], TS)
        S = fast.new_game(game["deck"])
        assert py_snap(st) == game["start"]
        for step in game["steps"]:
            legal = {tuple(m) for m in step["legal"]}
            assert legal == {(m.x, m.y, st.current, m.variant, m.piece) for m in st.legal_moves()}
            # 置ける場所の列挙の順番も Python（fast.gen_placements）と同じ（JS は候補のマスを差分で持つ）
            sc = fast.scratch
            sc.stamp_box[0] += 1
            k = gen_placements(
                S, fast.T, st.current, sc.stamp, sc.stamp_box[0], sc.out_cell, sc.out_g, False
            )
            order = [[int(c) // G - C0, int(c) % G - C0, int(g) - int(fast.T[11][st.current])]
                     for c, g in zip(sc.out_cell[:k], sc.out_g[:k])]  # fmt: skip
            assert step["order"] == order
            features(S, fast.T, fast.P, st.player, f)
            np.testing.assert_allclose(step["feats"], f, atol=1e-9)
            x, y, ti, vi, piece = step["move"]
            assert ti == st.current
            st.apply(Move(x, y, vi, piece))
            fast.apply(S, x, y, ti, vi, piece)
            n_meeple_moves += piece is not None
            assert step["snap"] == py_snap(st)
            assert step["projected"] == st.projected_scores()
        assert st.over
    assert n_meeple_moves > 100  # ミープルを置く手も十分に確かめている
    assert sum(g["steps"][-1]["snap"]["disc"] for g in games) >= 2  # 除外の局面を実際に通っている


def test_next_tile_value_matches_python():
    """選び直しに使う「次のタイルで平均した評価値」（相手の返し手なし・あり・自分の次の手まで・4手目まで）が Python 版と一致する。"""
    from carcassonne.fast_mcts import (
        next_tile_reply2_value,
        next_tile_reply3_value,
        next_tile_reply_value,
        next_tile_value,
    )

    fast = Fast()
    sc = fast.scratch
    w, _ = load_eval(str(ROOT / "models" / "eval_champion.npy"))  # 公開ページと同じ重み
    res = run_js({"cmd": "ntv", "seeds": [1, 2, 3], "plies": 40})
    assert res
    for r in res:
        S = fast.new_game(r["deck"])
        for x, y, ti, vi, piece in r["history"]:
            fast.apply(S, x, y, ti, vi, piece)
        c = np.array([m[0] for m in r["cands"]], np.int64)
        g = np.array([m[1] for m in r["cands"]], np.int64)
        p = np.array([m[2] for m in r["cands"]], np.int64)
        for fn, key in ((next_tile_value, "plain"), (next_tile_reply_value, "reply")):
            v = fn(S, fast.T, fast.P, c, g, p, w, 1, np.zeros(NF), sc.stamp, sc.stamp_box,
                   sc.out_cell, sc.out_g)  # fmt: skip
            np.testing.assert_allclose(r[key], v, atol=1e-6)
        v2 = next_tile_reply2_value(S, fast.T, fast.P, c[:2], g[:2], p[:2], w, 1, np.zeros(NF),
                                    sc.stamp, sc.stamp_box, sc.out_cell, sc.out_g, 2)  # fmt: skip
        np.testing.assert_allclose(r["reply2"], v2, atol=1e-6)
        # 4手目まで（4手目のタイルは2枚の抽選と、全種別の平均）
        for key, n, sm in (("reply3all", 1, 0), ("reply3", 2, 2)):
            v3 = next_tile_reply3_value(S, fast.T, fast.P, c[:n], g[:n], p[:n], w, 1, np.zeros(NF),
                                        sc.stamp, sc.stamp_box, sc.out_cell, sc.out_g, 1, 1, sm)  # fmt: skip
            np.testing.assert_allclose(r[key], v3, atol=1e-6)


def test_nnue_matches_python(tmp_path):
    """NNUE 風の評価（R-027）の値と、それを使う選び直しの値が Python 版（nnue.py）と一致する。"""
    from carcassonne.fast_mcts import next_tile_reply2_value
    from carcassonne.nnue import MODE, Net, nnue_value, unpack

    fast = Fast()
    sc = fast.scratch
    lin, _ = load_eval(str(ROOT / "models" / "eval_champion.npy"))
    net = Net(lin[:NF], H=8, H2=4, seed=1)
    net.E += np.random.default_rng(2).normal(0, 0.3, net.E.shape)
    p = net.pack()
    lin_, E, b0, W1, b1, w2, b2 = unpack(p)
    js = {"H": 8, "H2": 4, "lin": lin_.tolist(), "E": E.ravel().tolist(), "b0": b0.tolist(),
          "W1": W1.ravel().tolist(), "b1": b1.tolist(), "w2": w2.tolist(), "b2": b2}  # fmt: skip
    (tmp_path / "nn.json").write_text(json.dumps(js))
    res = run_js({"cmd": "nnue", "nn": str(tmp_path / "nn.json"), "seeds": [1, 2], "plies": 70})
    f = np.zeros(NF)
    n_checked = 0
    for r in res:
        assert r["legal"]
        np.testing.assert_allclose(r["both"], r["vals"], atol=1e-9)
        S = fast.new_game(r["deck"])
        for (x, y, ti, vi, piece), (v0, v1) in zip(r["history"], r["vals"], strict=True):
            assert v0 == pytest.approx(nnue_value(S, fast.T, fast.P, 0, f, p), abs=1e-6)
            assert v1 == pytest.approx(nnue_value(S, fast.T, fast.P, 1, f, p), abs=1e-6)
            fast.apply(S, x, y, ti, vi, piece)
            n_checked += 1
        if r["cands"]:
            c = np.array([m[0] for m in r["cands"]], np.int64)
            g = np.array([m[1] for m in r["cands"]], np.int64)
            pc = np.array([m[2] for m in r["cands"]], np.int64)
            v2 = next_tile_reply2_value(S, fast.T, fast.P, c, g, pc, p, MODE, np.zeros(NF),
                                        sc.stamp, sc.stamp_box, sc.out_cell, sc.out_g, 2)  # fmt: skip
            np.testing.assert_allclose(r["reply2"], v2, atol=1e-6)
    assert n_checked > 100


def test_endgame_matches_python():
    """終盤の厳密解（勝率最大の手と値）が Python 版（endgame.py）と一致する。"""
    from carcassonne.endgame import OBJ_WIN, best_move, solve

    fast = Fast()
    res = run_js({"cmd": "endgame", "seeds": list(range(6)), "bag": 2})
    assert len(res) >= 4
    for r in res:
        S = fast.new_game(r["deck"])
        for x, y, ti, vi, piece in r["history"]:
            fast.apply(S, x, y, ti, vi, piece)
        v, _, _ = solve(fast, S, OBJ_WIN)
        assert r["value"] == pytest.approx(v)
        m, _ = best_move(fast, S, prefer=tuple(r["prefer"]))
        assert list(m) == r["move"]


def test_copy_into_restores_state():
    """局面の写し（盤は置いたマスだけ書き直す）が、どの局面からでも元と全く同じになる。"""
    assert run_js({"cmd": "copy", "seeds": [1, 2, 3]}) == [True, True, True]


def test_endgame_time_limit_returns_legal_move():
    """読み切りの時間が足りなくても、すぐに合法な手を返す。"""
    res = run_js({"cmd": "egcap", "seeds": list(range(6)), "budget": 1})
    assert res and all(r["legal"] for r in res)
    assert all(r["ms"] < 1000 for r in res)


def test_search_returns_legal_moves():
    for level in ("standard", "greedy"):
        res = run_js({"cmd": "search", "seeds": [1, 2, 3], "plies": 20, "level": level})
        assert res and all(r["legal"] for r in res)


@pytest.mark.slow
def test_browser_ai_beats_greedy():
    """ブラウザ版の標準設定（MCTS 2000回＋評価関数）が、貪欲法に勝ち越す。"""
    res = run_js({"cmd": "match", "seeds": [1, 2, 3, 4], "a": "standard", "b": "greedy"})
    wins = sum(r["diff_a"] > 0 for r in res)
    mean = sum(r["diff_a"] for r in res) / len(res)
    assert wins >= 6 and mean > 5, res


def run_features(tiles: list, cases: list[dict]) -> list[dict]:
    r = subprocess.run(
        [NODE, str(ROOT / "tests" / "play_features_harness.js")],
        input=json.dumps({"tiles": tiles, "cases": cases}),
        capture_output=True, text=True, check=True, timeout=120,
    )  # fmt: skip
    return json.loads(r.stdout)


def test_screen_features_match_python(tmp_path):
    """対戦画面の特徴計算（play_features.js）が、毎手の予測得点と終局の得点内訳で Python 版と一致する。"""
    import random

    from carcassonne.agents import RandomAgent
    from carcassonne.webplay import HumanGame, tile_library

    tiles = tile_library()
    cases, expect, end_cases, finals = [], [], [], []
    for seed in range(6):
        g = HumanGame(seed, seed % 2, "test", RandomAgent(), "t", tmp_path / "g.jsonl")
        rng = random.Random(seed)
        while True:
            v = g.view()
            if not v["over"]:
                proj = g.st.projected_scores()
                cases.append({"board": v["board"], "meeples": v["meeples"]})
                expect.append([p - s for p, s in zip(proj, v["scores"])])
            if v["over"]:
                break
            p = rng.choice(v["placements"])
            piece = rng.choice(p["pieces"] + [None]) if p["pieces"] and rng.random() < 0.7 else None
            g.human_move(p["x"], p["y"], p["v"], piece)
        # 終局: 最後の1手を終局処理なしで指した得点 + 終局で加わる点数 = 最終得点
        pre = State.new_game(seed)
        *head, last = g.st.history
        for x, y, _, vi, piece in head:
            pre.apply(Move(x, y, vi, piece))
        pre._finish = lambda pre=pre: setattr(pre, "over", True)
        pre.apply(Move(last[0], last[1], last[3], last[4]))
        end_cases.append({"board": g.view()["board"], "meeples": g.view()["end_meeples"]})
        finals.append([f - s for f, s in zip(g.st.scores, pre.scores)])
    got = run_features(tiles, cases + end_cases)
    assert [r["total"] for r in got[: len(expect)]] == expect
    ends = got[len(expect) :]
    assert [r["total"] for r in ends] == finals
    for r in ends:
        for pl in (0, 1):
            assert sum(r["kinds"][pl].values()) == r["total"][pl]
    assert sum(sum(e) for e in expect) > 200  # ミープルのいる局面を十分に確かめている


def test_move_why_states_only_what_happened():
    """手の理由（play_local.js の moveWhy）: 書いた点が実際に入った点と同じで、比べた差は1点以上か「ほぼ同じ」。"""
    import re

    rows = run_js({"cmd": "why", "seeds": [3, 8], "plies": 40})
    assert len(rows) == 80
    facts = (
        "を完成させて",
        "を乗っ取る",
        "に並び",
        "にミープルを置く",
        "を広げる",
        "タイルだけ置き",
    )
    for r in rows:
        why = r["why"]
        assert why and r["missing"] is None
        assert any(f in why for f in facts), why
        m = re.search(r"を完成させて(\d+)点", why)
        o = re.search(r"（相手にも(\d+)点）", why)
        assert (int(m.group(1)) if m else 0) == r["gain"], why
        assert (int(o.group(1)) if o else 0) == r["opp"], why
        if r["piece"] < 0:
            assert "にミープルを置く" not in why
        for d in re.findall(r"約(\d+)点よい", why):
            assert int(d) >= 1, why


def test_end_review_grades_each_own_move_once():
    """初心者モードの終局の振り返り（docs/play.html の「振り返り」欄の元）: 自分の手を1手ずつ、待ったで
    取り消した手は除いて採点し、手数は棋譜の手数（押すとその手から再生する）と一致する。"""
    got = run_js({"cmd": "review", "seed": 5, "seat": 1, "undoAt": 3})
    review, who, h = got["review"], got["who"], got["human_seat"]
    plies = [r["ply"] for r in review]
    assert plies == [i + 1 for i, p in enumerate(who) if p == h]
    assert all(r["loss"] is None or r["loss"] >= 0 for r in review)
    assert all({"x", "y", "v", "piece", "kind"} <= r["best"].keys() for r in review)


def test_levels_use_same_reselect_as_python():
    """対戦ページの「最強」「標準」の選び直し（rr・rb）が Python 版の webplay.make_agent と同じ。"""
    import json as _json

    from carcassonne.webplay import RESELECT, STRONG_RESELECT, make_agent

    text = (ROOT / "docs" / "play_data.js").read_text(encoding="utf-8")
    for level, rs in (("strong", STRONG_RESELECT), ("standard", RESELECT)):
        key = f'"{level}":'
        lv = _json.loads(text[text.index(key) + len(key) : text.index("}", text.index(key)) + 1])
        for k, v in rs.items():
            assert lv[k] == v
        agent = make_agent(level)
        assert agent.reselect_reply == rs["rr"] == 2
        assert agent.reply_beam == rs["rb"]
        assert agent.reselect_k == rs["rk"] == lv["rk"]
        assert agent.n_sims == lv["sims"]
        # 評価の前に進める手数と、終局まで読み切る残り枚数も同じ（ブラウザだけ時間の上限 egMs がある）
        assert (agent.rollout_depth or 0) == lv["depth"]
        assert agent.endgame == lv["eg"] == 3
        # 「標準」だけ NNUE 風の評価（R-028）。ブラウザ版も同じ（lv["nn"]）
        from carcassonne.nnue import MODE

        assert (agent.eval_mode == MODE) == (level == "standard") == bool(lv.get("nn"))


def test_predraw_shows_the_tile_you_will_get():
    """先引き（docs/play.html）: 自分の手の直後（AIの番）に出す次のタイルは、AIが指したあとに実際に配られる
    自分のタイルと同じ（置けずに引き直したときだけ違い、棋譜ログに注意が出る）。自分の番には出さない。"""
    for seed, seat in ((3, 0), (8, 1)):
        steps = run_js({"cmd": "predraw", "seed": seed, "seat": seat})["steps"]
        assert len(steps) > 30
        for s in steps:
            assert s["afterNext"] is None  # 自分の番（と終局）には出さない
            if s["next"] is None:
                continue
            # 山札の残り（公開情報）にまだ数えられている（画面側で1枚引く）
            assert s["nextRem"] >= 1
            if not s["over"] and s["cur"] is not None:
                assert s["cur"] == s["next"] or s["discardNote"]
        assert sum(s["next"] is not None for s in steps) >= len(steps) - 2


def test_replay_logs_discarded_tile():
    """置けないタイルを除外して引き直したことを、棋譜ログ（再生）に出す。"""
    rec = run_js({"cmd": "record", "seeds": [48]})[0]  # 1手目のあとで修道院が置けなくなる山札
    st = State(rec["deck"], TS)
    x, y, v, p = rec["moves"][0]
    st.apply(Move(x, y, v, None if p is None or p < 0 else p))
    assert st.discarded and not st.over
    out = run_js({"cmd": "replay", "records": [rec], "ply": 1})["out"][0]
    assert out["discardNotes"] == [
        [st.player, "引いたタイルは置ける場所が無いので捨て、引き直しました"]
    ]
    out0 = run_js({"cmd": "replay", "records": [rec], "ply": 0})["out"][0]
    assert out0["discardNotes"] == []


def test_replay_breakdown_adds_up_to_the_margin():
    """勝敗の内訳（再生の「勝敗の内訳を調べる」）: 全部の手を1手ずつ採点し、先手と最初のタイル − 人のミス + 相手のミス
    + 引きの運 が終局の点差（人 − 相手）にちょうど戻る。ミスは0以上。投了した（途中の）棋譜は出さない。"""
    rec = run_js({"cmd": "record", "seeds": [11]})[0]
    cut = dict(rec, moves=rec["moves"][:10], resigned=rec.get("human_seat", 0))
    full, part = run_js({"cmd": "breakdown", "records": [rec, cut]})
    assert full["complete"] and not part["complete"]
    assert part["st"].get("unavailable") and part["st"]["result"] is None
    r, n = full["st"]["result"], len(rec["moves"])
    assert full["steps"] <= n + 1  # Worker の数ずつ採点して進み具合を返し、最後に結果
    h = rec.get("human_seat", 0)
    assert r["fin"] == r["scores"][h] - r["scores"][1 - h]
    assert r["lossMe"] >= 0 and r["lossOp"] >= 0
    assert (
        abs(r["start"] - r["lossMe"] + r["lossOp"] + r["luck"] - r["fin"]) <= 0.25
    )  # 4つを0.1点に丸めた分だけずれる
    assert (
        abs(r["luckMe"] + r["luckOp"] - r["luck"]) <= 0.15
    )  # タイル運は引いた人ごとに分けても合計は同じ


def test_end_luck_runs_in_background_and_is_reused_by_replay():
    """終局の窓のタイル運（/api/record_breakdown）: 今の対局を変えずに裏で勝敗の内訳を出し（進み具合は増えていく）、
    同じ棋譜を「振り返る」で開くと、再生の「勝敗の内訳」は採点し直さずに同じ結果をすぐ返す。"""
    rec = run_js({"cmd": "record", "seeds": [11]})[0]
    out = run_js({"cmd": "recbd", "record": rec})
    r = out["result"]
    assert r is not None and out["again"] == r
    assert out["done"] == sorted(out["done"]) and out["done"][-1] == len(rec["moves"])
    assert out["steps"] < len(rec["moves"])  # 2手ずつ同時に採点する


@pytest.mark.slow
def test_replay_breakdown_uses_one_fixed_referee():
    """勝敗の内訳は、端末や1手ごとの「AIの評価」（シャラクソンヌ・Lite・小江戸くん。探索のぶれあり）に左右されない
    （2026-12-09: 同じ対局の「AIのミス」が採点AIで +36 と +122 に分かれた再発防止）。
    - 何度出しても、先に1手ごとの評価を出しておいても同じ数字で、各手のミスは決まった採点役 moveValues（乱数を使わない
      2手読み）を直接呼んだ値の合計と一致する（探索の値で採点し直すと一致しない）
    - 単位は点: 最後の手の採点は、その手で終局した実際の点差（勝率を点に直した値・50×勝率などではない）"""
    rec = run_js({"cmd": "record", "seeds": [12]})[0]
    out = run_js({"cmd": "bdfixed", "record": rec, "analyzeFirst": [1, 2, 3]})
    first, again = out["results"]
    assert first is not None and first == again
    assert (first["lossMe"], first["lossOp"]) == (out["lossMe"], out["lossOp"])
    assert out["last"]["a"] == out["margin"]
    assert out["last"]["v"] >= out["last"]["a"]


def test_enter_game_by_hand_and_review():
    """対局の入力（docs/play.html「対局を入力」、BGA や盤で遊んだ対局を並べてAIに聞く）: 手番ごとに引いたタイルを
    選んで両方の手を置くと、元の対局と同じ得点になり、待った・入力の続き（開き直し）・振り返りの再生ができる。"""
    recs = run_js({"cmd": "record", "seeds": list(range(1, 9))})
    rec = next(
        r for r in recs if len(r["moves"]) == 71
    )  # 捨て札の無い対局（最後まで入れると終局する）
    for args in ({"n": 20, "resumeAt": 10}, {"resumeAt": 30}):
        out = run_js({"cmd": "edit", "record": rec, **args})
        assert "fatal" not in out, out
        assert out["start"] == {"pick": True, "current": None, "placements": 0, "left": 71}
        assert out["errors"][0] == "先に引いたタイルを選んでください"
        assert out["undo"]["ply"] == 4 and not out["undo"]["pick"]  # 戻した手のタイルは選んだまま
        end, r = out["end"], out["record"]
        assert end["scores"] == end["want"]
        assert end["over"] == ("n" not in args)
        assert all("置ける場所が無い" not in t for t in end["events"])
        assert all(t.startswith(("先手（赤）", "後手（青）")) for t in end["events"])
        assert (
            r["moves"] == rec["moves"][: end["ply"]] and r["deckHead"] == rec["deck"][: end["ply"]]
        )
        assert r["ava"] and r["entered"]
        assert out["replay"]["total"] == end["ply"] and out["replay"]["scores"] == end["scores"]
        assert out["back"] == end["ply"]  # 振り返りを終えると入力に戻る
        assert out["closed"] is None  # 入力を終えると、裏の対局（無ければ無し）に戻る
    assert (
        "そのタイルはもう残っていません"
        in run_js({"cmd": "edit", "record": rec, "n": 20})["errors"]
    )


def test_resign_keeps_record_until_resignation():
    """投了（docs/play.html の「投了」）: 自分の手番で投了すると終局になり、投了までの棋譜（resigned 付き）が残る。
    そのあとは指せず、開き直しても投了したまま、棋譜は再生でき、研究用の検査（human_games.normalize）も通る。"""
    from carcassonne import human_games as hg

    got = run_js({"cmd": "resign", "seed": 7, "seat": 0, "moves": 6})
    assert got["before"] == {"player": 0, "over": False}
    v, rec = got["view"], got["record"]
    assert v["over"] and v["resigned"] == 0 and v["placements"] == 0 and v["current"] is None
    assert not v["can_undo"] and isinstance(v["review"], list)
    assert v["events"][0]["text"] == "あなた: 投了しました"
    assert rec["resigned"] == 0 and len(rec["moves"]) == 12  # 自分6手・AI6手
    assert all(e for e in got["errs"])  # 投了のあとは投了・待った・ヒント・着手ができない
    assert got["reopened"] == {"over": True, "resigned": 0, "moves": 12}
    assert got["replay"] == {"over": False, "resigned": 0, "ply": 12, "total": 12}
    norm = hg.normalize(rec)
    assert norm["resigned"] == 0 and norm["scores"] == rec["scores"]
    assert not hg.rec_human_won(norm)


def test_retry_blunder_grades_new_move_then_shows_answer():
    """悪手のやり直し（docs/play.html の振り返りの「悪手をやり直す」）: 終局した自分の対局で、
    選んだ手の直前の局面（同じタイル）から置き直せる。元と同じ手は元の損のまま、おすすめの手は損 0、
    「答えを見る」は置かずにおすすめだけ出す。AIの手はやり直せず、やり直し中は待った・ヒント・投了ができず、
    終わると元の終局の画面に戻る（このブラウザに残した対局は書き換えない）。"""
    got = run_js({"cmd": "retry", "seed": 5, "seat": 1})
    p1, p2 = got["picks"]
    st = got["start"]
    assert (st["n"], st["total"], st["ply"]) == (1, 2, p1["ply"])  # 同じ手を2回渡しても1問
    assert st["board"] == p1["ply"] and st["placements"] > 0 and st["result"] is None
    assert st["best"] is None  # 置く前は答えを見せない
    # 元と同じ手は元の損のまま、最善と同等（eq）にもしない（採点の揺れで同じ悪手が良い手と出ないように）
    assert got["same"]["result"] == {
        "loss": p1["loss"],
        "same": True,
        "gave_up": False,
        "eq": False,
    }
    assert got["same"]["board"] == st["board"] + 1 and got["same"]["placements"] == 0
    assert got["same"]["best"] is not None
    assert got["again"]["board"] == st["board"] and got["again"]["result"] is None
    ans = got["answer"]
    assert ans["result"]["gave_up"] and ans["board"] == st["board"] and ans["best"]
    assert got["bestMove"]["result"]["loss"] == 0 and got["bestMove"]["result"]["eq"]
    assert got["next"]["ply"] == p2["ply"] and got["next"]["n"] == 2
    assert got["done"]["done"] and got["done"]["placements"] == 0
    assert got["back"] == {"over": True, "retry": None, "same": True}
    assert got["saved"] == {"moves": got["recMoves"]}
    errs = got["errs"]
    assert errs["aiPly"] and errs["twice"] and errs["undo"] and errs["hint"] and errs["resign"]


def test_replay_shows_ai_pick_on_every_move():
    """振り返りの再生では、どの手にもAIのおすすめ（last_coach）を出す。前は損1点以上の手だけで、多くの手で何も出ず
    「一度最後まで進めて戻らないと出ない」ように見えた（2026-12-11 satou）。指した手と同じなら same=True（盤は「AIと同じ」）、
    違えば same=False（差が1点未満でもおすすめを描く）。先に採点した手（前もっての採点）も、進めたときにそのまま出る。"""
    rec = run_js({"cmd": "record", "seeds": [21]})[0]
    out = run_js({"cmd": "replaycoach", "record": rec, "n": 8})
    assert len(out) == 8
    for o in out:
        c = o["coach"]
        assert c is not None, f"{o['ply']}手目におすすめが無い"
        assert o["done"] == 8
        b = c["best"]
        same = (b["x"], b["y"], b["v"], b["piece"]) == tuple(
            o["played"][k] for k in ("x", "y", "v", "piece")
        )
        assert c["same"] == same
        if c["same"]:
            assert o["loss"] is not None and o["loss"] < 1
        # 候補手の点差の帯（gradeMove）: 指した手が候補にあれば、分布・揺れを考えた順位・最善と同等か
        if o["loss"] is not None:
            assert isinstance(c["eq"], bool) and c["dist"][c["me"]][0] == o["loss"]
            assert 1 <= c["rank"] <= c["nc"] and 1 <= c["eqn"] <= c["nc"] and len(c["dist"]) <= 40
            if c["same"]:
                assert c["eq"] and c["rank"] == 1


def test_coach_last_grades_only_the_latest_own_move():
    """初心者モードでない対局でも、読みが疑問手・悪手と判定した直前の自分の手は /api/coach_last で後から採点し、
    AIならどこに置いたかを出す（2026-12-11 satou「疑問手でAIの置き方が出ないことがある」）。
    AIの手・採点済みの手・次の自分の手を指したあとの古い手は採点しない。"""
    got = run_js({"cmd": "coachlast"})
    assert got["before"] is None and got["none"] is None
    assert got["wrong"] is None
    c = got["coach"]
    assert c is not None and c["ply"] == got["ply"]
    assert {"x", "y", "v", "piece"} <= c["best"].keys() and isinstance(c["same"], bool)
    assert got["log"] == 1  # 棋譜ログにも1行（初心者モードと同じ書き方）
    assert got["again"] is None
    assert got["staleCoach"] is None and got["stale"] is None


def test_report_card_sums_own_graded_moves():
    """終局の成績表（docs/play.html の「成績表」の元、web/play_local.js の reportCard）: 初心者モードの採点から、
    最善手とほぼ同じ手（損1点未満）の数・場面ごとの損・どこで損したかを出し、足すと採点の合計に戻る。
    再生の「成績表を作る」（/api/replay_card）は自分の手を1手ずつ採点して進み、全部済むと同じ形の成績表を返す。"""
    got = run_js({"cmd": "card", "seed": 5, "seat": 1})
    scored = [r for r in got["review"] if r["loss"] is not None]
    for c in (got["card"], got["replay"]):
        assert c is not None
        assert sum(p["n"] for p in c["phases"]) == c["n"]
        assert abs(sum(p["loss"] for p in c["phases"]) - c["loss"]) < 0.2
        assert sum(a["loss"] for a in c["areas"]) <= c["loss"] + 0.2
        assert {a["key"] for a in c["areas"]} <= {"C", "R", "M", "F", "extra", "last", "place"}
        assert [a["loss"] for a in c["areas"]] == sorted(
            (a["loss"] for a in c["areas"]), reverse=True
        )
    card = got["card"]
    assert card["n"] == len(scored)
    # 最善手と同等＝損が採点の揺れの範囲（gradeMove の eq）
    assert all(isinstance(r["eq"], bool) for r in scored)
    assert card["good"] == sum(r["eq"] for r in scored)
    assert abs(card["loss"] - sum(r["loss"] for r in scored)) < 0.2
    # 再生: 自分の手（人の席の手）を全部採点してから成績表
    mine = len(got["review"])
    steps = got["steps"]
    assert steps == sorted(steps) and steps[-1] == mine
    assert got["replay"]["n"] == mine


def _opt(cell, visits, diff, **kw):
    return {"cell": cell, "g": 0, "piece": -1, "visits": visits, "diff": diff, **kw}


def test_grade_move_allows_for_scoring_wobble():
    """2026-12-22 satou「最善手もタイミングで揺れる。評価が同じぐらいならそれを考えた仕組みに」。
    損が、その手を読んだ回数から見積もった揺れ（小江戸くんは 2σ = 2·min(1.5, 0.25 + 4/√visits) 点）以内なら最善と同等（eq）。
    順位は揺れを超えてはっきり良い手の数＋1、分布には読んだ回数4以上の候補と指した手が損の小さい順に入る。"""
    opts = [
        _opt(0, 900, 10.0),
        _opt(1, 400, 9.5),
        _opt(2, 100, 8.0),
        _opt(3, 30, 2.0),
        _opt(4, 2, -20.0),
    ]
    near = run_js({"cmd": "grade", "opts": opts, "played": [1, 0, -1]})
    assert near["loss"] == 0.5 and near["eq"] and near["rank"] == 1
    assert near["nc"] == 4 and [d[0] for d in near["dist"]] == [
        0,
        0.5,
        2,
        8,
    ]  # 2回しか読んでいない手は入らない
    assert (
        near["eqn"] == 2
    )  # 損0.5点（400回、揺れの幅 2·0.45=0.9）は入り、損2点（100回、幅 2·0.65=1.3）は外れる
    mid = run_js({"cmd": "grade", "opts": opts, "played": [2, 0, -1]})
    assert (
        mid["loss"] == 2 and not mid["eq"] and mid["rank"] == 2
    )  # 0点の手とは揺れを超えて差があるが、0.5点の手とは差が揺れの内
    # 読んだ回数の少ない手は、同じ損でも揺れの範囲が広い
    few = run_js(
        {"cmd": "grade", "opts": [_opt(0, 900, 10.0), _opt(1, 9, 8.0)], "played": [1, 0, -1]}
    )
    assert few["eq"] and few["dist"][few["me"]] == [2, 3]  # 2·min(1.5, 0.25+4/3)
    # ただし揺れの幅は小江戸くんで最大3点（疑問手の5点を最善と同等にしない）、シャラクソンヌは揺れが小さく最大2点
    one = run_js(
        {"cmd": "grade", "opts": [_opt(0, 900, 10.0), _opt(1, 1, 6.0)], "played": [1, 0, -1]}
    )
    assert one["loss"] == 4 and not one["eq"]
    deep = [dict(o, by="deep") for o in (_opt(0, 2400, 10.0), _opt(1, 8, 7.0))]
    got = run_js({"cmd": "grade", "opts": deep, "played": [1, 0, -1]})
    assert not got["eq"] and got["dist"][got["me"]] == [3, 2]
    # 読み切った手（exact）は揺れ 0。読んでいない手（opts に無い）は損が出ない
    exact = run_js(
        {
            "cmd": "grade",
            "opts": [_opt(0, 1, 30.0, exact=True), _opt(1, 1, 29.5, exact=True)],
            "played": [1, 0, -1],
        }
    )
    assert exact["loss"] == 0.5 and not exact["eq"] and exact["rank"] == 2
    assert run_js({"cmd": "grade", "opts": opts, "played": [9, 0, -1]}) == {
        "loss": None,
        "eq": None,
    }


def test_old_saved_game_without_tile_in_best_reopens():
    """前の版が残した終局の対局（採点の best にタイルの t・v が無い）を開き直しても落ちず、成績表も出す。
    2026-12-22 本番の対戦ページで、開いただけで「問題が起きました」が出ていた（reportCard が LIB[undefined]）。"""
    got = run_js({"cmd": "oldsave", "seed": 5, "seat": 0})
    assert got["n"] > 3
    assert got["err"] is None
    assert got["over"] is True and got["card"] is True
