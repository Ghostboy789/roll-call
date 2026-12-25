"""Static site from artefacts/*.json. No server, no external scripts, same bytes on every run."""
import html
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/Ghostboy789/roll-call"
SEC = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0002009921&type=ABS-EE"
MONTH = dict(zip(range(1, 13), ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]))
FONTS = ("https://fonts.googleapis.com/css2?family=Public+Sans:ital,wght@0,400;0,600;1,400"
         "&family=Source+Serif+4:opsz,wght@8..60,600&display=swap")
ARTEFACTS = ["holdout_result.json", "frozen.json", "power_check.json", "monitoring.json", "eligibility.json",
             "split_counts.json", "baseline_validation.json", "reconciliation.json", "data_summary.json",
             "parse_log.json"]


def esc(s):
    return html.escape(str(s))


def mon(ym):
    return f"{MONTH[int(ym[5:])]} {ym[:4]}"


def pts(x, d=1):
    return f"{x:+.{d}f}".replace("-", "−")


def pct(x, d=1):
    return f"{x:.{d}f}%"


def page(title, body, active, desc):
    nav = "".join(f'<a href="{href}"{" aria-current=\"page\"" if href == active else ""}>{name}</a>'
                  for href, name in [("index.html", "Result"), ("monitoring.html", "Monitoring"),
                                     ("method.html", "Method")])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="style.css">
</head>
<body>
<header class="masthead"><a class="mark" href="index.html">Roll Call</a><nav>{nav}</nav></header>
<main>
{body}
</main>
<footer>
<p>Data: SEC EDGAR Form ABS-EE, Exhibit 102 asset-level files for Drive Auto Receivables Trust 2024-1
(<a href="{SEC}">CIK 0002009921</a>), 35 monthly reports, Jan 2024 to Nov 2026. Public record; only aggregates
are published here. Filings arrive about 15 days after month end, so a real team would use its own month-end data.</p>
<p>By Medhansh Shekhawat · <a href="{REPO}">GitHub</a> ·
<a href="https://www.linkedin.com/in/medhansh-shekhawat">LinkedIn</a> · Portfolio analysis, not advice.</p>
</footer>
</body>
</html>
"""


def capture_svg(res):
    """Capture curve: share of the bucket called (x) against share of rolled balance caught (y)."""
    w, h, l, r, t, b = 720, 450, 72, 24, 42, 48
    cx = lambda v: l + (w - l - r) * v / 100
    cy = lambda v: t + (h - t - b) * (1 - v / 100)
    comp = res["comparator"]
    out = [f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-labelledby="cap-title cap-desc">',
           '<title id="cap-title">Capture curve</title>',
           (f'<desc id="cap-desc">Share of rolled balance caught against share of the 1 to 29 days past due bucket '
           f'called, test months {mon(res["test_months"][0])} to {mon(res["test_months"][-1])}.</desc>')]
    for v in range(0, 101, 25):
        out.append(f'<line class="grid" x1="{cx(0)}" x2="{cx(100)}" y1="{cy(v):.1f}" y2="{cy(v):.1f}"/>')
        out.append(f'<text class="tick" x="{l - 8}" y="{cy(v) + 4:.1f}" text-anchor="end">{v}%</text>')
        out.append(f'<text class="tick" x="{cx(v):.1f}" y="{h - b + 20}" text-anchor="middle">{v}%</text>')
    out.append(f'<text class="axis" x="{cx(50)}" y="{h - 6}" text-anchor="middle">share of the bucket called</text>')
    out.append(f'<text class="axis" x="{l - 60}" y="{t - 22}">share of rolled balance caught</text>')
    out.append(f'<line class="chance" x1="{cx(0)}" y1="{cy(0)}" x2="{cx(100)}" y2="{cy(100)}"/>')

    def path(curve):
        pts_ = [(0, 0)] + list(enumerate(curve, 1))
        return "M" + " L".join(f"{cx(x):.1f},{cy(y):.1f}" for x, y in pts_)

    for name, cls in [(k, "other") for k in res["curves"] if k not in ("candidate", comp)] + [(comp, "rule"),
                                                                                             ("candidate", "score")]:
        out.append(f'<path class="line {cls}" d="{path(res["curves"][name])}"><title>{esc(label(name, res))}'
                   f'</title></path>')
    x25 = cx(100 * res["capacity"])
    yc, yr = res["curves"]["candidate"][24], res["curves"][comp][24]
    out.append(f'<g id="marker" data-x0="{cx(0)}" data-x100="{cx(100)}"><line class="mark" x1="{x25}" x2="{x25}" '
               f'y1="{cy(100)}" y2="{cy(0)}"/>'
               f'<circle class="dot score" cx="{x25}" cy="{cy(yc):.1f}" r="4"/>'
               f'<circle class="dot rule" cx="{x25}" cy="{cy(yr):.1f}" r="4"/></g>')
    gap = f'{pts(res["difference_points"])} pts (95% {pts(res["interval"][0])} to {pts(res["interval"][1])})'
    out.append(f'<text class="gap" x="{x25 + 10}" y="{cy(max(yc, yr)) - 10:.1f}">{gap}</text>')
    out.append("</svg>")
    return "\n".join(out)


def label(name, res):
    return {"candidate": "Score (p × balance)", "scorecard": "Six-variable scorecard (p × balance)",
            "dpd": "Days past due", "balance": "Balance", "dpd_x_balance": "Days past due × balance"}[name]


def index_page(a):
    res, frozen = a["holdout_result.json"], a["frozen.json"]
    comp, cname = res["comparator"], res["comparator_name"]
    c = res["capture_at_25"]
    lo, hi = res["interval"]
    d = res["difference_points"]
    if res["verdict"] == "PASS":
        lead = (f"At 25% capacity the score caught {pts(d)} points more rolled balance than {cname}, the strongest "
                f"simple rule on validation months (95% interval {pts(lo)} to {pts(hi)}), clearing the 5‑point bar "
                f"set in advance.")
    else:
        lead = (f"At 25% capacity the score caught {pts(d)} points more rolled balance than {cname}, the strongest "
                f"simple rule on validation months (95% interval {pts(lo)} to {pts(hi)}), short of the bar set in "
                f"advance. On this evidence a collections team should keep {cname}.")
    months = res["test_months"]
    rows = "".join(f'<tr><td>{mon(m)}</td><td>{pct(res["capture_by_month"]["candidate"][m])}</td>'
                   f'<td>{pct(res["capture_by_month"][comp][m])}</td><td>{pts(res["monthly_difference"][m])}</td></tr>'
                   for m in months)
    ref = "".join(f'<tr><td>{esc(label(k, res))}{" (comparator)" if k == comp else ""}</td><td>{pct(v)}</td></tr>'
                  for k, v in sorted(c.items(), key=lambda kv: -kv[1]))
    curves = {k: res["curves"][k] for k in ("candidate", comp)}
    body = f"""
