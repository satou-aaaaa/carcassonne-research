# 人との対局のまとめ（自動）

対戦ページから送ってもらった棋譜（data/human_games.jsonl）の集計。`python scripts/human_games.py report` で作り直す。

受け取った対局: 142局

| AIの強さ | 局数 | 人の勝ち（同点は後手の勝ち） | うち同点 | 人から見た平均得点差 | うちヒント等あり |
|---|---:|---:|---:|---:|---:|
| strong | 51 | 24 | 1 | -2.5 | 48 |
| standard | 13 | 8 | 1 | +0.4 | 9 |
| greedy | 2 | 2 | 0 | +22.5 | 2 |
| deep | 62 | 24 | 1 | -4.4 | 46 |
| lite | 14 | 5 | 0 | -2.3 | 13 |

## 対局の一覧（押すと一手ずつ再生）

新しい50局だけ。全部は [みんなの対局](https://satou-aaaaa.github.io/carcassonne-research/research/games.html) で見られる。

- [142局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=142): 人（先手）120 − AI 102（deep、71手）
- [141局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=141): 人（後手）98 − AI 107（deep、71手）
- [140局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=140): 人（先手）94 − AI 99（lite、71手）
- [139局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=139): 人（先手）108 − AI 111（lite、71手）
- [138局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=138): 人（後手）103 − AI 81（deep、71手）
- [137局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=137): 人（先手）111 − AI 87（deep、71手）
- [136局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=136): 人（後手）107 − AI 103（deep、71手）
- [135局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=135): 人（後手）96 − AI 99（lite、71手）
- [134局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=134): 人（後手）111 − AI 96（standard、71手）
- [133局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=133): 人（先手）101 − AI 114（lite、71手）
- [132局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=132): 人（後手）103 − AI 128（standard、71手）
- [131局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=131): 人（先手）95 − AI 101（lite、71手）
- [130局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=130): 人（先手）108 − AI 91（deep、71手）
- [129局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=129): 人（先手）90 − AI 86（deep、71手）
- [128局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=128): 人（後手）85 − AI 100（strong、71手）
- [127局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=127): 人（先手）86 − AI 98（lite、71手）
- [126局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=126): 人（先手）85 − AI 116（lite、71手）
- [125局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=125): 人（先手）98 − AI 111（lite、71手）
- [124局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=124): 人（先手）82 − AI 75（deep、71手）
- [123局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=123): 人（後手）111 − AI 76（deep、71手）
- [122局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=122): 人（先手）87 − AI 73（deep、71手）
- [121局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=121): 人（先手）103 − AI 85（strong、71手）
- [120局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=120): 人（先手）110 − AI 107（deep、71手）
- [119局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=119): 人（先手）102 − AI 82（lite、71手）
- [118局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=118): 人（先手）121 − AI 100（lite、71手）
- [117局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=117): 人（後手）109 − AI 106（lite、71手）
- [116局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=116): 人（後手）103 − AI 127（deep、71手）
- [115局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=115): 人（後手）94 − AI 113（deep、71手）
- [114局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=114): 人（後手）128 − AI 94（deep、71手）
- [113局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=113): 人（先手）19 − AI 26（deep、42手、人の投了）
- [112局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=112): 人（先手）79 − AI 71（deep、71手）
- [111局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=111): 人（先手）81 − AI 105（lite、71手）
- [110局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=110): 人（先手）82 − AI 84（deep、71手）
- [109局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=109): 人（後手）128 − AI 98（lite、71手）
- [108局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=108): 人（先手）83 − AI 79（lite、71手）
- [107局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=107): 人（先手）87 − AI 71（deep、71手）
- [106局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=106): 人（先手）77 − AI 74（strong、71手）
- [105局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=105): 人（先手）88 − AI 107（strong、71手）
- [104局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=104): 人（先手）79 − AI 102（deep、71手）
- [103局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=103): 人（後手）91 − AI 103（deep、71手）
- [102局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=102): 人（後手）74 − AI 108（deep、71手）
- [101局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=101): 人（後手）78 − AI 81（deep、71手）
- [100局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=100): 人（先手）99 − AI 77（deep、71手）
- [99局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=99): 人（先手）90 − AI 120（standard、71手）
- [98局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=98): 人（先手）93 − AI 85（greedy、71手）
- [97局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=97): 人（後手）81 − AI 111（deep、71手）
- [96局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=96): 人（先手）71 − AI 99（strong、71手）
- [95局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=95): 人（後手）79 − AI 102（deep、71手）
- [94局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=94): 人（後手）63 − AI 88（deep、71手）
- [93局目](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=93): 人（後手）97 − AI 102（deep、71手）

## AIの読みが外れた人の手（AIの見積もりが大きく下がった順）

AI視点の評価（最新チャンピオンの線形評価、単位は得点差）が、人の手の直前と直後でどれだけ下がったか。大きいものは、AIがその手の価値を低く見ていた候補（弱点探しの出発点）。

対局の番号を押すと、対戦ページでその手の直前から一手ずつ再生できる。

| 対局 | 手数 | 置いた場所 (x, y) | 下がり幅 |
|---:|---:|---|---:|
| [118](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=118&ply=66) | 67 | (0, 3) | +47.9 |
| [138](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=138&ply=61) | 62 | (-4, 0) | +28.6 |
| [33](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=33&ply=68) | 69 | (6, -2) | +26.0 |
| [123](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=123&ply=61) | 62 | (-2, 7) | +26.0 |
| [35](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=35&ply=58) | 59 | (-1, 7) | +24.8 |
| [109](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=109&ply=61) | 62 | (-2, -3) | +23.2 |
| [65](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=65&ply=68) | 69 | (2, -7) | +23.1 |
| [16](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=16&ply=68) | 69 | (2, -3) | +22.5 |
| [31](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=31&ply=66) | 67 | (-1, -3) | +20.6 |
| [12](https://satou-aaaaa.github.io/carcassonne-research/play.html#replay=12&ply=52) | 53 | (4, 2) | +20.4 |
