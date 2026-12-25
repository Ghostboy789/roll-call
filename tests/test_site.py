import hashlib
import json
import re

import pytest

from rollcall import render

ART = render.ROOT / "artefacts"
pytestmark = pytest.mark.skipif(not all((ART / n).exists() for n in render.ARTEFACTS),
                                reason="artefacts not built yet")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return render.build(ART, tmp_path_factory.mktemp("site"))


def pages(site):
    return {p.name: p.read_text() for p in site.glob("*.html")}


def test_size_and_no_external_scripts(site):
    total = sum(p.stat().st_size for p in site.rglob("*") if p.is_file() and p.parent == site)
    assert total < 300_000
    for name, h in pages(site).items():
        assert not re.search(r"<script[^>]+src=", h), name


def test_internal_links_resolve(site):
    for name, h in pages(site).items():
        for href in re.findall(r'href="([^"#]+)"', h):
            if href.startswith(("http://", "https://")):
                continue
            assert (site / href).exists(), f"{name}: {href}"


def test_headline_numbers_match_result(site):
    res = json.loads((ART / "holdout_result.json").read_text())
    h = pages(site)["index.html"]
    assert res["verdict"] in h
    assert f"{res['capture_at_25']['candidate']:.1f}%" in h
    assert f"{res['capture_at_25'][res['comparator']]:.1f}%" in h
    assert render.pts(res["difference_points"]) in h
    for x in res["interval"]:
        assert render.pts(x) in h


def test_rebuild_is_byte_identical(site, tmp_path):
    again = render.build(ART, tmp_path / "again")
    for p in site.rglob("*"):
        if p.is_file():
            assert p.read_bytes() == (again / p.relative_to(site)).read_bytes(), p.name


# SHA-256 of lower-case words that must never appear on the site; kept as hashes so the repo never spells them.
BANNED = {
    "c857d09db23e6822e3600bc06ad8d58f92ed62bc8efd81c753f77048662cb97d",
    "c70eca6b0f88f44d81a41311647e50fda1ac454ec04ffd442b0eb4743a993131",
    "60965168ce762e949600281ba6d01fee136e5b6e8257b1f216f9025ed324474c",
    "7d3194f79e645c42e4396dda38be04766810ec6a00d00aced3ffc2a0a1f1a9ef",
    "57de4cf40144bdf7d00010f2f5557a7d642c2b9705309bfade167dd313e2ca93",
    "103608b9bff4544a5b2165da2d9aa0cfeb4bb28fc0f4a7468ab5e2a74448f5a2",
    "62f8e1ec095e1857446d403d1431007de8813aea9553a56ccd4552a131b1f297",
}


def test_no_banned_words_in_site(site):
    for name, h in pages(site).items():
        words = set(re.findall(r"[a-z]+", h.lower()))
        hits = [w for w in words if hashlib.sha256(w.encode()).hexdigest() in BANNED]
        assert hits == [], name