<section class="hero">
<p class="kicker">Collections queue · subprime auto loans 1 to 29 days late · test {mon(months[0])} to {mon(months[-1])}</p>
<h1 class="verdict"><span class="tag {res['verdict'].lower()}">{res['verdict']}</span> {esc(lead)}</h1>
<p class="sub">Calling the top quarter of the queue by this score would have caught <b class="num">{pct(c['candidate'])}</b>
of the balance that rolled to 30+ days, against <b class="num">{pct(c[comp])}</b> for {esc(cname)}.</p>
</section>
<figure class="wide">
<div class="legend"><span class="key score">Score</span><span class="key rule">{esc(label(comp, res))}</span>
<span class="key other">Other rankings</span></div>
{capture_svg(res)}
<figcaption>
<label for="cap">Your team can call <output id="capv" for="cap">25</output>% of the bucket.</label>
<input id="cap" type="range" min="1" max="100" value="25" step="1">
<span class="readout">Score catches <b id="rs" class="num">{pct(c['candidate'])}</b> of rolled balance;
{esc(cname)} catches <b id="rr" class="num">{pct(c[comp])}</b>.</span>
<small>Pooled over {len(months)} test months, {res['test_rows_eligible']:,} loan-months, {res['test_loans']:,} loans.
The pass rule is fixed at 25%; other capacities are shown, not tested.</small>
</figcaption>
</figure>
<script id="curves" type="application/json">{json.dumps(curves, separators=(",", ":"))}</script>
<section class="cols">
<div>
<h2>Month by month at 25%</h2>
<table><thead><tr><th>Month <i>t</i></th><th>Score</th><th>{esc(label(comp, res))}</th><th>Gap, pts</th></tr></thead>
<tbody>{rows}</tbody></table>
<p class="note">t-interval on these {len(months)} differences: {pts(res['t_interval'][0])} to {pts(res['t_interval'][1])}.
Loan-cluster bootstrap ({res['bootstrap_draws']:,} draws): {pts(res['loan_cluster_bootstrap'][0])} to
{pts(res['loan_cluster_bootstrap'][1])}. The rule uses the wider one.</p>
</div>
<div>
<h2>Every ranking at 25%</h2>
<table><thead><tr><th>Ranking</th><th>Rolled balance caught</th></tr></thead><tbody>{ref}</tbody></table>
<p class="note">The comparator was picked on validation months, before the test was opened:
{esc(cname)} caught {pct(frozen['validation_capture_rules'][comp])} there.</p>
<h2>What this does not claim</h2>
<p>The filings do not record who was called. The score ranks who rolls under the servicer's existing treatment;
it says nothing about what a call changes. One pool, one servicer, US borrowers.</p>
</div>
</section>
<script>
(function () {{
  var c = JSON.parse(document.getElementById("curves").textContent);
  var keys = Object.keys(c), s = document.getElementById("cap"), m = document.getElementById("marker");
  var x0 = +m.dataset.x0, x1 = +m.dataset.x100, x25 = x0 + (x1 - x0) * 0.25;
  var dots = m.querySelectorAll("circle"), svg = m.ownerSVGElement;
  var top = 42, bot = svg.viewBox.baseVal.height - 48;
  var gap = svg.querySelector(".gap");
  function y(v) {{ return top + (bot - top) * (1 - v / 100); }}
  function f(v) {{ return v.toFixed(1) + "%"; }}
  function go() {{
    var k = +s.value, a = c.candidate[k - 1], b = c[keys[1]][k - 1];
    document.getElementById("capv").textContent = k;
    document.getElementById("rs").textContent = f(a);
    document.getElementById("rr").textContent = f(b);
    m.setAttribute("transform", "translate(" + (x0 + (x1 - x0) * k / 100 - x25) + ",0)");
    dots[0].setAttribute("cy", y(a)); dots[1].setAttribute("cy", y(b));
    gap.style.visibility = k === 25 ? "visible" : "hidden";
  }}
  s.addEventListener("input", go);
}})();
</script>"""
    return page("Roll Call: which late payers to call first", body, "index.html", lead)


def shade(share):
    return f' style="--s:{min(1, share):.3f}"' if share > 0 else ""


def monitoring_page(a):
    mo, res = a["monitoring.json"], a["holdout_result.json"]
    states_from = ["current", "1-29", "30-59", "60-89", "90+"]
    states_to = ["current", "1-29", "30-59", "60-89", "90+", "paid off", "charged off", "repurchased", "missing"]
    latest = max(mo["roll_rates"])
    rr = mo["roll_rates"][latest]
    rows = []
    for f in states_from:
        tot = sum(v["loans"] for v in rr.get(f, {}).values())
        cells = []
        for t in states_to:
            n = rr.get(f, {}).get(t, {}).get("loans", 0)
            share = n / tot if tot else 0
            cells.append(f'<td{shade(share)}>{100 * share:.1f}</td>')
        rows.append(f"<tr><th scope=\"row\">{f}</th>{''.join(cells)}<td class=\"n\">{tot:,}</td></tr>")
    nxt = f"{int(latest[:4]) + (latest[5:] == '12')}-{int(latest[5:]) % 12 + 1:02d}"
    matrix = (f'<table class="matrix"><caption>Open loans at the end of {mon(latest)} by days past due (rows), and '
              f'where they were at the end of {mon(nxt)} (columns), % of row.</caption><thead><tr><th></th>'
              + "".join(f"<th>{t}</th>" for t in states_to) + "<th>loans</th></tr></thead><tbody>"
              + "".join(rows) + "</tbody></table>")
    months = {m: v for m, v in mo["months"].items() if v.get("roll_rate") is not None}
    line = rate_svg(months)
    mrows = []
    for m, v in mo["months"].items():
        csi_worst = max(v["csi"], key=v["csi"].get)
        mrows.append(
            f'<tr class="{v["set"]}"><td>{mon(m)}</td><td>{v["set"].replace("_", " ")}</td>'
            f'<td>{v["score_psi"]:.3f} <span class="band {v["score_psi_band"]}">{v["score_psi_band"]}</span></td>'
            f'<td>{esc(csi_worst)} {v["csi"][csi_worst]:.3f} <span class="band {v["csi_band"][csi_worst]}">'
            f'{v["csi_band"][csi_worst]}</span></td>'
            + (f'<td>{100 * v["roll_rate"]:.1f}%</td><td>{100 * v["predicted_rate"]:.1f}%</td>'
               f'<td>{v["calibration_ratio"]:.2f} <span class="band {v["calibration_band"]}">'
               f'{v["calibration_band"]}</span></td>' if v.get("roll_rate") is not None
               else '<td colspan="3">no label</td>') + "</tr>")
    body = f"""
