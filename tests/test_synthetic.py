import base64

import pandas as pd

from pipeline import recent, synthetic


def test_history_ends_at_the_real_price_and_is_repeatable():
    a = synthetic.history(250.0, "shop|1", "2026-12-08")
    assert a.iloc[-1] == 250.0 and len(a) == synthetic.DAYS and a.index[-1] == pd.Timestamp("2026-12-08")
    assert a.equals(synthetic.history(250.0, "shop|1", "2026-12-08"))
    assert not a.equals(synthetic.history(250.0, "shop|2", "2026-12-08"))
    assert (a > 0).all()


def test_picture_is_a_labelled_drawing():
    address = synthetic.picture("Olper's <Milk> 1L", "Dairy & breakfast", "Olper's <Co>")
    drawing = base64.b64decode(address.split(",", 1)[1]).decode("utf-8")
    assert "illustration" in drawing and "<Co>" not in drawing


def test_rates_are_turned_into_rupees_per_unit():
    out = recent.rupees({"usd": {"pkr": 280.0, "usd": 1, "eur": 0.8, "gbp": 0.5, "sar": 4, "aed": 4, "cny": 7}})
    assert (out["USD"], out["EUR"], out["GBP"]) == (280.0, 350.0, 560.0)
