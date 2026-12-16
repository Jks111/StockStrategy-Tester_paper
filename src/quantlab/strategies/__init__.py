"""Each module owns a strategy; the registry supplies discovery and defaults."""

from functools import partial
from importlib import import_module

from . import fast_dollar_exit, intraday_reclaim, overnight_sip
from .day_patterns import DAY_PATTERNS, evaluate_pattern
from .insiders import NAMES as INSIDER_NAMES
from .opening_ema_trailing import ATR_ID, TRAILING_STRATEGIES, evaluate_atr
from .opening_ema_trailing import ID as TRAILING_EMA
from .weekly_peers import NAMES as WEEKLY_NAMES

BAR_DAY_STRATEGIES = (*DAY_PATTERNS, *TRAILING_STRATEGIES)
OPTIONAL_DAY_STRATEGIES = (*BAR_DAY_STRATEGIES, fast_dollar_exit.ID)

DEFINITIONS = [
    (
        "buy_hold",
        "Buy and hold",
        "baseline",
        "any",
        {},
        "Next-open allocation within position limits; unused capital stays in cash. Configure full allocation for a single-symbol benchmark.",
    ),
    (
        "spy_open_close_linear",
        "SPY open-to-close · Linear regression",
        "spy_timing",
        "1Day",
        {},
        "Frozen 2017–2023 SPY model. Buy the next open when the forecast clears costs and sell at the session close. Test from 2024 with 21 prior daily bars.",
    ),
    (
        "spy_open_close_forest",
        "SPY open-to-close · Random forest",
        "spy_timing",
        "1Day",
        {},
        "Frozen 2017–2023 SPY forest. Buy the next open when the forecast clears costs and sell at the session close. Test from 2024 with 21 prior daily bars.",
    ),
    (
        "opening_ema",
        "Opening candle · EMA 12",
        "intraday",
        "5Min",
        {"ema_length": 12, "atr_multiple": 2.0, "allow_short": False},
        "First 09:30–09:35 candle versus EMA; ATR trail and EMA momentum exit.",
    ),
    (
        "highest_volume_day",
        "Highest Volume Day · Small-cap breakout",
        "breakout",
        "5Min",
        {"require_box": True, "target_rule": "measured"},
        "Premarket SIP volume ≥1M shares and ≥90% of the prior 252-session record, U.S. common equity under $3B. Buy a confirmed regular-session breakout. Turn off the consolidation filter for the matched baseline.",
    ),
    (
        "opening_range",
        "Opening range breakout",
        "intraday",
        "5Min",
        {"atr_multiple": 0.25, "target_multiple": 2.0, "allow_short": False},
        "09:30–09:45 range; one breakout per day before 15:00, exit by 15:55.",
    ),
    (
        "regression_trend",
        "Regression trend",
        "trend",
        "1Day",
        {"lookback": 40, "min_r2": 0.6, "atr_multiple": 3.0, "hold_bars": 60},
        "Positive log-price slope and stable fit; exit on slope loss or ATR trail.",
    ),
    (
        "mean_reversion",
        "Price mean reversion",
        "reversion",
        "1Day",
        {"lookback": 20, "entry_z": -2.0, "exit_z": 0.0, "hold_bars": 10, "atr_multiple": 2.0},
        "Buy below rolling mean; exit on recovery or a time/volatility limit.",
    ),
    (
        "residual_reversion",
        "Market residual reversion",
        "reversion",
        "1Day",
        {"lookback": 60, "entry_z": -2.0, "hold_bars": 10, "atr_multiple": 2.0},
        "Rolling stock/market return regression; trade cumulative residual deviation. Research prototype.",
    ),
    (
        "overnight",
        "Close to next open",
        "overnight",
        "1Day",
        {"weekday": "all"},
        "Calendar-only eligibility; idealized official-close fill, next session open exit.",
    ),
    (
        "overnight_weekend",
        "Weekend close to open",
        "overnight",
        "1Day",
        {"weekday": "friday"},
        "Friday close to next trading session open; compare per trade and calendar-day risk.",
    ),
    (
        "insider_purchase",
        "Public insider purchase",
        "insider",
        "1Day",
        {"event_days": 10, "hold_bars": 20, "min_value": 10000, "atr_multiple": 3.0},
        "Non-amended code P filing known before decision; market entry, never insider price.",
    ),
    (
        "insider_cluster",
        "Cluster insider purchases",
        "insider",
        "1Day",
        {
            "event_days": 14,
            "min_insiders": 2,
            "hold_bars": 20,
            "min_value": 10000,
            "atr_multiple": 3.0,
        },
        "Distinct disclosed buyers in a trailing window.",
    ),
    (
        "insider_overnight",
        "Insider + overnight · V2",
        "combined",
        "1Day",
        {"event_days": 10, "min_value": 10000, "weekday": "all"},
        "Recent public purchase plus calendar close-to-open; filing cutoff five minutes before close.",
    ),
    (
        "insider_trend",
        "Insider + regression · V2",
        "combined",
        "1Day",
        {
            "event_days": 14,
            "min_value": 10000,
            "lookback": 40,
            "min_r2": 0.5,
            "hold_bars": 30,
            "atr_multiple": 3.0,
        },
        "Public purchase and positive regression trend.",
    ),
    (
        "insider_pullback",
        "Insider + pullback · V2",
        "combined",
        "1Day",
        {
            "event_days": 20,
            "min_value": 10000,
            "lookback": 20,
            "entry_z": -1.0,
            "exit_z": 0.0,
            "hold_bars": 10,
            "atr_multiple": 2.0,
        },
        "Public purchase and price mean-reversion entry.",
    ),
    (
        "insider_opening",
        "Insider + opening EMA · V2",
        "combined",
        "5Min",
        {
            "event_days": 10,
            "min_value": 10000,
            "ema_length": 12,
            "atr_multiple": 2.0,
            "allow_short": False,
        },
        "A public purchase gates the opening EMA signal. Simulated shorts are optional and off by default.",
    ),
    (
        "profit_target",
        "Fixed cash profit target",
        "experiment",
        "1Day",
        {"target_cash": 5.0, "hold_bars": 60, "atr_multiple": 3.0},
        "Net cash target after modelled order costs, in dataset currency, with loss and time limits. No guarantee of reaching €5.",
    ),
    *(
        (key, name, "intraday", "5Min", {}, description)
        for key, (name, description) in DAY_PATTERNS.items()
    ),
    (
        TRAILING_EMA,
        "Opening EMA · 2% trailing distance, 5% target",
        "intraday",
        "5Min",
        {"ema_length": 12},
        "Buy an opening close above the EMA. Trail by 2% of the entry fill price from the highest observed price and take profit at 5% above entry.",
    ),
    (
        ATR_ID,
        "Opening EMA · volatility-scaled trail",
        "intraday",
        "5Min",
        {"ema_length": 12},
        "Set the trail to twice the five-minute ATR(14) at entry and the target to 2.5 times that distance above the fill. Position size respects the strategy's dollar risk budget.",
    ),
    ("sideways_intraday", "Intraday sideways range · Moving exits", "reversion", "5Min",
     {"moving_exits": True, "fixed_target": False, "confirm_bounce": False, "min_target_cost_multiple": 0}, "Repeated one-hour range. Optionally require a bounce above the lower quarter or keep the profit target fixed while the stop rises."),
    ("sideways_breakout", "Sideways range · Volume breakout", "intraday", "5Min",
     {"min_target_cost_multiple": 3, "require_retest": False, "stop_range_fraction": .25, "purchase_eur": 100}, "Buy a volume-confirmed breakout above an hourly range, optionally after a retest. One entry per stock per session."),
    ("range_leaders", "Range leaders · Monthly basket", "momentum", "1Day",
     {"purchase_eur": 100}, "Rank prior winners after a sideways month. Select 3–10 stocks up to the position cap. Use a shared US daily dataset with six months of history. Exit one range width away or at month-end."),
    ("sideways_range", "Sideways range · Buy near support", "reversion", "1Day",
     {"hold_bars": 10, "require_mobius": False}, "Buy the next open near support in a liquid, repeatedly visited 20-session range. Optionally require all ten CHOP readings above 61.8."),
    *overnight_sip.DEFINITIONS,
]


