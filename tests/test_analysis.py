import numpy as np
import pandas as pd
import pytest

pytest.importorskip("statsmodels")
from pipeline import analysis  # noqa: E402

WEEKS = pd.date_range("2026-01-01", periods=30, freq="7D")


def test_alerts_flag_only_the_jump():
    price = pd.Series(100 + np.arange(30) % 2, index=WEEKS, dtype=float)
    price.iloc[20:] += 50
    found = analysis.alerts(pd.DataFrame({"sugar": price}))
    assert list(found.date) == [WEEKS[20].date()]


def test_a_link_from_one_extreme_step_does_not_hold():
    random = np.random.default_rng(1)
    changes = pd.DataFrame({"sugar": random.normal(size=60)})
    drivers = pd.DataFrame({"diesel": random.normal(size=60)})
    changes.iloc[10], drivers.iloc[10] = 30.0, 30.0
    row = analysis.lagged_correlations(changes, drivers, range(1)).iloc[0]
    assert row.r > 0.8 and not row.holds


def test_a_delayed_link_is_found_at_its_lag():
    random = np.random.default_rng(2)
    diesel = pd.Series(random.normal(size=80))
    changes = pd.DataFrame({"sugar": diesel.shift(1) + random.normal(scale=0.2, size=80)})
    out = analysis.lagged_correlations(changes, pd.DataFrame({"diesel": diesel}), range(3))
    assert list(out[out.holds].lag) == [1]