<section class="hero">
<p class="kicker">Monitoring pack · fixed thresholds, set before the test</p>
<h1>When to stop trusting the queue</h1>
<p class="sub">Score drift (PSI), feature drift (CSI, top five features by gain) and calibration against the training
months, plus where each delinquency bucket went the next month. PSI under 0.10 is green, 0.10 to 0.25 amber,
above 0.25 red. Calibration (predicted over observed roll rate) between 0.85 and 1.15 is green.</p>
</section>
<figure class="wide"><div class="scroll">{matrix}</div></figure>
<figure class="wide"><figcaption class="above">Share of 1 to 29 days past due loan-months that rolled to 30+,
charged off or were repossessed the next month, against the score's prediction.</figcaption>
<div class="legend"><span class="key score">Observed</span><span class="key rule">Predicted by the score</span></div>
{line}</figure>
<section>
<h2>Drift and calibration by month</h2>
<div class="scroll"><table class="mon"><thead><tr><th>Month <i>t</i></th><th>Set</th><th>Score PSI</th>
<th>Worst CSI</th><th>Rolled</th><th>Predicted</th><th>Calibration</th></tr></thead>
<tbody>{''.join(mrows)}</tbody></table></div>
<p class="note">Top five features by gain: {esc(", ".join(mo["top5_features"]))}. Test months were scored after
the freeze ({res['model_sha256'][:12]}).</p>
<h2>Reading the flags</h2>
<p class="prose">Two flags are expected and say nothing about the score. <code>balance_to_original</code> drifts red
every test month because loans amortise and the pool only gets older; judge it against a same-age reference.
<code>max_dpd_6m</code> goes red in February, in the training year too: the month ends on the 28th, so no loan sits at
1 or 2 days past due and the lowest bin empties. The score itself stayed green or amber, and calibration stayed in
band in all but one month.</p>
</section>"""
    return page("Roll Call: monitoring", body, "monitoring.html", "Roll-rate matrix, PSI, CSI and calibration.")


def rate_svg(months):
    w, h, l, r, t, b = 720, 270, 68, 24, 16, 44
    ks = list(months)
    top = max(max(v["roll_rate"], v["predicted_rate"]) for v in months.values())
    top = (int(top * 100 / 5) + 1) * 5
    cx = lambda i: l + (w - l - r) * i / max(1, len(ks) - 1)
    cy = lambda v: t + (h - t - b) * (1 - 100 * v / top)
    out = [(f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="Roll rate by month, observed and '
           f'predicted">')]
    for v in range(0, top + 1, 5):
        out.append(f'<line class="grid" x1="{l}" x2="{w - r}" y1="{cy(v / 100):.1f}" y2="{cy(v / 100):.1f}"/>'
                   f'<text class="tick" x="{l - 8}" y="{cy(v / 100) + 4:.1f}" text-anchor="end">{v}%</text>')
    for i, k in enumerate(ks):
        if k.endswith(("-01", "-07")):
            out.append(f'<text class="tick" x="{cx(i):.1f}" y="{h - b + 18}" text-anchor="middle">{mon(k)}</text>')
    sets = [months[k]["set"] for k in ks]
    if "test" in sets:
        i0 = sets.index("test")
        out.append(f'<rect class="testband" x="{cx(i0) - 6:.1f}" y="{t}" width="{cx(len(ks) - 1) - cx(i0) + 12:.1f}" '
                   f'height="{h - t - b}"/><text class="tick" x="{cx(i0):.1f}" y="{t + 14}">test</text>')
    for key, cls in [("predicted_rate", "rule"), ("roll_rate", "score")]:
        d = "M" + " L".join(f"{cx(i):.1f},{cy(months[k][key]):.1f}" for i, k in enumerate(ks))
        out.append(f'<path class="line {cls}" d="{d}"/>')
    out.append("</svg>")
    return "\n".join(out)


def method_page(a):
    fr, pw, sc, res = a["frozen.json"], a["power_check.json"], a["split_counts.json"], a["holdout_result.json"]
    s = fr["settings"]
    links = "".join(f'<li><a href="data/{n}">{n}</a></li>' for n in ARTEFACTS)
    split_rows = "".join(
        f"<tr><td>{k.replace('_', ' ')}</td><td>{v['months']}</td><td>{v['rows']:,}</td>"
        f"<td>{'sealed at freeze' if v['rolled'] is None else format(v['rolled'], ',')}</td></tr>"
        for k, v in ((k, sc[k]) for k in ("train", "validation", "test")))
    body = f"""
