"""「見た目」のデザイン（web/look/、2026-12-12）の点検。

画像の場所は look.css からの相対で書く。ページ（web/play.html）に url(look/…) と書くと、docs/en/play.html などの
言語のページからは docs/en/look/… を探して読めない（2026-12-12 ui_check で 40 言語の対戦ページが 404 になった）。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import i18n

LOOK = ROOT / "web" / "look"


def test_pages_do_not_point_into_look_folder_relatively():
    for f in [ROOT / "web" / "play.html", *sorted((ROOT / "web").glob("*_template.html"))]:
        bad = re.findall(r"url\(\s*['\"]?look/", f.read_text(encoding="utf-8"))
        assert not bad, (
            f"{f.name}: 画像は web/look/look.css に書く（言語のページから相対パスで読めない）"
        )


def test_images_in_look_css_exist():
    css = (LOOK / "look.css").read_text(encoding="utf-8")
    names = set(re.findall(r"url\(\s*['\"]?([\w.-]+\.webp)", css))
    assert names, "look.css に画像がない"
    for n in names:
        assert (LOOK / n).exists(), n


def test_look_head_path_reaches_docs_look_from_every_depth():
    for page, lang in [
        ("play.html", "ja"),
        ("play.html", "en"),
        ("rules.html", "ja"),
        ("rules.html", "zh-Hans"),
    ]:
        h = i18n.look_head(page, lang)
        href = re.search(r'href="([^"?]+)', h).group(1)
        here = (ROOT / "docs" / i18n.ldir(lang) / i18n.out_path(page)).parent
        assert (here / href).resolve() == (ROOT / "docs" / "look" / "look.css").resolve(), (
            page,
            lang,
            href,
        )


def test_every_site_page_loads_the_look():
    """サイトのページはどれも「見た目」を読む。別の組み立て（模試 scripts/exam.py など）で作るページだけ
    抜けて、そこだけ今までの色になっていた（2026-12-22）。転送ページ・シェア用・診断のページは除く。"""
    docs = ROOT / "docs"
    skip = ("share/", "diag/", "deep/", "human_games/", "results/", "look/")
    missing = []
    for f in sorted(docs.rglob("*.html")):
        rel = f.relative_to(docs).as_posix()
        if any(s in rel for s in skip):
            continue
        h = f.read_text(encoding="utf-8")
        if 'http-equiv="refresh"' in h:  # 古い URL の転送ページ
            continue
        if "look/look.css" not in h:
            missing.append(rel)
    assert not missing, f"「見た目」を読まないページ: {missing[:10]}（全 {len(missing)} 件）"
