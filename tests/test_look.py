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

import i18n  # noqa: E402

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
