import numpy as np
import pandas as pd
import pytest

from src import align
from src.config import load_set
from src.hypotheses import target_outcomes
from src.usd import CONTRACT_SIZE, usd_position


def fx_cot(net_by_ccy: dict, dates):
    rows = []
    for ccy in CONTRACT_SIZE:
        for d in dates:
            rows.append(dict(market=ccy, report_date=d, lf_long=net_by_ccy.get(ccy, 0), lf_short=0, am_long=0, am_short=0))
    return pd.DataFrame(rows)


def fx_prices(days):
    return pd.DataFrame({c: np.linspace(1.0, 2.0, len(days)) for c in CONTRACT_SIZE}, index=days)


def test_usd_position_sign_and_size():
    days = pd.bdate_range("2020-01-01", "2020-06-30")
    d = pd.Timestamp("2020-03-10")  # un mardi
    px = fx_prices(days)
    usd = usd_position(fx_cot({"6e": 10}, [d]), px, "lf")
    expected = -(10 * 125_000 * px.loc[d, "6e"])  # long EUR = short dollar
    assert usd.iloc[0] == pytest.approx(expected) and usd.iloc[0] < 0


def test_usd_position_uses_last_close_on_or_before_report_date_only():
    days = pd.bdate_range("2020-01-01", "2020-06-30")
    d = pd.Timestamp("2020-03-10")
    px = fx_prices(days)
    base = usd_position(fx_cot({"6e": 10, "6j": -5}, [d]), px, "lf").iloc[0]
    px2 = px.copy(); px2[px2.index > d] *= 10  # on bouleverse tous les cours futurs
    assert usd_position(fx_cot({"6e": 10, "6j": -5}, [d]), px2, "lf").iloc[0] == pytest.approx(base)


def test_usd_position_weekend_report_date_takes_previous_close():
    days = pd.bdate_range("2020-01-01", "2020-06-30")
    px = fx_prices(days)
    sat = pd.Timestamp("2020-03-14")
    usd = usd_position(fx_cot({"6c": 4}, [sat]), px, "lf").iloc[0]
    assert usd == pytest.approx(-(4 * 100_000 * px.loc[pd.Timestamp("2020-03-13"), "6c"]))


def test_forward_drawdown_known_path():
    days = pd.bdate_range("2020-01-01", "2020-12-31")
    close = pd.Series(100.0, index=days)
    e = days[10]; i = 10
    close.iloc[i + 5] = 120.0   # plus haut
    close.iloc[i + 12] = 90.0   # creux : 90/120 - 1 = -25 %
    out = align.forward_returns(close, pd.Series([e], index=[0]), with_dd=True)
    assert out["dd_4w"].iloc[0] == pytest.approx(-0.25)  # 4 sem. = 20 séances : inclut le creux
    assert out["ret_4w"].iloc[0] == pytest.approx(close.iloc[close.index.searchsorted(e + pd.Timedelta(weeks=4))] / 100 - 1)


def test_target_outcomes_entry_strictly_after_publication_on_target_calendar():
    days = pd.bdate_range("2009-06-01", "2022-12-31")
    close = pd.Series(np.linspace(100, 200, len(days)), index=days)
    rd = pd.Series(pd.date_range("2012-01-03", periods=60, freq="7D"))
    o = target_outcomes(rd, close)
    assert (o["entry_date"] > o["pub_date"]).all() and (o["pub_date"] > o["report_date"]).all()


def test_financial_config_loads_and_has_expected_markets():
    ms = load_set("financials")
    assert set(ms.backtest_markets) == {"es", "nq", "dx", "zn", "6e", "6j"}
    assert set(ms.tested_groups) == {"lf", "am"} and "dl" in ms.groups
    assert set(CONTRACT_SIZE) <= set(ms.markets)
