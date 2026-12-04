#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of Roblox game records and writes a ranked shortlist of
the eligible games (under 25,000 total visits) most likely to pass 100,000
total visits within the 30 days after the snapshot.

Usage (as the grader runs it):  python3 main.py
  reads the single snapshot file in /input and writes the answer to /output.
Local runs may pass directories explicitly:
  python3 main.py [input_dir [output_dir]]

Method, in short: for each eligible game, take a spike-robust recent level
and a robust growth rate from its 14 daily counts, project its visits 30 days
ahead with growth that decays at a rate set by the game's staying power
(favorites share, session length) and by the platform drift of the week, and
rank by the projected total over the 100,000 target. Only games whose
projection clears a threshold set by the week's drift are listed, and the
list is empty when nothing plausibly crosses, which is the only way to pass
a week where nothing breaks out. Standard library only; deterministic.
"""

import glob
import json
import math
import os
import statistics
import sys

# --- calibrated constants (fit on the kit's 12 practice snapshots) ---
SPIKE_MED_MULT = 3.0    # a day above this multiple of the series median can be a spike
SPIKE_JUMP = 2.5         # ... and must jump this much over the previous day
LEVEL_WINDOW = 3         # recent level: mean of the last this many kept days
SLOPE_WINDOW = 10        # growth is fit over the last this many days
SLOPE_CAP = 0.22         # fastest daily log-growth credited
SLOPE_FLOOR = 0.06       # fastest daily log-decline credited
RHO_BASE = 0.92          # growth persistence per day (before quality/week terms)
RHO_QUALITY = 0.07       # extra persistence for high staying power
RHO_WEEK = 0.10          # extra persistence per unit of platform drift above 1
QUALITY_LIFT = 0.30      # projection lift for above-average staying power
THR_BASE = 1.10          # projection ratio needed to list, at platform drift 1
THR_SLOPE = 2.2          # threshold rises as the week's drift falls
THR_MIN = 0.55
THR_MAX = 1.60
TARGET = 100000.0
ELIGIBLE_BELOW = 25000
MAX_PICKS = 10
FORECAST_DAYS = 30


def clip(value, low, high):
    return low if value < low else high if value > high else value


def clean_series(daily):
    """Drop spike runs from a game's daily counts.

    A spike run is a maximal run of consecutive days above
    SPIKE_MED_MULT times the median of the game's nonzero days, entered by a
    jump of more than SPIKE_JUMP over the previous day. A genuine climb
    enters gradually, so it survives; a one-day blow-up and its decaying tail
    are removed. Returns the kept (day_index, value) points.
    """
    nonzero = [v for v in daily if v > 0]
    if not nonzero:
        return []
    median = statistics.median(nonzero)
    limit = SPIKE_MED_MULT * median
    keep = [True] * len(daily)
    i = 0
    while i < len(daily):
        if daily[i] > limit:
            j = i
            while j + 1 < len(daily) and daily[j + 1] > limit:
                j += 1
            prev = daily[i - 1] if i > 0 else None
            if prev is not None and daily[i] > SPIKE_JUMP * max(prev, 1.0):
                for k in range(i, j + 1):
                    keep[k] = False
            i = j + 1
        else:
            i += 1
    return [(idx, v) for idx, (v, k) in enumerate(zip(daily, keep)) if k and v > 0]


def theil_sen(points):
    """Median pairwise log-slope: a growth rate robust to noisy days."""
    if len(points) < 2:
        return 0.0
    slopes = []
    for a in range(len(points)):
        for b in range(a + 1, len(points)):
            gap = points[b][0] - points[a][0]
            if gap > 0:
                slopes.append((math.log(points[b][1]) - math.log(points[a][1])) / gap)
    return statistics.median(slopes) if slopes else 0.0


def staying_power(game):
    """How likely a game's growth is to last, from favorites and sessions.

    Returns a 0..1 score: favorites share and average session length, each
    scaled from a low to a high reference value, then averaged.
    """
    visits = game.get("visits") or 0
    fav_rate = (game.get("favorites") or 0) / visits if visits else 0.0
    session = game.get("avg_session_min") or 0.0
    fav_part = clip((fav_rate - 0.02) / 0.06, 0.0, 1.0)
    sess_part = clip((session - 6.0) / 14.0, 0.0, 1.0)
    return 0.5 * (fav_part + sess_part)


def project_total(game, drift):
    """Projected total visits 30 days after the snapshot for one game."""
    daily = [float(v) for v in game.get("daily_visits") or []]
    points = clean_series(daily)
    if not points:
        return 0.0
    level = sum(v for _, v in points[-LEVEL_WINDOW:]) / len(points[-LEVEL_WINDOW:])
    recent = [(i, v) for (i, v) in points if i >= len(daily) - SLOPE_WINDOW]
    slope = clip(theil_sen(recent), -SLOPE_FLOOR, SLOPE_CAP)
    # Short histories give noisy slopes: shrink them toward zero. A game with
    # two days of data keeps a quarter of its measured slope; seven or more
    # days keep it whole.
    weight = min(1.0, (len(points) - 1) / 4.0)
    slope *= weight
    quality = staying_power(game)
    # Growth lasts longer for reliable, high-quality growers, and longer in
    # weeks when the whole platform is drifting up.
    reliability = min(1.0, (len(points) - 1) / 6.0)
    rho = clip(
        RHO_BASE + RHO_QUALITY * quality * reliability + RHO_WEEK * (drift - 1.0),
        0.80,
        0.99,
    )
    total = 0.0
    today = level
    growth = slope
    for _ in range(FORECAST_DAYS):
        today *= 1.0 + growth
        total += today
        growth *= rho
    total *= 1.0 + QUALITY_LIFT * (quality - 0.5)
    return (game.get("visits") or 0) + total


def platform_drift(games):
    """How the week's platform is moving, from the established games.

    The ratio of the last three days' total visits to the first three days',
    over games already at or above 25,000 visits. Viral weeks drift well
    above 1, quiet weeks sit near 1, and weeks where nothing breaks out
    drift below 0.9.
    """
    established = [g for g in games if (g.get("visits") or 0) >= ELIGIBLE_BELOW]
    pool = established if established else games
    if not pool:
        return 1.0
    first = sum(sum((g.get("daily_visits") or [])[:3]) for g in pool)
    last = sum(sum((g.get("daily_visits") or [])[-3:]) for g in pool)
    return (last / first) if first > 0 else 1.0


def rank_games(snapshot):
    """The ranked shortlist for one snapshot: at most 10 eligible ids."""
    games = snapshot.get("games") or []
    drift = platform_drift(games)
    threshold = clip(THR_BASE + THR_SLOPE * (1.0 - drift), THR_MIN, THR_MAX)
    scored = []
    for game in games:
        if (game.get("visits") or 0) >= ELIGIBLE_BELOW:
            continue
        try:
            ratio = project_total(game, drift) / TARGET
        except (TypeError, ValueError, ZeroDivisionError):
            continue
        if ratio >= threshold:
            scored.append((-ratio, str(game.get("id")), ratio))
    scored.sort()
    return [gid for _, gid, _ in scored[:MAX_PICKS]]


def find_input(input_dir):
    """The single snapshot file in the input directory, first sorted."""
    files = sorted(glob.glob(os.path.join(input_dir, "*.in")))
    if not files:
        files = sorted(glob.glob(os.path.join("input", "*.in")))
    return files[0] if files else None


def main(argv):
    input_dir = argv[1] if len(argv) > 1 else "/input"
    output_dir = argv[2] if len(argv) > 2 else "/output"
    in_path = find_input(input_dir)
    if in_path is None:
        return 1
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    stem = os.path.splitext(os.path.basename(in_path))[0]
    try:
        ranked = rank_games(snapshot)
    except Exception:
        ranked = []
    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, stem + ".out")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": ranked}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
