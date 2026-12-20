"""対戦ページで網のAI（シャラクソンヌ・Lite）を動かせないときの切り替えを、実際に動かして確かめる。

これまでは play_local.js に決まった1行があるかだけを見ていた（tests/test_play_deep.py）。ここでは
tests/play_fallback_harness.js で play_local.js をブラウザに似せた入れ物の中で読み込み、網の Worker を
「失敗する・落ちる・黙る・答える」偽物にして、対局が止まらずに「シャラクソンヌ → Lite → 小江戸くん」と
替わること、落ちた端末の印（cc_<網>_busy・cc_<網>_off）の扱い、Lite の Worker の作り直しを確かめる。
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node が必要")

TO_LITE = "この端末ではシャラクソンヌを動かせなかったので、ここからはシャラクソンヌLite が指します"
TO_KOEDO = "この端末ではシャラクソンヌを動かせなかったので、ここからは小江戸くんが指します"
NO_DEVICE = "（この端末では使えません）"
NO_MEMORY = "（この端末ではメモリが足りず使えません）"
NOW = 1_800_000_000_000
DAY = 86_400_000


def new(level: str, seed: int = 3, human_seat: int = 1, coach: bool = False, **kw) -> dict:
    body = {"seed": seed, "human_seat": human_seat, "level": level, "name": "", "coach": coach}
    return {"api": "/api/new", "body": body, **kw}


def run(**args) -> dict:
    args.setdefault("now", NOW)
    r = subprocess.run(
        [NODE, str(ROOT / "tests" / "play_fallback_harness.js"), json.dumps(args)],
        capture_output=True, text=True, check=True, timeout=120,
    )  # fmt: skip
    return json.loads(r.stdout)


def modes(out: dict) -> list:
    return [(e["mode"], e["threads"]) for e in out["log"]]


def test_failed_gpu_hands_the_game_to_lite_and_stays_there():
    out = run(gpu=True, workers=["error", "error", "ok"], steps=[new("deep"), new("deep", seed=4)])
    first, second = out["steps"]
    # GPU の方式を2回試して諦め、Lite が指す。対局は止まらず人の手番まで進む
    assert first["level"] == "lite" and first["player"] == 1 and first["n_board"] == 2
    assert first["events"].count(TO_LITE) == 1
    assert modes(out)[:3] == [("gpu", False), ("gpu", False), ("lite", True)]
    assert [w["terminated"] for w in out["workers"]] == [True, True, False]
    # 次の対局も（同じ設定で再戦しても）シャラクソンヌを読み込み直さず、Lite で始めて棋譜の欄に1行出す
    assert second["level"] == "lite" and second["events"][0] == TO_LITE
    assert all(m == ("lite", True) for m in modes(out)[2:])
    # 計算中の印は残さない（残ると次に開いたとき「落ちた端末」とみなされる）
    assert "cc_deep_busy" not in out["storage"] and "cc_lite_busy" not in out["storage"]
    assert "cc_deep_off" not in out["storage"]


def test_crashed_or_silent_workers_also_step_down():
    # 1つ目は読み込めず（onerror）、2つ目は何も返さない（iOS で GPU が落ちたとき）。60秒の見張りで次へ進む
    out = run(
        gpu=True,
        workers=["crash", "silent", "ok"],
        steps=[new("deep", bg=True), {"sleep": 100}, {"tick": 30_000}, {"sleep": 50}]
        + [{"tick": 31_000}, {"sleep": 100}, {"join": True}],
    )
    (game,) = out["steps"]
    assert game["level"] == "lite" and game["player"] == 1
    assert [w["how"] for w in out["workers"]] == ["crash", "silent", "ok"]
    assert out["workers"][1]["terminated"]
    assert "cc_deep_busy" not in out["storage"]


def test_silent_worker_is_not_given_up_too_early():
    # 見張りの時間（60秒）より前には諦めない
    out = run(
        gpu=True,
        workers=["silent", "ok"],
        steps=[new("deep", bg=True), {"sleep": 100}, {"tick": 55_000}, {"sleep": 100}]
        + [{"api": "/api/tiles"}],
    )
    assert [w["terminated"] for w in out["workers"]] == [False]
    assert out["steps"][0]["unavailable"] == {}
    # 考えている間は計算中の印がある（ここでページが落ちたら、次に開いたときにこの網を止める）
    assert "cc_deep_busy" in out["storage"]


def test_hidden_tab_does_not_count_as_silent():
    # 裏に回したタブはブラウザが Worker も止める。何時間裏にいても「止まった」とみなさず、見える所に戻ってから60秒数える
    out = run(
        gpu=True,
        workers=["silent", "ok"],
        steps=[new("deep", bg=True), {"sleep": 100}, {"visibility": "hidden"}, {"tick": 5_000}]
        + [
            {"tick": 3_600_000},
            {"visibility": "visible"},
            {"tick": 5_000},
            {"sleep": 100},
            {"api": "/api/tiles"},
        ],
    )
    assert [w["terminated"] for w in out["workers"]] == [False]
    assert out["steps"][0]["unavailable"] == {}


def test_frozen_page_without_hidden_state_does_not_count_as_silent():
    # アプリ内ブラウザ（WebView）は裏に回しても visibilityState が "visible" のまま、ページごと止められる。
    # 見張りの時計が長く止まっていたときは、戻ってから60秒数える（2026-12-18 の自動報告 deep gpu: timeout [deep +1154s]）
    out = run(
        gpu=True,
        workers=["silent", "ok"],
        steps=[
            new("deep", bg=True),
            {"sleep": 100},
            {"tick": 1_154_000},
            {"tick": 5_000},
            {"sleep": 100},
        ]
        + [{"api": "/api/tiles"}],
    )
    assert [w["terminated"] for w in out["workers"]] == [False]
    assert out["steps"][0]["unavailable"] == {}


def test_when_every_net_fails_koedo_plays_on():
    out = run(
        gpu=True,
        workers=["error", "error", "error", "error"],
        steps=[new("deep"), {"api": "/api/tiles"}, new("lite", seed=9)],
    )
    game, tiles, again = out["steps"]
    assert game["level"] == "strong" and game["player"] == 1
    assert game["events"][:2] == [TO_LITE, TO_KOEDO]
    # 方式はシャラクソンヌ2回（GPU）・Lite（複数スレッド → 1スレッド）の順に1回ずつ
    assert modes(out) == [("gpu", False), ("gpu", False), ("lite", True), ("lite", False)]
    assert tiles["unavailable"] == {"deep": NO_DEVICE, "lite": NO_DEVICE}
    # どちらの網も使えなくなったら、Lite を選んでも小江戸くんで始める（網はもう読まない）
    assert again["level"] == "strong" and again["events"][0] == TO_KOEDO
    assert len(out["log"]) == 4


def test_lite_retries_with_one_thread_before_giving_up():
    # WebGPU の無い端末: Lite の複数スレッドが失敗したら1スレッドで続ける（強さは替えない）
    out = run(gpu=False, workers=["error", "ok"], steps=[{"api": "/api/tiles"}, new("lite")])
    tiles, game = out["steps"]
    assert tiles["unavailable"] == {"deep": NO_DEVICE}
    assert game["level"] == "lite" and TO_KOEDO not in game["events"]
    assert modes(out) == [("lite", True), ("lite", False)]


def test_deep_cannot_be_chosen_without_webgpu():
    out = run(gpu=False, steps=[new("deep")])
    assert "error" in out["steps"][0]
    assert out["log"] == []


def test_device_that_crashed_mid_search_skips_that_net_for_two_weeks():
    # 計算中の印が残ったまま開き直された（＝その網の思考中にページが落ちた）端末
    out = run(
        gpu=True,
        storage={"cc_deep_busy": str(NOW - 1000)},
        steps=[{"api": "/api/tiles"}, new("deep")],
    )
    tiles, game = out["steps"]
    assert tiles["unavailable"] == {"deep": NO_MEMORY}
    assert out["storage"]["cc_deep_off"] == str(NOW)
    assert "cc_deep_busy" not in out["storage"]
    # シャラクソンヌを選んでも、読み込まずに Lite で始める
    assert game["level"] == "lite" and game["events"][0] == TO_LITE
    assert all(m[0] == "lite" for m in modes(out))


@pytest.mark.parametrize(("days", "blocked"), [(13, True), (15, False)])
def test_memory_block_expires(days: int, blocked: bool):
    out = run(
        gpu=True, storage={"cc_deep_off": str(NOW - days * DAY)}, steps=[{"api": "/api/tiles"}]
    )
    assert out["steps"][0]["unavailable"] == ({"deep": NO_MEMORY} if blocked else {})


def test_busy_mark_from_another_open_tab_is_not_a_crash():
    # 別のタブがいまシャラクソンヌで考えている（印は localStorage で共有）。落ちたとみなして止めてはいけない
    out = run(gpu=True, other_tab_busy="deep", steps=[{"api": "/api/tiles"}])
    assert out["steps"][0]["unavailable"] == {}
    assert "cc_deep_off" not in out["storage"]


def test_saved_deep_game_continues_with_lite_on_a_device_without_webgpu():
    saved = {
        "v": 1,
        "seed": 11,
        "deck": None,
        "human_seat": 1,
        "level": "deep",
        "name": "",
        "coach": False,
    }
    saved |= {"hints": 0, "undos": 0, "moves": [], "reviews": []}
    out = run(gpu=False, storage={"cc_live_game": json.dumps(saved)}, steps=[{"api": "/api/state"}])
    (game,) = out["steps"]
    assert game["level"] == "lite" and game["events"][0] == TO_LITE
    # AIの手番で閉じた対局は、AIの手を進めてから見せる
    assert game["player"] == 1 and game["n_board"] == 2
    assert json.loads(out["storage"]["cc_live_game"])["level"] == "lite"


def test_hints_against_koedo_never_load_a_net():
    # 初心者モード（採点）とヒントは、網を使っていなければ小江戸くんが出す（12/9 の「重くなった」の原因）
    steps = [new("strong", human_seat=0, coach=True), {"api": "/api/hint"}]
    steps += [{"api": "/api/move", "first": True}]
    out = run(gpu=True, steps=steps)
    _, hint, moved = out["steps"]
    assert out["log"] == []
    assert hint["hint"]["by"] == "js"
    assert moved["last_coach"]["best"]["by"] == "js"


def test_hint_after_lite_died_comes_from_koedo():
    steps = [new("lite", human_seat=1), {"api": "/api/hint"}]
    out = run(gpu=False, workers=["error", "error"], steps=steps)
    game, hint = out["steps"]
    assert game["level"] == "strong"
    assert hint["hint"]["by"] == "js"
    assert len(out["log"]) == 2  # 動かせなくなった網に、ヒントのためにもう一度頼まない


def test_hint_while_playing_lite_comes_from_lite():
    out = run(gpu=False, steps=[new("lite", human_seat=1), {"api": "/api/hint"}])
    game, hint = out["steps"]
    assert game["level"] == "lite" and hint["hint"]["by"] == "lite"
    assert [e["kind"] for e in out["log"]] == ["move", "analyze"]


def test_lite_worker_is_recycled_without_counting_as_a_failure():
    # 点検用の設定で、Lite の Worker を2手ごとに作り直す（iPhone の WebKit でメモリが増え続ける対策）
    steps = [new("lite", human_seat=1)] + [{"api": "/api/move", "first": True}] * 3
    out = run(gpu=False, session={"cc_diag": json.dumps({"recycle": 2})}, steps=steps)
    assert all(s["level"] == "lite" and TO_KOEDO not in s["events"] for s in out["steps"])
    moves = [e for e in out["log"] if e["kind"] == "move"]
    assert len(moves) == 4
    assert [e["worker"] for e in moves] == [0, 0, 1, 1]
    assert all(e["threads"] for e in moves)  # 作り直しは失敗ではないので、1スレッドに落とさない
    assert out["workers"][0]["terminated"] and not out["workers"][1]["terminated"]


def test_board_worker_that_fails_to_load_moves_the_search_onto_the_page():
    # 小江戸くんの Worker（play_worker.js）が読み込めなかったら、待っていた計算も画面側でやり直して対局を続ける
    steps = [new("strong", human_seat=1, coach=True), {"api": "/api/move", "first": True}]
    steps += [{"api": "/api/hint"}, {"api": "/api/move", "first": True}]
    out = run(gpu=False, play_worker="crash", steps=steps)
    assert all("error" not in s for s in out["steps"])
    first, moved, hint, again = out["steps"]
    assert first["player"] == 1 and moved["n_board"] == 4 and again["n_board"] == 6
    assert moved["last_coach"]["best"]["by"] == "js" and hint["hint"]["by"] == "js"
    assert 1 <= out["play_workers"] <= 2  # 失敗のあとは作り直さない
    assert out["log"] == []
