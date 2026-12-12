"""「見た目」のデザイン（web/look/）で使う木目・紙の画像を作る（2026-12-12 案A 木のテーブル・案B 夜のカフェ・案C 古地図）。

    py scripts/make_look_textures.py   # web/look/*.webp を作り直す（Pillow が要る: pip install pillow）

写真の素材は使わず、ノイズから描く（権利の心配がなく、1枚10〜30KB と軽い）。ノイズは FFT で作るので
上下左右がつながり、canvas の repeat や CSS の背景で並べても継ぎ目が出ない。乱数の種は固定（毎回同じ絵）。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
N = 512
FY = np.fft.fftfreq(N)[:, None]
FX = np.fft.fftfreq(N)[None, :]


def noise(sx: float, sy: float, p: float, seed: int) -> np.ndarray:
    """周期的（つなぎ目なし）なノイズ。sx・sy が大きいほどその向きにゆっくり変わる（伸びる）"""
    w = np.random.default_rng(seed).standard_normal((N, N))
    k = np.sqrt((FX * sx) ** 2 + (FY * sy) ** 2) + 1e-6
    amp = 1 / k**p
    amp[0, 0] = 0
    out = np.real(np.fft.ifft2(np.fft.fft2(w) * amp))
    return (out - out.mean()) / out.std()


def ramp(t: np.ndarray, cols: list) -> np.ndarray:
    c = np.array(cols, float)
    t = np.clip(t, 0, 1) * (len(c) - 1)
    i = np.minimum(t.astype(int), len(c) - 2)
    f = (t - i)[..., None]
    return c[i] * (1 - f) + c[i + 1] * f


def wood(cols: list, seed: int, seam: float = 0.55, gloss: float = 0.06) -> np.ndarray:
    """横向きの板3枚。板ごとに年輪（晩材の濃い線）を、ゆるく曲がる流れで描き、細い繊維と継ぎ目を足す"""
    y = np.arange(N)[:, None] * np.ones((1, N))
    img = np.zeros((N, N, 3))
    edges = np.linspace(0, N, 4).astype(int)
    fib, fib2, big = (
        noise(60, 0.7, 0.9, seed + 1),
        noise(25, 1.5, 1.2, seed + 3),
        noise(3, 1, 2.2, seed + 2),
    )
    for i in range(3):
        a, b = edges[i], edges[i + 1]
        s = np.random.default_rng(seed + 10 + i)
        f, off = s.uniform(0.05, 0.09), s.uniform(0, 1)
        warp = (
            noise(4, 1, 2.6, seed + 20 + i) * s.uniform(28, 45)
            + noise(10, 1.5, 1.8, seed + 40 + i) * 4
        )
        c = (a + b) / 2 + s.uniform(-20, 20)
        h = np.abs(y - c) * (1 + 0.25 * noise(8, 1, 2, seed + 60 + i)) + warp * 0.6 + (y - a) * 0.4
        r = (h * f + off) % 1.0
        late = np.exp(-(((r - 0.82) / 0.07) ** 2))
        t = (
            0.62
            - 0.22 * r**1.5
            - 0.30 * late
            + 0.06 * fib
            + 0.04 * fib2
            + 0.05 * big
            + s.uniform(-0.07, 0.07)
        )
        img[a:b] = ramp(t, cols)[a:b]
        img[a : a + 2] *= seam
        img[a + 2 : a + 4] *= 1 + gloss
    pores = noise(40, 0.5, 0.5, seed + 5)
    img *= (1 - 0.06 * (pores > 1.7))[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)


def paper(base: tuple, seed: int) -> np.ndarray:
    n = (
        noise(1, 1, 0.35, seed) * 0.025
        + noise(2, 2, 2.0, seed + 1) * 0.045
        + noise(0.5, 8, 1.0, seed + 2) * 0.012
    )
    return np.clip(np.array(base, float)[None, None] * (1 + n[..., None]), 0, 255).astype(np.uint8)


TEXTURES = {
    "oak": lambda: wood([(150, 102, 58), (184, 133, 82), (206, 160, 106), (190, 140, 88)], seed=1),
    "walnut": lambda: wood(
        [(52, 33, 22), (78, 50, 32), (102, 68, 44), (84, 55, 36)], seed=4, seam=0.5, gloss=0.08
    ),
    "linen": lambda: paper((246, 242, 233), seed=9),
    "parch": lambda: paper((233, 220, 190), seed=7),
}


def main() -> None:
    from PIL import Image

    out = ROOT / "web" / "look"
    out.mkdir(exist_ok=True)
    for name, make in TEXTURES.items():
        Image.fromarray(make()).save(out / f"{name}.webp", quality=80, method=6)
        print(f"wrote web/look/{name}.webp ({(out / f'{name}.webp').stat().st_size} bytes)")


if __name__ == "__main__":
    main()
