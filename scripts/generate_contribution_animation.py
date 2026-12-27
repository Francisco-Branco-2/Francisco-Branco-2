#!/usr/bin/env python3
"""Render an animated space probe scanning the public GitHub contribution calendar."""
import argparse
import datetime as dt
import html
import json
import random
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

PALETTE = ("#1b2430", "#14532d", "#1a7f37", "#2ea043", "#4ade80")
PERIOD = 20.0

class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        if tag not in ("td", "rect"):
            return
        attrs = dict(attrs)
        if "data-date" in attrs and "data-level" in attrs:
            try:
                day = dt.date.fromisoformat(attrs["data-date"])
                level = int(attrs["data-level"])
            except (TypeError, ValueError):
                return
            if 0 <= level <= 4:
                self.days[day.isoformat()] = level

def load_public_days(user):
    if not user or not all(c.isascii() and (c.isalnum() or c == "-") for c in user):
        raise ValueError("Invalid GitHub username")
    request = Request(
        f"https://github.com/users/{user}/contributions",
        headers={"User-Agent": "GitHub-Profile-Calendar/1.0", "Accept": "text/html"},
    )
    with urlopen(request, timeout=30) as response:
        parser = CalendarParser()
        parser.feed(response.read().decode("utf-8"))
    return parser.days

def numeric(value):
    return f"{value:.2f}".rstrip("0").rstrip(".")

def pulse_times(hit, span=0.85):
    begin = max(0, hit - 0.12)
    end = min(PERIOD, begin + span)
    return begin, end

