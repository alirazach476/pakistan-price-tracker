from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("streamlit")
pytestmark = pytest.mark.skipif(not (ROOT / "data/warehouse/prices.duckdb").exists(),
                                reason="needs the built warehouse")
PAGES = ["overview", "food", "grocery", "products", "cities", "inflation", "fuel", "currency", "history", "insights",
         "sources", "monitoring", "construction", "agents", "product"]


def page(name: str, **state):
    """One page on its own, with filters already chosen."""
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string(f"""
import sys
for folder in ({str(ROOT)!r}, {str(ROOT / "app")!r}):
    if folder not in sys.path:
        sys.path.insert(0, folder)
from dashboard import shell
shell.run(only={name!r})
""", default_timeout=120)
    for key, value in state.items():
        app.session_state[key] = value
    return app.run()


def problems(app) -> list:
    return [e.message for e in app.exception]


def test_whole_app_starts():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=120).run()
    assert not problems(app)


@pytest.mark.parametrize("name", PAGES)
@pytest.mark.parametrize("state", [
    {},
    {"city": "Lahore"},
    {"city": "Khuzdar", "period": "Last 4 weeks"},  # no long history there, and little of anything
    {"category": ["Fuel"]},  # leaves the food pages with nothing
    {"province": "Sindh", "item": ["sugar"], "period": "Last 5 years"},
    {"q": "no such product anywhere"},
], ids=["plain", "city", "short", "fuel only", "narrow", "no products"])
def test_every_page_survives_filters(name, state):
    assert not problems(page(name, **state))


def test_a_city_basket_is_the_same_on_every_page():
    import sys

    sys.path.insert(0, str(ROOT / "app"))
    from dashboard import filters

    def chosen(city):
        return filters.Filters("", city, filters.ALL_PROVINCES, None, None, filters.PERIODS[0], [], [], [], [], [], None, None)

    everywhere, karachi = chosen(filters.ALL_CITIES).basket(), chosen("Karachi").basket()
    assert list(karachi) == ["Karachi"]
    assert (karachi.Karachi == everywhere.Karachi).all()


def test_public_mode_hides_shop_prices(monkeypatch):
    import sys

    sys.path.insert(0, str(ROOT / "app"))
    from dashboard import data

    monkeypatch.setattr(data, "PUBLIC", True)
    assert data.products().empty and data.matches().empty
    assert set(data.records().source) <= set(data.SOURCES)
    for name in ("overview", "grocery", "products", "sources", "monitoring"):
        assert not problems(page(name))
