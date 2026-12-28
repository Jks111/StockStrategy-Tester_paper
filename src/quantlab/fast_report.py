"""Local paper comparison for a desktop dashboard that is already running."""

from html import escape

from .weekly_watch import write


def usd(cents):
    return f"${cents / 100:,.2f}" if cents is not None else "—"


def render(folder, result):
    r = result
    phase = {
        "backfill": "Historical replay",
        "audited": "Audited replay",
        "live": "Live samples · provisional",
        "provisional": "Waiting for consolidated quotes",
    }[r["phase"]]
    sections = []
    for title, key in [
        ("Paper worker", "paper"),
        ("20s replay", "control"),
        ("5s replay" if r["control"] else "5s provisional", "fast"),
        ("5s observed timing", "recorded"),
        ("5s with execution delays", "adjusted"),
    ]:
        book = r.get(key)
        if book is None:
            continue
        percent = 100 * book["spent"] / r["available"] if r["available"] else 0
        sections.append(f"""<article><label>{title}</label><b>{book["fills"]} / {r["planned"]}</b>
            {usd(book["spent"])} invested <meter value="{percent}" max="100"></meter>
            <small>{percent:.1f}% of entry budget · Marked net {usd(book["net"])}</small></article>""")
    timing = ""
    if "latency" in r:
        info = r["latency"]
        timing = f"""<p><strong>Execution sensitivity</strong> · First recorded check {info['start']}s after 09:31.
        Median check to submission {info['delay']}s and submission to first broker update {info['confirmation']}s.
        The delayed scenario uses {info['matched']} matched paper outcomes including {info['unfilled']} unfilled.
        Other fills use quotes. This is a retrospective estimate.</p>"""
    rows = []
    for row in sorted(r["rows"], key=lambda x: (-x["simulated"], x["symbol"])):
        t = row["decision"]
        stamp = f"09:{30 + int(t // 60):02d}:{int(t % 60):02d}" if t is not None else "—"
        label = {
            "band": "Outside opening band",
            "quote": "No fresh quote",
            "missing": "Missing opening bar",
            "cutoff": "Expired",
            "filled": "Filled",
            "budget": "Insufficient room",
            "submitted": "Reserved",
            "ineligible": "Ineligible asset",
            "unverified": "Skipped · eligibility unverified",
            "held": "Held or blocked",
        }.get(row["status"], row["status"])
        data = [
            row["symbol"],
            row["arm"].removeprefix("weekly_").title(),
            usd(row["paper"]),
            usd(row["simulated"]),
            usd(row.get("adjusted")),
            row.get("source","—"),
            stamp,
            label,
        ]
        rows.append("<tr>" + "".join("<td>" + escape(str(v)) + "</td>" for v in data) + "</tr>")
    links = "".join(
        f'<a href="{p.name}">{p.stem}</a>'
        for p in sorted(folder.glob("????-??-??.html"), reverse=True)
        if p.stem != r["day"] and p.stem.replace("-", "").isdigit()
    )
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>Weekly paper comparison · {r["day"]}</title>
    <style>body{{margin:0 auto;padding:4vw;max-width:1020px;background:#101b22;color:#e4edf1;
    font:16px/1.5 system-ui;font-variant-numeric:tabular-nums}}h1{{line-height:1.15;letter-spacing:-.03em}}
    small,p{{color:#adc0ca}}a,label{{color:#72dfc4;margin-right:18px}}
    section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}}
    article{{padding:19px;border-radius:12px;background:#1a303a}}b{{display:block;font-size:30px}}
    meter{{display:block;width:100%;margin:12px 0;accent-color:#72dfc4}}div{{overflow:auto}}
    table{{width:100%;white-space:nowrap;border-collapse:collapse;font-size:14px}}
    td,th{{text-align:left;padding:10px;border-bottom:1px solid #28434d}}th{{color:#72dfc4}}
    td:nth-child(3),td:nth-child(4),th:nth-child(3),th:nth-child(4){{text-align:right}}</style>
    <label>QUANTLAB &nbsp; / &nbsp; READ ONLY</label>{links}
    <h1>Weekly entries · {r["day"]}</h1>
    <p>{phase} · {r["polls"]} checks · {usd(r["available"])} weekly entry budget</p>
    <section>{"".join(sections)}</section>
    {timing}
    <p>The 5s model reserves each buy separately. Both replays use completed IEX opening bars,
    IEX asks and delayed consolidated quotes. Live samples are provisional until the audit.
    {r["recordedPolls"]} live checks audited. {r["unchecked"]} slots excluded for unverified fractional eligibility.
    Net requires common closing bids and includes estimated costs. Simulated fills may differ from actual orders.</p>
    <div><table><thead><tr><th>Stock</th><th>Strategy</th><th>Paper</th><th>5s model</th>
    <th>With delays</th><th>Source</th><th>5s decision · NY</th><th>5s result</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div></html>"""
    write(folder / (r["day"] + ".html"), page.encode())