def catalog():
    return [
        {"id": i, "name": n, "family": f, "timeframe": t, "defaults": p, "description": d}
        for i, n, f, t, p, d in DEFINITIONS
    ]


def definition(strategy_id):
    if strategy_id in INSIDER_NAMES:
        return {"id": strategy_id, "name": INSIDER_NAMES[strategy_id], "family": "insider",
                "timeframe": "1Day", "defaults": {"hold_bars": 10}}
    if strategy_id in WEEKLY_NAMES:
        return {"id": strategy_id, "name": WEEKLY_NAMES[strategy_id], "family": "weekly",
                "timeframe": "1Day", "defaults": {"purchase_eur": 100}}
    if strategy_id == intraday_reclaim.ID:
        return intraday_reclaim.DESCRIPTION
    if strategy_id == fast_dollar_exit.ID:
        return fast_dollar_exit.DESCRIPTION
    for row in catalog():
        if row["id"] == strategy_id:
            return row
    raise ValueError("Unknown strategy")


def load(strategy_id):
    if strategy_id == ATR_ID:
        return evaluate_atr
    if strategy_id in DAY_PATTERNS:
        return partial(evaluate_pattern, strategy_id)
    if definition(strategy_id)["family"] == "overnight_sip":
        return partial(overnight_sip.evaluate, strategy_id)
    return import_module(f"quantlab.strategies.{strategy_id}").evaluate
