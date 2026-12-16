"""Deterministic OHLC event simulator; no broker calls are reachable here."""

import math
import sys
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .analytics import annual_breakdown, summarize
from .capital import CAPITAL_USD
from .data.fx import usd_per_eur
from .domain import Context, History, Position, Signal, instant
from .errors import PublicError
from .extended import OPEN_LIMIT_BPS, VENUES, trade_date
from .features import atr
from .storage import digest, now
from .strategies import definition, load, range_leaders
from .strategies.day_patterns import DAY_PATTERNS
from .strategies.highest_volume_day import HVD_COSTS
from .strategies.opening_ema_trailing import ATR_ID, TRAILING_STRATEGIES, exit_levels
from .strategies.sideways_intraday import ratchet
from .strategies.spy_timing import FILL_FEE, MODEL_FILE, TRAIN_END, break_even

DEFAULT_RISK = {
    "capital": CAPITAL_USD,
    "max_positions": 4,
    "position_fraction": 0.2,
    "risk_fraction": 0.01,
    "spread_bps": 4,
    "slippage_bps": 2,
    "commission": 0,
    "borrow_apr": 0.03,
    "max_drawdown": 0.2,
    "risk_free": 0.0,
    "share_mode": "fractional",
}


def validate(spec, metadata):
    strategy = definition(spec.get("strategy", ""))
    extended = metadata.get("session_mode") == "23_5"
    if extended:
        if (
            spec.get("session_mode") != "23_5"
            or spec.get("venue") != metadata.get("venue")
            or metadata.get("venue") not in VENUES
        ):
            raise PublicError("Select the 23/5 mode and venue for this dataset.")
        if strategy["family"] != "overnight_sip" and strategy["id"] != "buy_hold":
            raise PublicError("Choose a 23/5 strategy or Buy and hold for this dataset.")
    elif strategy["family"] == "overnight_sip" or spec.get("session_mode") == "23_5":
        raise PublicError("This backtest requires a 23/5 SIP dataset.")
    if strategy["family"] == "quote_replay":
        raise PublicError("Fast dollar exits require timestamped quotes. Use scripts/replays/replay_day_quotes.py --strategy fast.")
    if strategy["timeframe"] not in ("any", metadata["timeframe"]):
        raise PublicError(f"{strategy['name']} requires {strategy['timeframe']} data")
    symbols = spec.get("symbols") or metadata["symbols"]
    if (
        not isinstance(symbols, list)
        or not symbols
        or any(s not in metadata["symbols"] for s in symbols)
    ):
        raise PublicError("Select symbols present in the dataset")
    params = {**strategy["defaults"], **spec.get("params", {})}
    if any(k not in strategy["defaults"] for k in params):
        raise PublicError("Unknown strategy parameter")
    for k, v in params.items():
        if k == "target_rule":
            if v not in ("measured", "five_percent", "three_r"):
                raise PublicError("Choose a measured move, 5% or 3R profit target")
        elif k == "weekday":
            if v not in ("all", "friday", "weekdays"):
                raise PublicError("Invalid weekday filter")
        elif k in ("allow_short", "require_box", "require_mobius", "moving_exits", "fixed_target", "confirm_bounce", "require_retest"):
            if not isinstance(v, bool):
                raise PublicError(f"{k} must be true or false")
        else:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise PublicError("Parameters must be finite numbers")
            if k in ("lookback", "ema_length", "hold_bars", "event_days", "min_insiders") and (
                int(v) != v or not 2 <= v <= 500
            ):
                raise PublicError(f"{k} must be an integer from 2 to 500")
            if k == "min_r2" and not 0 <= v <= 1:
                raise PublicError("R² must be between 0 and 1")
            if k == "min_target_cost_multiple" and v < 0:
                raise PublicError("Minimum target-to-cost multiple must be nonnegative")
            if k == "purchase_eur" and v < 0:
                raise PublicError("Purchase amount must be nonnegative")
            if k == "stop_range_fraction" and not 0 < v <= 1:
                raise PublicError("Stop range fraction must be above zero and at most one")
            if (
                k in ("atr_multiple", "target_multiple", "target_cash", "min_value")
                and not 0 < v <= 10000000
            ):
                raise PublicError(f"Invalid {k}")
            if k in ("entry_z", "exit_z") and not -10 <= v <= 10:
                raise PublicError("Z scores must be between -10 and 10")
    timing = strategy["family"] == "spy_timing"
    hvd = strategy["id"] == "highest_volume_day"
    if hvd and (metadata.get("feed") != "sip" or any(s not in metadata.get("hvd", {}) for s in symbols)):
        raise PublicError("Build a Highest Volume Day dataset in Stock backtest with the SIP feed.")
    if timing and symbols != ["SPY"]:
        raise PublicError("The SPY open-to-close models require SPY as the only symbol")
    scenario = HVD_COSTS if hvd else {}
    risk = {**DEFAULT_RISK, **scenario, **({"commission": FILL_FEE} if timing else {}), **spec.get("risk", {})}
    if any(k not in DEFAULT_RISK for k in risk):
        raise PublicError("Unknown risk setting")
    for k, v in risk.items():
        if k == "share_mode":
            if v not in ("whole", "fractional"):
                raise PublicError("Share mode must be whole or fractional")
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise PublicError("Risk settings must be finite numbers")
    if not 100 <= risk["capital"] <= 1e9:
        raise PublicError("Capital must be 100–1 billion")
    if int(risk["max_positions"]) != risk["max_positions"] or not 1 <= risk["max_positions"] <= 100:
        raise PublicError("Invalid position count")
    if (
        not 0 < risk["position_fraction"] <= 1
        or not 0 < risk["risk_fraction"] <= 0.1
        or not 0 < risk["max_drawdown"] <= 1
    ):
        raise PublicError("Invalid allocation, loss or drawdown limit")
    if any(not 0 <= risk[k] <= 1000 for k in ("spread_bps", "slippage_bps", "commission")):
        raise PublicError("Invalid transaction costs")
    if not 0 <= risk["borrow_apr"] <= 1 or not 0 <= risk["risk_free"] <= 0.3:
        raise PublicError("Invalid annual rate")
    start = spec.get("start") or metadata["start"]
    if strategy["id"] == range_leaders.ID:
        if len(set(symbols)) < 3 or risk["max_positions"] < 3:
            raise PublicError("Range leaders requires a multi-stock dataset and at least three positions.")
        if metadata.get("currency", "USD") != "USD":
            raise PublicError("Range leaders requires US stocks priced in USD.")
    end = spec.get("end") or metadata["end"]
    from datetime import date

    if date.fromisoformat(start) > date.fromisoformat(end):
        raise PublicError("Start must precede end")
    if timing and start < "2024-01-01":
        raise PublicError(
            "The frozen SPY models require an evaluation period starting in 2024 or later"
        )
    return {
        "dataset": metadata["id"],
        "strategy": strategy["id"],
        "symbols": sorted(set(symbols)),
        "params": params,
        "risk": risk,
        "start": start,
        "end": end,
        "label": str(spec.get("label", ""))[:120],
        "split": spec.get("split", "exploratory"),
        **({"session_mode": "23_5", "venue": spec["venue"]} if extended else {}),
    }


