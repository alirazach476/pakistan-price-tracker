import json
from pathlib import Path

import pytest

from pipeline import photos

ROOT = Path(__file__).resolve().parents[1]


def test_saved_files_give_picture_links(tmp_path):
    folder = tmp_path / "ingcotool" / "2026-12-08"
    folder.mkdir(parents=True)
    (folder / "a.json").write_text(json.dumps([{"name": "Drill &amp; Bits", "permalink": "https://x/p/1",
                                                "images": [{"src": "https://x/drill.jpg"}]}, {"name": "No picture"}]))
    assert photos.saved(tmp_path).values.tolist() == [["ingcotool", "drill & bits", "https://x/p/1", "https://x/drill.jpg"]]


def test_a_shop_logo_is_not_taken_for_the_product():
    logo = '<meta property="og:image" content="https://cdn/x/logo/1.png">'
    assert photos.picture_in(logo) is None
    data = '<script type="application/ld+json">{"@type": "Product", "image": ["https://cdn/x/cake.jpg"]}</script>'
    assert photos.picture_in(logo + data) == "https://cdn/x/cake.jpg"


def test_a_page_is_read_only_once(tmp_path):
    class Session:
        asked = 0

        def get(self, url):
            Session.asked += 1
            return type("R", (), {"text": '<meta property="og:image" content="https://cdn/a.jpg">'})()

    for _ in range(2):
        assert photos.from_page("https://shop/p", tmp_path / "c.json", Session()) == "https://cdn/a.jpg"
    assert Session.asked == 1


@pytest.mark.skipif(not (ROOT / "data/warehouse/prices.duckdb").exists(), reason="needs the built warehouse")
@pytest.mark.parametrize("pid", ["o:sugar", "o:Cement", "o:Crude oil, Brent", "o:Plywood", "o:Firewood Whole", "o:nothing"])
def test_official_product_pages_open(pid):
    pytest.importorskip("streamlit")
    from test_app import page, problems

    assert not problems(page("product", product_id=pid))


def test_pages_worth_reading():
    import pandas as pd

    table = pd.DataFrame({"platform": ["a", "a", "a", "a", "b"], "product_name": ["New", "Has", "Cat 1", "Cat 2", "Hand"],
                          "product_url": ["https://a/new", "https://a/has", "https://a/c", "https://a/c", "https://b/x"],
                          "access": ["collected"] * 4 + ["saved by hand"]})
    assert photos.waiting(table, {("a", "has")}, {}) == [["https://a/new"]]
    assert photos.waiting(table, {("a", "has")}, {"https://a/new": None}) == []


def test_an_own_picture_is_kept_and_removed(tmp_path):
    path = tmp_path / "own.json"
    photos.remember_own("s:x|1", "https://x/a.jpg", path)
    assert json.loads(path.read_text()) == {"s:x|1": "https://x/a.jpg"}
    with pytest.raises(ValueError):
        photos.remember_own("s:x|1", "javascript:alert(1)", path)
    photos.remember_own("s:x|1", "", path)
    assert json.loads(path.read_text()) == {}