def render(days, user):
    if not 350 <= len(days) <= 380:
        raise ValueError(f"Expected a full public calendar, got {len(days)} days")
    dated = sorted((dt.date.fromisoformat(d), int(level)) for d, level in days.items())
    if any(not 0 <= level <= 4 for _, level in dated):
        raise ValueError("Invalid contribution level")
    if (dated[-1][0] - dated[0][0]).days + 1 != len(dated):
        raise ValueError("Calendar has missing days")
    sunday = dated[0][0] - dt.timedelta(days=(dated[0][0].weekday() + 1) % 7)
    columns = (dated[-1][0] - sunday).days // 7 + 1
    width, height = 1000, 254
    step = 930 / columns
    cell = step - 3.2
    left, top = 35, 29
    x0 = left + cell / 2
    x1 = left + (columns - 1) * step + cell / 2
    yship = 207
    esc = html.escape(user)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">',
        f'<title id="title">{esc} · Contribution orbit</title>',
        '<desc id="description">A blue space probe scans the public GitHub contribution calendar; green cells briefly light up as it passes.</desc>',
        '<defs>',
        '<linearGradient id="space" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#101923"/><stop offset="1" stop-color="#0b1018"/></linearGradient>',
        '<linearGradient id="hull" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#b9dbff"/><stop offset=".45" stop-color="#388bfd"/><stop offset="1" stop-color="#1158c7"/></linearGradient>',
        '<linearGradient id="flame" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#ffdc8c"/><stop offset="1" stop-color="#f0883e" stop-opacity="0"/></linearGradient>',
        '<radialGradient id="glow"><stop stop-color="#56a8ff" stop-opacity=".38"/><stop offset="1" stop-color="#56a8ff" stop-opacity="0"/></radialGradient>',
        '<g id="probe"><ellipse cy="5" rx="28" ry="27" fill="url(#glow)"/>'
        '<path d="M0 -25 9 -3 20 14 7 11 0 15 -7 11 -20 14 -9 -3Z" fill="#16386e" stroke="#4087df" stroke-width="1.25" stroke-linejoin="round"/>'
        '<path d="M0 -25 9 -3 6 8 0 12 -6 8 -9 -3Z" fill="url(#hull)"/>'
        '<path d="M0 -16 3 -8 0 -3 -3 -8Z" fill="#e1f4ff"/>'
        '<path d="M-5 12 0 25 5 12Z" fill="url(#flame)"/>'
        '<path d="M-13 9 -18 13 M13 9 18 13" stroke="#79c0ff" stroke-width="1.1" stroke-linecap="round"/></g>',
        '<style>.still{display:none}@media (prefers-reduced-motion: reduce){.motion{display:none}.still{display:inline}}</style>',
        '</defs>',
        '<rect width="1000" height="254" rx="14" fill="url(#space)"/>',
    ]
    # A quiet, deterministic star field, with no synthetic contribution cells.
    rng = random.Random(26)
    for _ in range(32):
        x = rng.uniform(10, width - 10)
        y = rng.choice((rng.uniform(9, 20), rng.uniform(163, 243)))
        out.append(f'<circle cx="{numeric(x)}" cy="{numeric(y)}" r="{numeric(rng.uniform(.65, 1.4))}" fill="#9ab5d2" opacity="{numeric(rng.uniform(.13, .52))}"/>')

    active = []
    for day, level in dated:
        offset = (day - sunday).days
        col, row = divmod(offset, 7)
        x, y = left + col * step, top + row * step
        out.append(f'<rect x="{numeric(x)}" y="{numeric(y)}" width="{numeric(cell)}" height="{numeric(cell)}" rx="3" fill="{PALETTE[level]}"/>')
        if level:
            active.append((x + cell / 2, y + cell / 2, col))

    # Each active cell emits a pulse as the ship passes its week in either direction.
    for cx, cy, col in active:
        phase = col / (columns - 1) if columns > 1 else 0
        hits = (phase * PERIOD / 2, PERIOD - phase * PERIOD / 2)
        for hit in sorted(set(hits)):
            if hit >= PERIOD:
                continue
            begin, end = pulse_times(hit)
            duration = max(.1, end - begin)
            # Animation loops on the same timeline as horizontal movement.
            fade_at = min(1.0, duration / PERIOD)
            values = "0;1;0;0"
            # Retain enough precision for the small time interval.
            times = f"0;{fade_at*.22:.5f};{fade_at:.5f};1"
            if fade_at >= 1:
                times, values = "0;.22;1", "0;1;0"
            circle = f'<circle class="motion" cx="{numeric(cx)}" cy="{numeric(cy)}" r="{numeric(cell*.63)}" fill="none" stroke="#65f39a" stroke-width="1.5" opacity="0"><animate attributeName="opacity" values="{values}" keyTimes="{times}" begin="{numeric(begin)}s" dur="{PERIOD:g}s" repeatCount="indefinite"/></circle>'
            out.append(circle)
            # A small luminous particle travels from just above the probe to the cell.
            flight = min(.38, duration)
            ft = flight / PERIOD
            out.append(
                f'<circle class="motion" cx="{numeric(cx)}" cy="{yship-22}" r="2.6" fill="#8df9b4" opacity="0">'
                f'<animate attributeName="cy" values="{yship-22};{numeric(cy)};{numeric(cy)}" keyTimes="0;{ft:.5f};1" begin="{numeric(begin)}s" dur="{PERIOD:g}s" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="0;.8;0;0" keyTimes="0;{ft*.15:.5f};{ft:.5f};1" begin="{numeric(begin)}s" dur="{PERIOD:g}s" repeatCount="indefinite"/>'
                '</circle>'
            )
    out.append(
        f'<g class="motion" transform="translate({numeric(x0)} {yship})">'
        f'<animateTransform attributeName="transform" type="translate" values="{numeric(x0)} {yship};{numeric(x1)} {yship};{numeric(x0)} {yship}" keyTimes="0;.5;1" dur="{PERIOD:g}s" repeatCount="indefinite"/>'
        '<g><animateTransform attributeName="transform" type="translate" values="0 0;0 -3;0 0;0 3;0 0" dur="2.5s" repeatCount="indefinite"/>'
        '<use href="#probe"/></g></g>'
        f'<use class="still" href="#probe" x="{numeric(x0)}" y="{yship}"/>'
    )
    out.append('</svg>')
    return '\n'.join(out) + '\n'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", required=True)
    parser.add_argument("--output", default="assets/contribution-orbit.svg")
    parser.add_argument("--snapshot", type=Path, help="Render a saved date-to-level JSON calendar instead of fetching")
    args = parser.parse_args()
    days = json.loads(args.snapshot.read_text()) if args.snapshot else load_public_days(args.user)
    svg = render(days, args.user)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(svg, encoding="utf-8")
    print(f"Rendered {len(days)} days to {output}")

if __name__ == "__main__":
    main()
