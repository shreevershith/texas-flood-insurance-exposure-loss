"""Render a labeled static preview from real mart aggregates.

This is NOT a Power BI Desktop render. Power BI Desktop renders the PBIR
report in ``powerbi/TexasFlood`` as native interactive visuals (slicers,
cross-filtering, tooltips) after a Snowflake refresh on Windows. This image
is a static approximation of that report's design, drawn with Pillow from
the same committed parity aggregates the DAX measures are checked against:

- ``powerbi/parity/expected_metrics.csv`` (state years, Harris 2017)
- ``powerbi/parity/county_zone_metrics.csv`` (county and zone 2015-2025)

Run from the repository root: ``python scripts/build_powerbi_preview.py``
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw, ImageFont

from scripts.powerbi_parity import county_zone_rows, metrics, rows

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets" / "powerbi_preview.png"

NAVY = "#0F2A44"
TEAL = "#1B7F8E"
TEAL_DARK = "#14616D"
AMBER = "#D97706"
AMBER_DARK = "#92400E"
SLATE = "#44586B"
MUTED = "#6B7B8C"
BG = "#EEF3F7"
PANEL = "#FFFFFF"
BORDER = "#D9E2EC"
GRID = "#E6EDF3"
LIGHT_TEAL = "#BFE0E6"

W, H = 1920, 1336
MARGIN = 48


def font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def panel(d, x, y, w, h):
    d.rounded_rectangle((x + 3, y + 4, x + w + 3, y + h + 4), radius=14, fill="#DCE6EF")
    d.rounded_rectangle((x, y, x + w, y + h), radius=14, fill=PANEL, outline=BORDER, width=2)


def wrap(d, text, fnt, max_width):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if d.textlength(trial, font=fnt) <= max_width:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def draw_wrapped(d, x, y, text, fnt, fill, max_width, line_gap=6):
    for line in wrap(d, text, fnt, max_width):
        d.text((x, y), line, fill=fill, font=fnt)
        y += fnt.size + line_gap
    return y


def money_b(value):
    return f"${value / 1e9:.3f}B"


def money_m(value):
    return f"${value / 1e6:,.0f}M"


def main():
    state = [r for r in rows() if r["scope"] == "state"]
    y2017 = next(r for r in state if r["calendar_year"] == "2017")
    m2017 = metrics(y2017)
    counties = [r for r in county_zone_rows() if r["scope"] == "county"]
    counties.sort(key=lambda r: metrics(r)["net_paid_excl_harvey_usd"], reverse=True)
    zones = [r for r in county_zone_rows()
             if r["scope"] == "zone_group" and r["name"] != "Unknown"]
    zones.sort(key=lambda r: metrics(r)["loss_ratio_proxy_excl_harvey"], reverse=True)
    unknown = next(r for r in county_zone_rows() if r["name"] == "Unknown")
    claims_as_of = counties[0]["claims_max_as_of_date"]
    policies_as_of = counties[0]["policies_max_as_of_date"]

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # ---- Header band ----
    d.rectangle((0, 0, W, 132), fill=NAVY)
    d.rectangle((0, 132, W, 138), fill=TEAL)
    d.text((MARGIN, 26), "Texas Flood Insurance Exposure and Loss",
           fill="#FFFFFF", font=font(44, bold=True))
    d.text((MARGIN, 86),
           "NFIP exposure and paid loss by loss year, county and flood zone  ·  2015-2025",
           fill="#BFE0E6", font=font(23))
    badge = "STATIC PREVIEW · not a Power BI Desktop render"
    bf = font(20, bold=True)
    bw = d.textlength(badge, font=bf) + 36
    d.rounded_rectangle((W - MARGIN - bw, 40, W - MARGIN, 92), radius=26,
                        fill="#FFFFFF", outline=AMBER, width=3)
    d.text((W - MARGIN - bw + 18, 54), badge, fill=AMBER_DARK, font=bf)

    # ---- KPI cards ----
    cards = [
        ("2017 LOSS RATIO PROXY", f"{m2017['loss_ratio_proxy']:.3f}",
         "Including Harvey period claims.\nNever quote without the next two cards.", AMBER),
        ("2017 EXCLUDING HARVEY PERIOD", f"{m2017['loss_ratio_proxy_excl_harvey']:.3f}",
         "Same year with Aug-Sep 2017\nHarvey period claims removed.", TEAL),
        ("HARVEY PERIOD NET PAID", money_b(float(y2017["harvey_net_paid_usd"])),
         f"Of {money_b(float(y2017['total_net_paid_incl_icc_usd']))} net paid in 2017.\n"
         f"{int(float(y2017['claim_count'])):,} claims dated in 2017.", NAVY),
        ("DATA FRESHNESS", claims_as_of,
         f"Claims as of date above.\nPolicies as of {policies_as_of}.", SLATE),
    ]
    cy, ch = 162, 170
    cw = (W - 2 * MARGIN - 3 * 24) / 4
    for i, (label, value, sub, accent) in enumerate(cards):
        x = MARGIN + i * (cw + 24)
        panel(d, x, cy, cw, ch)
        d.rounded_rectangle((x, cy, x + cw, cy + 10), radius=5, fill=accent)
        d.rectangle((x, cy + 6, x + cw, cy + 10), fill=accent)
        d.text((x + 24, cy + 24), label, fill=SLATE, font=font(19, bold=True))
        d.text((x + 24, cy + 50), value, fill=NAVY, font=font(52, bold=True))
        draw_wrapped(d, x + 24, cy + 112, sub, font(19), MUTED, cw - 48, line_gap=3)

    # ---- State trend panel ----
    ty, th = 356, 440
    panel(d, MARGIN, ty, W - 2 * MARGIN, th)
    d.text((MARGIN + 28, ty + 22),
           "State loss ratio proxy by loss year: ex-Harvey bars and line, Harvey spike annotated",
           fill=NAVY, font=font(27, bold=True))
    d.text((MARGIN + 28, ty + 58),
           "Net paid to date divided by earned premium proxy A. Dashed line is break-even at 1.0. "
           "2024 developing and 2025 immature paid to date.",
           fill=SLATE, font=font(20))
    plot_x0, plot_x1 = MARGIN + 92, W - MARGIN - 40
    plot_y0, plot_y1 = ty + 118, ty + th - 64
    ymax = 2.5

    def ypos(v):
        return plot_y1 - (v / ymax) * (plot_y1 - plot_y0)

    for gv in (0, 0.5, 1.0, 1.5, 2.0, 2.5):
        gy = ypos(gv)
        if gv == 1.0:
            for sx in range(int(plot_x0), int(plot_x1), 26):
                d.line((sx, gy, min(sx + 15, plot_x1), gy), fill=AMBER, width=3)
            d.text((plot_x1 - 118, gy - 30), "break-even 1.0", fill=AMBER_DARK,
                   font=font(18, bold=True))
        else:
            d.line((plot_x0, gy, plot_x1, gy), fill=GRID, width=2)
        label = f"{gv:.1f}"
        d.text((plot_x0 - 14 - d.textlength(label, font=font(19)), gy - 12),
               label, fill=MUTED, font=font(19))
    d.line((plot_x0, plot_y1, plot_x1, plot_y1), fill=BORDER, width=3)

    n = len(state)
    slot = (plot_x1 - plot_x0) / n
    bar_w = slot * 0.52
    points = []
    for i, r in enumerate(state):
        v = metrics(r)["loss_ratio_proxy_excl_harvey"]
        cx = plot_x0 + slot * i + slot / 2
        top = ypos(v)
        year = r["calendar_year"]
        if year == "2017":
            fill = AMBER
        elif year in ("2024", "2025"):
            fill = LIGHT_TEAL
        elif v >= 1.0:
            fill = TEAL_DARK
        else:
            fill = TEAL
        d.rounded_rectangle((cx - bar_w / 2, top, cx + bar_w / 2, plot_y1),
                            radius=6, fill=fill)
        if year in ("2024", "2025"):  # hatch immature/developing bars
            for hx in range(int(cx - bar_w / 2) + 6, int(cx + bar_w / 2), 14):
                d.line((hx, plot_y1 - 4, hx + 18, top + 4), fill=TEAL, width=2)
        points.append((cx, top))
        vlabel = f"{v:.2f}"
        d.text((cx - d.textlength(vlabel, font=font(20, bold=True)) / 2, top - 30),
               vlabel, fill=NAVY, font=font(20, bold=True))
        d.text((cx - d.textlength(year, font=font(20)) / 2, plot_y1 + 12),
               year, fill=SLATE, font=font(20))
        if year in ("2024", "2025"):
            tag = "developing" if year == "2024" else "immature"
            d.text((cx - d.textlength(tag, font=font(17)) / 2, plot_y1 + 40),
                   tag, fill=MUTED, font=font(17))
    d.line(points, fill=NAVY, width=4, joint="curve")
    for cx, top in points:
        d.ellipse((cx - 7, top - 7, cx + 7, top + 7), fill="#FFFFFF",
                  outline=NAVY, width=4)

    # Harvey annotation callout pointing at the small 2017 ex-Harvey bar.
    hx, hy = points[2]
    call_w, call_h = 560, 118
    call_x, call_y = 1030, plot_y0 + 8
    d.rounded_rectangle((call_x, call_y, call_x + call_w, call_y + call_h),
                        radius=12, fill="#FFF7E8", outline=AMBER, width=3)
    d.line((call_x + 6, call_y + call_h - 18, hx + 10, hy - 46), fill=AMBER, width=4)
    d.polygon([(hx + 2, hy - 34), (hx + 22, hy - 40), (hx + 10, hy - 58)], fill=AMBER)
    draw_wrapped(
        d, call_x + 22, call_y + 14,
        f"2017 including Harvey period claims: {m2017['loss_ratio_proxy']:.3f}, far off this scale. "
        f"Harvey period net paid was {money_b(float(y2017['harvey_net_paid_usd']))}. "
        f"The amber bar is 2017 excluding those claims: {m2017['loss_ratio_proxy_excl_harvey']:.3f}.",
        font(20), AMBER_DARK, call_w - 44, line_gap=4)

    # ---- County ranking panel ----
    by, bh = 820, 356
    left_w = 1040
    panel(d, MARGIN, by, left_w, bh)
    d.text((MARGIN + 28, by + 20), "Counties ranked by net paid excl Harvey period, 2015-2025",
           fill=NAVY, font=font(25, bold=True))
    d.text((MARGIN + 28, by + 54),
           "Bar is dollars paid. Label at right also gives the ex-Harvey loss ratio proxy.",
           fill=SLATE, font=font(19))
    max_paid = max(metrics(r)["net_paid_excl_harvey_usd"] for r in counties)
    row_y = by + 96
    for r in counties:
        m = metrics(r)
        name = r["name"].replace(" County", "")
        d.text((MARGIN + 28, row_y), name, fill=NAVY, font=font(20, bold=True))
        bx0 = MARGIN + 190
        bx1 = MARGIN + left_w - 330
        bw = (m["net_paid_excl_harvey_usd"] / max_paid) * (bx1 - bx0)
        d.rounded_rectangle((bx0, row_y + 2, bx0 + max(bw, 8), row_y + 24),
                            radius=6, fill=TEAL if name != "Harris" else NAVY)
        label = (f"{money_m(m['net_paid_excl_harvey_usd'])}  ·  "
                 f"ratio {m['loss_ratio_proxy_excl_harvey']:.2f}")
        d.text((bx1 + 16, row_y), label, fill=SLATE, font=font(20))
        row_y += 32

    # ---- Flood zone panel ----
    zx = MARGIN + left_w + 24
    zw = W - zx - MARGIN
    panel(d, zx, by, zw, bh)
    d.text((zx + 28, by + 20), "Flood zone groups, 2015-2025",
           fill=NAVY, font=font(25, bold=True))
    d.text((zx + 28, by + 54),
           "Ex-Harvey loss ratio proxy. Premium proxy A in label.",
           fill=SLATE, font=font(19))
    max_zone = max(metrics(r)["loss_ratio_proxy_excl_harvey"] for r in zones)
    row_y = by + 96
    for r in zones:
        m = metrics(r)
        d.text((zx + 28, row_y), r["name"], fill=NAVY, font=font(20, bold=True))
        bx0 = zx + 110
        bx1 = zx + zw - 300
        bw = (m["loss_ratio_proxy_excl_harvey"] / max_zone) * (bx1 - bx0)
        fill = AMBER if r["risk_band"] == "Special flood hazard" else TEAL
        d.rounded_rectangle((bx0, row_y + 2, bx0 + max(bw, 8), row_y + 24),
                            radius=6, fill=fill)
        label = (f"{m['loss_ratio_proxy_excl_harvey']:.2f}  ·  "
                 f"{money_m(float(r['earned_premium_proxy_a_usd']))} premium")
        d.text((bx1 + 16, row_y), label, fill=SLATE, font=font(20))
        row_y += 32
    um = metrics(unknown)
    draw_wrapped(
        d, zx + 28, row_y + 6,
        f"Amber is special flood hazard area. Unknown zone ({um['loss_ratio_proxy_excl_harvey']:.2f} on "
        f"{money_m(float(unknown['earned_premium_proxy_a_usd']))} premium) is left off the bars so it "
        "does not flatten the comparison.",
        font(18), MUTED, zw - 56, line_gap=3)

    # ---- Footer caveats and source ----
    fy = by + bh + 22
    draw_wrapped(
        d, MARGIN, fy,
        "Caveats: county, county x zone and zone-year ratios are suppressed (nulled) below 50 earned unit years "
        "or $25,000 earned premium proxy A, and suppressed rows still count in state totals. "
        "Earned premium is a proxy modelled from policy terms, so this is not an actuarial loss ratio.",
        font(19), SLATE, W - 2 * MARGIN, line_gap=4)
    draw_wrapped(
        d, MARGIN, fy + 56,
        f"Source: OpenFEMA NFIP redacted policies and claims, Texas slice, dbt marts in Snowflake TEXAS_FLOOD.MARTS. "
        f"Claims as of {claims_as_of}, policies as of {policies_as_of}. "
        "Static preview drawn from committed parity aggregates. Power BI Desktop renders the PBIR report "
        "as native interactive visuals after refresh on Windows.",
        font(18), MUTED, W - 2 * MARGIN, line_gap=4)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT)
    print(OUT.relative_to(ROOT), img.size)


if __name__ == "__main__":
    main()