<section class="hero">
<p class="kicker">Method · registered in <a href="{REPO}/blob/main/ANALYSIS_PLAN.md">ANALYSIS_PLAN.md</a>
before any loan file was read</p>
<h1>How the test was set up</h1>
</section>
<section class="prose">
<h2>Unit, outcome, metric</h2>
<p>A loan-month is a loan 1 to 29 days past due at the end of month <i>t</i>, still open: no zero-balance code yet
and a balance above zero. Charged-off and paid-off loans stay in every later file, so this filter runs every month.
It <b>rolls</b> if at the end of <i>t</i>+1 it is 30+ days past due, charged off or repossessed. Paid off counts as
not rolled; repurchased loans and loans missing from the next file are dropped and counted.</p>
<p>Each month the bucket is sorted and the top 25% of accounts are "called". Capture is the share of rolled balance
(balance at the end of <i>t</i>) that sits inside that quarter, pooled over months as a ratio of sums.</p>
<h2>Rankings</h2>
<p>Three simple rules: days past due (ties by balance), balance, and days past due × balance. The strongest on
validation months became the comparator: <b>{esc(fr['comparator_name'])}</b>. The candidate is LightGBM predicting
roll probability <i>p</i>, with monotone constraints on days past due and past delinquency counts, ranked by
<i>p</i> × balance. Settings picked on validation from a grid of 12: {s['num_leaves']} leaves, learning rate
{s['learning_rate']}, at least {s['min_child_samples']} rows per leaf, {s['n_estimators']} trees. A six-variable
logistic scorecard is reported beside it.</p>
<h2>Split by observation month</h2>
<table><thead><tr><th>Set</th><th>Months</th><th>Loan-months</th><th>Rolled</th></tr></thead>
<tbody>{split_rows}</tbody></table>
<p class="note">Burn-in Jan to Jun 2024 (features only), train Jul 2024 to Jun 2025, gap Jul 2025, validation Aug to
Dec 2025, gap Jan 2026, test Feb to Oct 2026 with outcomes to Nov 2026. Test labels stayed sealed until
<code>frozen.json</code> held the model hash and a hash of the test queue.</p>
<h2>Pass rule and intervals</h2>
<p>PASS needs the score to catch at least 5.0 points more rolled balance than the comparator, and the lower end of
the wider of two 95% intervals above +2.0: a t-interval on the nine monthly differences, and a loan-cluster
bootstrap (2,000 draws, seed 2024) that resamples loans with all their months and redoes the cut each month.
Result: {pts(res['difference_points'])} points, interval {pts(res['interval'][0])} to {pts(res['interval'][1])}
({res['interval_used'].replace('_', ' ')}): <b>{res['verdict']}</b>.</p>
<h2>Power check, before the freeze</h2>
<p>From train and validation months only, the expected half-width of the wider interval over nine test months was
{pw['expected_wider_halfwidth']:.1f} points (t-interval {pw['expected_t_halfwidth']:.1f}, loan-cluster
{pw['expected_cluster_halfwidth']:.1f}). {'So a true +5 effect would usually clear the +2.0 floor.' if
pw['floor_reachable_at_plus_5'] else 'So a true +5 effect would usually miss the +2.0 floor.'}</p>
<h2>Amendments before any outcome was read</h2>
<p>Two dated amendments sit at the end of the plan; neither changes a frozen number. First, an eligible loan whose
next-month outcome is dropped (repurchased, or missing from the next file) stays in the queue and counts as not
rolled. Second, the Jul 2024 file leaves out the delinquency status when it is zero, so an open loan with no status
counts as current.</p>
<h2>Leakage guards</h2>
<ul><li>Features for month <i>t</i> use files dated up to <i>t</i> only; a test scrambles every later month and checks
that no feature moves.</li><li>Outcome fields are read only in the outcomes module; a test fails the build if the
feature code names them.</li><li>One-month gaps between train, validation and test.</li><li>The state encoding is
fitted on train months only.</li><li>The test result file cannot be overwritten.</li><li>No outside macro data.</li>
</ul>
<h2>Limits</h2>
<p>Not a call-effect model. One pool, one servicer (servicing moved from Santander Consumer to Santander Bank on
1 Apr 2025, inside the train window). US borrowers: Indian vehicle finance leans on field and cash collection, so the
buckets map to RBI's SMA-0 and SMA-1 but the numbers need not carry over. Extensions and modifications can reset days
past due.</p>
<h2>Artefacts</h2>
<ul class="files">{links}</ul>
</section>"""
    return page("Roll Call: method", body, "method.html", "Pre-registered design, split, leakage guards and limits.")


CSS = """:root {
  --paper: #f5f3ee; --ink: #1c1a18; --muted: #6b665f; --rule: #d9d4ca; --accent: #a3372a; --grey: #8a857d;
  --faint: #c9c3b8; --green: #2f6b45; --amber: #9a6a12; --red: #a3372a;
  --serif: "Source Serif 4", Georgia, serif; --sans: "Public Sans", "Helvetica Neue", Arial, sans-serif;
  --measure: 68ch;
}
@media (prefers-color-scheme: dark) {
  :root { --paper: #161513; --ink: #ece8e1; --muted: #a29c92; --rule: #34312c; --accent: #e07a62; --grey: #9a958c;
    --faint: #4a463f; --green: #7fbf92; --amber: #e0b25a; --red: #e07a62; }
}
* { box-sizing: border-box; }
html { background: var(--paper); color: var(--ink); }
body { margin: 0; font: 400 17px/1.55 var(--sans); font-variant-numeric: tabular-nums; }
a { color: inherit; text-decoration-color: var(--accent); text-underline-offset: 2px; }
.masthead { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem;
  padding: 14px clamp(16px, 4vw, 48px); border-bottom: 1px solid var(--ink); }
.mark { font: 600 20px/1 var(--serif); text-decoration: none; letter-spacing: .01em; }
nav { display: flex; gap: 1.25rem; font-size: 15px; }
nav a { text-decoration: none; color: var(--muted); }
nav a[aria-current] { color: var(--ink); box-shadow: inset 0 -2px var(--accent); }
main { padding: 0 clamp(16px, 4vw, 48px); max-width: 1120px; margin: 0 auto; }
.hero { max-width: 60rem; padding: 40px 0 8px;
  background: repeating-linear-gradient(to bottom, transparent 0 31px, color-mix(in srgb, var(--rule) 45%, transparent) 31px 32px); }
.kicker { font-size: 14px; color: var(--muted); margin: 0 0 14px; }
h1 { font: 600 clamp(24px, 3.1vw, 34px)/1.22 var(--serif); margin: 0 0 18px; max-width: 34em; }
h2 { font: 600 20px/1.3 var(--serif); margin: 36px 0 10px; }
.sub { max-width: var(--measure); margin: 0 0 8px; }
.num { font-weight: 600; }
.tag { font: 600 13px/1 var(--sans); letter-spacing: .08em; padding: 5px 7px 4px; vertical-align: 5px;
  border: 1.5px solid currentColor; margin-right: 6px; }
.tag.fail { color: var(--accent); }
.tag.pass { color: var(--green); }
figure { margin: 28px 0 8px; }
figure.wide:has(.chart) { max-width: 860px; }
.chart { width: 100%; height: auto; display: block; }
.grid { stroke: var(--rule); stroke-width: 1; }
.tick, .axis, .gap, .key-inline { font: 400 12px var(--sans); fill: var(--muted); }
.gap { fill: var(--accent); font-weight: 600; font-size: 13px; paint-order: stroke; stroke: var(--paper); stroke-width: 5px; stroke-linejoin: round; }
.chance { stroke: var(--faint); stroke-dasharray: 3 4; }
.line { fill: none; stroke-width: 2.25; }
.line.score { stroke: var(--accent); }
.line.rule { stroke: var(--ink); }
.line.other { stroke: var(--faint); stroke-width: 1.5; }
.mark { stroke: var(--ink); stroke-width: 1; stroke-dasharray: 2 3; }
.dot.score { fill: var(--accent); }
.dot.rule { fill: var(--ink); }
.key-inline.score { fill: var(--accent); font-weight: 600; }
.testband { fill: color-mix(in srgb, var(--accent) 7%, transparent); }
.legend { display: flex; gap: 1.25rem; font-size: 14px; color: var(--muted); margin-bottom: 6px; }
.key::before { content: ""; display: inline-block; width: 18px; height: 0; border-top: 2.5px solid; margin-right: 6px;
  vertical-align: 4px; }
.key.score::before { border-color: var(--accent); }
.key.rule::before { border-color: var(--ink); }
.key.other::before { border-color: var(--faint); }
figcaption { display: grid; gap: 6px; font-size: 15px; margin-top: 10px; max-width: var(--measure); }
figcaption.above { margin: 0 0 8px; color: var(--muted); }
input[type=range] { width: min(100%, 420px); accent-color: var(--accent); }
small, .note { font-size: 14px; color: var(--muted); }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 48px; }
table { border-collapse: collapse; width: 100%; font-size: 15px; }
th, td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--rule); }
th:first-child, td:first-child { text-align: left; }
thead th { font-weight: 600; border-bottom: 1.5px solid var(--ink); vertical-align: bottom; }
caption { text-align: left; font-size: 15px; color: var(--muted); padding-bottom: 8px; }
.matrix td { background: color-mix(in srgb, var(--accent) calc(var(--s, 0) * 70%), transparent); }
.matrix td.n { background: none; color: var(--muted); }
.scroll { overflow-x: auto; }
.mon td { white-space: nowrap; }
.mon tr.test td:first-child { box-shadow: inset 3px 0 var(--accent); }
.band { font-size: 12px; font-weight: 600; letter-spacing: .04em; }
.band.green { color: var(--green); }
.band.amber { color: var(--amber); }
.band.red { color: var(--red); }
.prose { max-width: var(--measure); }
.prose table { max-width: 32rem; }
.files { columns: 2; }
code { font-size: .9em; }
footer { max-width: 1120px; margin: 56px auto 0; padding: 18px clamp(16px, 4vw, 48px) 40px;
  border-top: 1px solid var(--ink); font-size: 14px; color: var(--muted); }
footer p { max-width: var(--measure); }
@media (max-width: 760px) {
  body { font-size: 16px; }
  .cols { grid-template-columns: 1fr; gap: 8px; }
  .matrix { font-size: 12px; } .matrix th, .matrix td { padding: 4px 3px; }
  .tick, .axis, .key-inline { font-size: 22px; } .gap { font-size: 24px; }
  .files { columns: 1; }
}
"""


def build(art_dir=ROOT / "artefacts", out=ROOT / "site"):
    a = {n: json.loads((Path(art_dir) / n).read_text()) for n in ARTEFACTS}
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)
    for n in ARTEFACTS:
        shutil.copyfile(Path(art_dir) / n, out / "data" / n)
    (out / "style.css").write_text(CSS)
    (out / "index.html").write_text(index_page(a))
    (out / "monitoring.html").write_text(monitoring_page(a))
    (out / "method.html").write_text(method_page(a))
    return out


if __name__ == "__main__":
    print(build(*sys.argv[1:]))
