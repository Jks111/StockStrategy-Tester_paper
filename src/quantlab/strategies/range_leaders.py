"""Monthly cross-sectional momentum after a sideways month."""

from collections import defaultdict
from itertools import groupby

from ..calendars import sessions
from ..domain import Signal

ID = "range_leaders"
WATCHLIST = tuple("""
AAPL ABBV ABT ADBE ADI AEP AFL AIG ALL AMAT AMD AMGN AMT AMZN AVGO
AXP BA BAC BDX BLK BMY C CAG CAT CB CHD CI CL CMCSA CMG
COP COST CPB CRM CSCO CSX CVS CVX D DE DELL DIS DOW DRI DUK
ED EMR EOG EQIX ES ETN ETR EXC F FDX GD GE GILD GIS GM
GOOGL GS HD HON HPQ HRL HSY HUM IBM INTC IP ITW JNJ JPM KDP
KLAC KMB KMI KO KR LLY LMT LOW LRCX LYB MA MCD MDLZ MDT MET
META MMM MPC MRK MS MSFT MU NEM NKE NOC NSC NUE NVDA O OKE
ORCL OXY PEG PEP PFE PG PGR PLD PNC PPL PRU PSX QCOM ROST RSG
RTX SBUX SCHW SJM SLB SO SPG T TFC TGT TJX TMUS TRV TXN UNH
UNP UPS USB V VLO VZ WEC WFC WM WMB WMT XEL XOM YUM ZTS
""".split())


def rank(history):
    """Use only the 127 daily closes ending on the decision date."""
    earlier = history[-127]
    reference = history[-22]
    momentum = reference.close / earlier.close - 1
    recent = history[-21:]
    low = min(b.low for b in recent)
    high = max(b.high for b in recent)
    width = high - low
    path = sum(abs(b.close - a.close) for a, b in zip(recent, recent[1:]))
    if momentum <= 0 or not .03 <= width / low <= .15:
        return None
    if not path or abs(recent[-1].close - reference.close) > .25 * path:
        return None
    if recent[-1].close <= sum(b.close for b in history[-100:]) / 100:
        return None
    if sum(b.close * b.volume for b in recent) / 21 < 10_000_000:
        return None
    return momentum, width


def month_ends(start, end):
    calendar = sessions("XNYS", start[:4] + "-01-01", end[:4] + "-12-31")
    return {max(days) for _, days in groupby(sorted(calendar), key=lambda day: day[:7])}


def select(bars, ends, capacity):
    candidates = defaultdict(list)
    for symbol, series in bars.items():
        for i, bar in enumerate(series):
            if bar.session in ends and i >= 126:
                score = rank(series[i-126:i+1])
                if score:
                    momentum, width = score
                    candidates[bar.session].append((-momentum, symbol, width))
    picks = defaultdict(dict)
    for day, group in candidates.items():
        if len(group) >= 3:
            for _, symbol, width in sorted(group)[:capacity]:
                picks[symbol][day] = width
    return picks


def evaluate(ctx):
    width = ctx.params["_picks"].get(ctx.bar.session)
    if width and not ctx.position:
        return Signal(1, "Monthly leader after consolidation", stop_distance=width,
                      exit_mode="month_end")