def backtest(spec, metadata, all_bars, events, progress=lambda value: None, liquidate_end=True):
    spec = validate(spec, metadata)
    extended = spec.get("session_mode") == "23_5"
    risk = spec["risk"]
    capital = risk["capital"]
    bars = {s: all_bars[s] for s in spec["symbols"]}
    if not any(
        spec["start"] <= b.session <= spec["end"] for series in bars.values() for b in series
    ):
        raise PublicError("No bars in selected dates")
    if "residual" in spec["strategy"] and "SPY" not in all_bars:
        raise PublicError("Residual strategy requires SPY in the dataset")
    synthetic = metadata["source"] == "synthetic"
    events = [e for e in events if (e.source == "synthetic") == synthetic]
    symbol_events = {s: [e for e in events if e.symbol == s] for s in bars}
    if definition(spec["strategy"])["family"] in ("insider", "combined") and not any(
        e.available_at and e.code == "P" and e.symbol in bars for e in events
    ):
        raise PublicError(
            "No usable public code P purchases for these symbols. Unknown legacy availability is excluded."
        )
    interval = (
        timedelta(days=1)
        if metadata["timeframe"] == "1Day"
        else timedelta(minutes=int(metadata["timeframe"].replace("Min", "")))
    )

    def endtime(b):
        return (
            instant(b.session_end)
            if metadata["timeframe"] == "1Day"
            else min(instant(b.time) + interval, instant(b.session_end))
        )

    market = {b.session: b.close for b in all_bars.get("SPY", [])}
    params = {s: {**spec["params"], "_market": market} for s in bars}
    monthly = spec["strategy"] == range_leaders.ID
    if monthly:
        ends = range_leaders.month_ends(spec["start"], spec["end"])
        picks = range_leaders.select(bars, ends, min(10, int(risk["max_positions"])))
        for symbol in bars:
            params[symbol]["_picks"] = picks[symbol]
    hvd = spec["strategy"] == "highest_volume_day"
    if hvd:
        for symbol in bars:
            params[symbol]["_hvd"] = metadata["hvd"][symbol]
    evaluate = load(spec["strategy"])
    day_pattern = spec["strategy"] in DAY_PATTERNS
    trailing_ema = spec["strategy"] in TRAILING_STRATEGIES
    sideways_intraday = spec["strategy"] == "sideways_intraday"
    sideways_breakout = spec["strategy"] == "sideways_breakout"
    same_bar_entry = hvd or day_pattern or trailing_ema or sideways_intraday or sideways_breakout
    timing = definition(spec["strategy"])["family"] == "spy_timing"
    schedule = []
    for symbol, series in bars.items():
        for index, b in enumerate(series):
            if spec["start"] <= b.session <= spec["end"]:
                schedule.extend(
                    [(instant(b.time), 1, symbol, index), (endtime(b), 0, symbol, index)]
                )
    schedule.sort()
    cash = capital
    positions = {}
    pending = {}
    prices = {}
    trades = []
    equity_map = {}
    last_trade = {}
    excursions = {}
    peak = capital
    halted = False
    rejected = 0
    entry_cost = sum([risk["spread_bps"] / 2, risk["slippage_bps"]]) / 10000
    overnight = spec["strategy"] in ("overnight", "overnight_weekend", "insider_overnight")
    open_benchmark = spec["strategy"] == "buy_hold" and spec["split"] == "stock_dialog_reference"
    current_time = schedule[0][0]

    def equity():
        accrued = sum(
            p.quantity
            * p.entry
            * risk["borrow_apr"]
            * max(0, (current_time - instant(p.entry_time)).total_seconds())
            / (365 * 86400)
            for p in positions.values()
            if p.side < 0
        )
        return (
            cash
            + sum(p.side * p.quantity * prices.get(s, p.entry) for s, p in positions.items())
            - accrued
        )

    def available():
        # Shorts reserve full initial notional plus proceeds. No portfolio leverage.
        return max(
            0, cash - sum(2 * p.quantity * p.entry for p in positions.values() if p.side < 0)
        )

    def enter(symbol, b, signal, price, timestamp, signal_time):
        nonlocal cash, rejected
        if halted or symbol in positions or len(positions) >= risk["max_positions"]:
            rejected += 1
            return
        if signal.side < 0 and not spec["params"].get("allow_short", False):
            rejected += 1
            return
        fill = price * (1 + signal.side * entry_cost)
        if sideways_breakout:
            width = (signal.target_price - signal.stop_price) / (1 + spec["params"]["stop_range_fraction"])
            ceiling = signal.target_price - width
            if price <= ceiling or fill >= signal.target_price:
                rejected += 1
                return
        if spec["strategy"] in ("sideways_range", "sideways_intraday"):
            width = (signal.target_price - signal.stop_price) / .90
            support = signal.stop_price + .10 * width
            boundary = support + .25 * width
            valid_fill = (boundary < fill < signal.target_price if spec["params"].get("confirm_bounce")
                          else support <= fill <= boundary)
            if not valid_fill:
                rejected += 1
                return
        if day_pattern and fill >= signal.target_price:
            rejected += 1
            return
        if hvd:
            resistance = params[symbol]["_hvd"][b.session]["high"]
            if price < resistance or (signal.target_price is not None and fill >= signal.target_price):
                rejected += 1
                return
        stop = (
            signal.stop_price
            if signal.stop_price is not None
            else fill - signal.side * signal.stop_distance
            if signal.stop_distance
            else None
        )
        target = signal.target_price
        if monthly:
            target = math.ceil((fill + signal.stop_distance) * 100) / 100
        trail_distance = signal.stop_distance if spec["strategy"] == ATR_ID else None
        if trailing_ema:
            stop, target = exit_levels(fill, fill, trail_distance)
            if stop <= 0:
                rejected += 1
                return
        distance = abs(fill - stop) if stop else 0
        if stop and (fill - stop) * signal.side <= 0:
            rejected += 1
            return
        allocation = min(
            max(0, equity()) * risk["position_fraction"],
            max(0, available() - risk["commission"]) / (1 + entry_cost),
        )
        purchase_eur = spec["params"].get("purchase_eur", 0)
        if purchase_eur:
            currency = metadata.get("currency", "USD")
            if currency not in ("EUR", "USD"):
                raise PublicError("Euro purchase sizing requires USD or EUR bars")
            allocation = min(allocation, purchase_eur * (usd_per_eur(b.session) if currency == "USD" else 1))
        qty = min(
            allocation / fill,
            max(0, equity()) * risk["risk_fraction"] / distance if distance else allocation / fill,
        )
        precision = 1 if risk["share_mode"] == "whole" else 1000000
        qty = math.floor(qty * precision) / precision
        if qty <= 0:
            rejected += 1
            return
        multiple = spec["params"].get("min_target_cost_multiple", 0)
        if multiple:
            target_cost = qty * (price + target) * entry_cost + 2 * risk["commission"]
            if qty * (target - price) < multiple * target_cost:
                rejected += 1
                return
        cash -= signal.side * qty * fill + risk["commission"]
        if hvd and spec["params"]["target_rule"] in ("five_percent", "three_r"):
            target = fill * 1.05 if spec["params"]["target_rule"] == "five_percent" else fill + 3 * distance
        if signal.exit_mode == "cash_target":
            target = (
                fill + (float(spec["params"]["target_cash"]) + 2 * risk["commission"]) / qty
            ) / (1 - entry_cost)
        positions[symbol] = Position(
            symbol,
            signal.side,
            qty,
            fill,
            timestamp,
            risk["commission"],
            signal.reason,
            signal_time,
            stop,
            target,
            signal.exit_mode,
            signal.max_bars,
            peak=fill,
            trough=fill,
            trail_distance=trail_distance,
        )
        excursions[symbol] = {"mae": 0.0, "mfe": 0.0, "first_negative": None, "recovered_at": None}
        last_trade[symbol] = b.session

    def close(symbol, price, timestamp, reason):
        nonlocal cash
        p = positions.pop(symbol)
        ex = excursions.pop(symbol)
        fill = price * (1 - p.side * entry_cost)
        if monthly and reason == "Profit target":
            fill = max(p.target, fill)
        hours = max(0, (instant(timestamp) - instant(p.entry_time)).total_seconds() / 3600)
        borrow = p.quantity * p.entry * risk["borrow_apr"] * hours / (24 * 365) if p.side < 0 else 0
        cash += p.side * p.quantity * fill - risk["commission"] - borrow
        gross = p.side * p.quantity * (price - p.entry / (1 + p.side * entry_cost))
        net = p.side * p.quantity * (fill - p.entry) - p.entry_fee - risk["commission"] - borrow
        trades.append(
            {
                "symbol": symbol,
                "side": "long" if p.side > 0 else "short",
                "quantity": p.quantity,
                "signal_time": p.signal_time,
                "entry_time": p.entry_time,
                "exit_time": timestamp,
                **(
                    {
                        "entry_trade_date": trade_date(instant(p.entry_time)).isoformat(),
                        "exit_trade_date": trade_date(instant(timestamp)).isoformat(),
                    }
                    if extended
                    else {}
                ),
                "entry_price": p.entry,
                "exit_price": fill,
                "entry_reason": p.entry_reason,
                "exit_reason": reason,
                "gross_pnl": gross,
                "net_pnl": net,
                "total_cost": gross - net,
                "hold_hours": hours,
                "mae": ex["mae"],
                "mfe": ex["mfe"],
                "was_negative": ex["first_negative"] is not None,
                "recovery_hours": (
                    instant(ex["recovered_at"]) - instant(ex["first_negative"])
                ).total_seconds()
                / 3600
                if ex["recovered_at"]
                else None,
            }
        )

    for number, (timestamp, phase, symbol, index) in enumerate(schedule):
        current_time = timestamp
        b = bars[symbol][index]
        stamp = timestamp.isoformat()
        if phase == 1:
            if timing and not halted and index:
                # Size the signal with the account still flat and only prior sessions visible.
                budget = min(
                    cash * risk["position_fraction"], (cash - risk["commission"]) / (1 + entry_cost)
                )
                if budget > 0:
                    prior_close = bars[symbol][index - 1].session_end
                    ctx = Context(
                        History(bars[symbol], index),
                        index - 1,
                        [],
                        {"_break_even": break_even(budget, entry_cost, risk["commission"])},
                        decision_time=prior_close,
                    )
                    signal = evaluate(ctx)
                    if signal:
                        pending[symbol] = signal, prior_close
            prices[symbol] = b.open
            if open_benchmark and symbol not in last_trade:
                enter(symbol, b, Signal(1, "Buy at first session open", exit_mode="hold"), b.open, stamp, stamp)
            p = positions.get(symbol)
            if same_bar_entry and p and b.session != last_trade[symbol]:
                close(symbol, b.open, stamp, "First available open after missed session exit")
                p = None
            if (
                p
                and p.exit_mode == "overnight"
                and b.session
                != instant(p.entry_time).astimezone(ZoneInfo("America/New_York")).date().isoformat()
            ):
                close(symbol, b.open, stamp, "Next session open")
            if symbol in pending:
                signal, signal_stamp = pending.pop(symbol)
                if extended:
                    prior = bars[symbol][index - 1]
                    direction = signal.side or -positions[symbol].side
                    paid = b.open * (1 + direction * entry_cost)
                    limit = prior.close * (1 + direction * OPEN_LIMIT_BPS / 10000)
                    if (
                        instant(signal_stamp) != timestamp
                        or timestamp >= instant(prior.session_end)
                        or (paid - limit) * direction > 0
                    ):
                        rejected += int(signal.side != 0)
                        continue
                if signal.side == 0:
                    if symbol in positions:
                        close(symbol, b.open, stamp, signal.reason)
                elif not same_bar_entry or instant(signal_stamp) == timestamp:
                    enter(symbol, b, signal, b.open, stamp, signal_stamp)
                else:
                    rejected += 1
        else:
            prices[symbol] = b.close
            p = positions.get(symbol)
            if p:
                p.bars_held += 1
                ex = excursions[symbol]
                worst = p.side * p.quantity * ((b.low if p.side > 0 else b.high) - p.entry)
                best = p.side * p.quantity * ((b.high if p.side > 0 else b.low) - p.entry)
                ex["mae"] = min(ex["mae"], worst)
                ex["mfe"] = max(ex["mfe"], best)
                if worst < 0 and not ex["first_negative"]:
                    ex["first_negative"] = stamp
                if trailing_ema:
                    p.peak = max(p.peak, b.open)
                    p.stop, _ = exit_levels(p.entry, p.peak, p.trail_distance)
                    raised_stop, _ = exit_levels(p.entry, max(p.peak, b.high), p.trail_distance)
                stop_hit = p.stop is not None and (
                    b.low <= p.stop if p.side > 0 else b.high >= p.stop
                )
                target_hit = p.target is not None and (
                    b.high >= p.target if p.side > 0 else b.low <= p.target
                )
                if monthly:
                    target_hit = b.high > p.target
                # A close after an intrabar stop/target cannot establish recovery while held.
                if (
                    not stop_hit
                    and not target_hit
                    and ex["first_negative"]
                    and not ex["recovered_at"]
                    and p.side * (b.close - p.entry) >= 0
                ):
                    ex["recovered_at"] = stamp
                if monthly and b.open > p.target:
                    close(symbol, b.open, b.time, "Profit target")
                elif (trailing_ema or sideways_intraday or sideways_breakout) and b.open >= p.target:
                    close(symbol, b.open, b.time, "Profit target at open")
                elif stop_hit:
                    price = min(b.open, p.stop) if p.side > 0 else max(b.open, p.stop)
                    close(
                        symbol,
                        price,
                        instant(b.time).isoformat() if (b.open - p.stop) * p.side < 0 else stamp,
                        "Stop (adverse first if ambiguous)" if target_hit else "Protective stop",
                    )
                elif target_hit:
                    price = max(b.open, p.target) if p.side > 0 else min(b.open, p.target)
                    close(symbol, price, stamp, "Profit target")
                elif trailing_ema and b.close <= raised_stop:
                    # The high preceded the close. The rebound and subsequent stop are observable.
                    close(symbol, raised_stop, stamp, "Raised trailing stop")
                elif monthly and b.session in ends:
                    close(symbol, b.close, stamp, "Scheduled month-end exit")
                elif p.exit_mode in ("session", "trail_session") and timestamp >= instant(
                    b.session_end
                ) - timedelta(minutes=5):
                    close(symbol, b.close, stamp, "Scheduled session exit")
                elif p.max_bars and p.bars_held >= p.max_bars:
                    pending[symbol] = (Signal(0, "Maximum holding bars"), stamp)
                if symbol in positions and sideways_intraday and spec["params"]["moving_exits"]:
                    ratchet(p, b.close, move_target=not spec["params"]["fixed_target"])
                elif symbol in positions and trailing_ema:
                    p.peak = max(p.peak, b.high)
                    p.stop = raised_stop
                elif symbol in positions and p.exit_mode.startswith("trail"):
                    distance = (
                        atr(bars[symbol][max(0, index - 15) : index + 1]) or b.close * 0.02
                    ) * float(spec["params"].get("atr_multiple", 3))
                    p.peak = max(p.peak, b.high)
                    p.trough = min(p.trough, b.low)
                    new = p.peak - distance if p.side > 0 else p.trough + distance
                    p.stop = (
                        max(p.stop, new)
                        if p.side > 0 and p.stop is not None
                        else min(p.stop, new)
                        if p.side < 0 and p.stop is not None
                        else new
                    )
            current = equity()
            peak = max(peak, current)
            if peak and 1 - current / peak >= risk["max_drawdown"]:
                halted = True
            ctx = Context(
                History(bars[symbol], index + 1),
                index,
                symbol_events[symbol],
                params[symbol],
                positions.get(symbol),
                stamp,
            )
            if overnight:
                # Eligibility uses only information available five minutes before scheduled close.
                ctx.decision_time = (timestamp - timedelta(minutes=5)).isoformat()
                signal = evaluate(ctx)
                if signal and not halted:
                    enter(symbol, b, signal, b.close, stamp, ctx.decision_time)
            elif not timing and not open_benchmark and symbol not in pending:
                signal = evaluate(ctx)
                intraday_once = day_pattern or trailing_ema or sideways_breakout or spec["strategy"] in (
                    "opening_ema",
                    "opening_range",
                    "insider_opening",
                    "highest_volume_day",
                )
                if signal and (
                    signal.side == 0
                    or not halted
                    and (not intraday_once or last_trade.get(symbol) != b.session)
                ):
                    pending[symbol] = (signal, stamp)
            equity_map[b.session] = {
                "session": b.session,
                "equity": equity(),
                "positions": len(positions),
                "cash": cash,
                "exposure": {s: p.quantity * prices.get(s, p.entry) for s, p in positions.items()},
            }
        if number % 1000 == 0:
            progress(number / len(schedule))
    # Explicit terminal liquidation, flagged in each trade; never silently drop losers.
    for symbol in list(positions) if liquidate_end else []:
        last = next(b for b in reversed(bars[symbol]) if spec["start"] <= b.session <= spec["end"])
        if same_bar_entry and endtime(last) < instant(last.session_end) - timedelta(minutes=5):
            continue  # Truncated or halted session: retain the position at its last observed mark.
        close(symbol, last.close, endtime(last).isoformat(), "End of test liquidation")
    equity_points = [equity_map[k] for k in sorted(equity_map)]
    if equity_points:
        equity_points[-1].update(
            equity=equity(),
            cash=cash,
            positions=len(positions),
            exposure={s: p.quantity * prices.get(s, p.entry) for s, p in positions.items()},
        )
    benchmark = []
    for b in all_bars.get("SPY", []):
        if spec["start"] <= b.session <= spec["end"]:
            benchmark.append({"session": b.session, "close": b.close})
    benchmark = list({p["session"]: p for p in benchmark}.values())
    warnings = list(metadata.get("quality", [])) + [
        "OHLC fills are estimates. Stops precede targets when both touch; no queue, auction, latency or volume-fill model.",
        ("Execution uses raw prices. Historical screening volumes use the decision day's share basis."
         if hvd else "Dividends are not reinvested unless already included by your dataset. Results are before tax."),
        "Selected-symbol universe; no automatic historical membership or delisted-security coverage.",
        "Drawdown circuit breaker blocks new entries; gaps and open positions can exceed the limit.",
    ]
    if spec["strategy"] == ATR_ID:
        warnings.append("This bar replay models the ATR signal and exits. The paper worker also checks the entry bid/ask spread. Use the historical quote replay to measure that filter.")
    if overnight:
        warnings.append(
            "Daily official-close fills are idealized scheduled-auction proxies. Actual auction eligibility and costs need intraday/quote validation."
        )
    if timing:
        warnings.append(
            f"SPY model fitted through {TRAIN_END} on consolidated daily bars; scores use 21 prior sessions on the selected feed. Daily open and close fills are proxies."
        )
    if spec["params"].get("allow_short"):
        warnings.append(
            "Short availability is assumed, with fixed borrow APR; locate/recall restrictions are not simulated."
        )
    warnings.append(
        "MAE/MFE are full-bar excursion bounds, not ordered tick paths; exit-bar extremes may occur after a simulated exit. Recovery uses completed-bar marks while held."
    )
    warnings.append(
        "Sample-dependent historical alpha and Sharpe are descriptive; hundreds of trials require multiple-testing controls."
    )
    strategy_files = list(Path(__file__).parent.glob("*.py")) + list(
        (Path(__file__).parent / "strategies").glob("*.py")
    )
    code_hash = digest({p.name: p.read_text(encoding="utf8") for p in strategy_files})
    if timing:
        import hashlib

        code_hash = digest([code_hash, hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest()])
    metrics = summarize(equity_points, trades, capital, benchmark, risk["risk_free"])
    metrics.update(rejected_entries=rejected, drawdown_halt=halted)
    return {
        "spec": spec,
        "metrics": metrics,
        "equity": equity_points,
        "trades": trades,
        "benchmark": benchmark,
        "warnings": warnings,
        "open_positions": [asdict(p) for p in positions.values()],
        "annual": annual_breakdown(equity_points, trades, capital),
        "manifest": {
            "created": now(),
            "engine": "ohlc-event-v1",
            "code_hash": code_hash,
            "python": sys.version.split()[0],
            "dataset": metadata,
            "spec": spec,
            "events_hash": digest([asdict(e) for e in events]),
            "public_events": sum(bool(e.available_at) for e in events),
            "execution": "signals after completed bars; next open; explicit scheduled close exceptions",
            "warnings": warnings,
        },
    }
