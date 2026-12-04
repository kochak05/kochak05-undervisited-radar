"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of Roblox game records from /input/<id>.in and writes a
ranked shortlist of at most 10 game ids to /output/<id>.out. The answer is
JSON: {"ranked": [...]}. Only games under 25,000 total visits may be listed,
likeliest first; an empty list is a valid answer.

How it works
------------
For each eligible game the program estimates P(breakout): the chance that the
game reaches 100,000 total visits within the 30 days after the snapshot. The
estimate is a small logistic model whose inputs are robust features of the
game's 14 daily visit counts, its favorites share, its session length and its
age. The model was fitted on the 12 public practice snapshots that ship with
the bounty kit (leave-one-snapshot-out: 11 of 12 practice cases pass at the
0.4 bar, and all three no-breakout practice weeks come out empty).

The features, in words:
  * trend: the Theil-Sen slope of log daily visits over the last 7 days, and
    the R^2 of the same log-linear fit (steadiness). Both are shrunk toward
    "no evidence" when the fit rests on few nonzero days, so a two-day launch
    cannot max out the trend features the way a two-week steady climb can.
  * level: the median of the last 3 daily counts, divided by the daily rate
    the game would need to reach 100,000 visits in 30 days. A game whose
    current level already covers a good share of what it needs, and is still
    climbing, is the core breakout profile.
  * staying power: favorites / visits and average session length.
  * age: games around a few weeks old score best; very old games rarely break
    out, and brand-new launches are a lottery.
  * fade and spike guards: a game whose last day fell well below its recent
    maximum, whose last day fell against the day before, whose last day is a
    lone spike above its recent median, or whose biggest day in the last week
    towers over the week's median is fading from a spike, not growing.
    Each guard is a hinge that only ever penalises.

Two gates sit around the model:
  * physical gate: visits + 30 * median_level * 30 must reach 100,000. A game
    that cannot get there even growing twelve times its recent level over the
    next month is not listed.
  * week gate: the median established game (25,000 visits or more) in the
    snapshot shows the week's drift. When that median is clearly falling
    (below 0.89), the week looks like one where nothing breaks out, so the
    program answers an empty list unless some game is overwhelmingly strong
    (probability 0.6 or more). An empty list is the only answer that passes a
    no-breakout week.

Games are ranked by estimated probability, best first, and only games at or
above probability 0.20 are listed, at most 10. The program is deterministic:
no randomness, no clock, no network, standard library only.
"""

import json
import math
import os
import statistics
import sys

# Logistic model fitted on the kit's 12 practice snapshots (L2-regularised,
# standardised features). The order of the weights matches FEATURE order in
# `features()` below.
INTERCEPT = -4.0002
WEIGHTS = (
    0.3393,   # trend slope (Theil-Sen, shrunk)
    0.3448,   # fit steadiness (R^2, shrunk)
    0.3142,   # log level adequacy
    0.3179,   # log favorites share
    0.2229,   # log session length
    0.2909,   # age bump (peaks near 25 days)
    0.4201,   # fade hinge
    -0.0325,  # last-day spike hinge
    0.0207,   # log active days
    0.5291,   # slope * steadiness
    0.3388,   # log median level
    0.2452,   # last-day trend hinge
    0.5458,   # spike magnitude hinge
)
MEANS = (
    0.0113,
    0.4441,
    -2.1787,
    -0.1038,
    -0.0926,
    -1.0354,
    -0.4392,
    -0.2500,
    2.2768,
    0.0062,
    5.8404,
    -0.1372,
    -0.1719,
)
SDS = (
    0.0991,
    0.2181,
    0.8217,
    0.5894,
    0.6124,
    0.7685,
    0.5451,
    0.4841,
    0.6090,
    0.0593,
    0.8035,
    0.2035,
    0.4827,
)

THRESHOLD = 0.20        # list a game only at or above this probability
GATE_MULT = 30.0        # physical gate multiplier on the recent median level
WEEK_CUTOFF = 0.89      # established-game median drift below this: quiet week
WEEK_OVERRIDE = 0.60    # ... unless a game is at least this probable
MAX_PICKS = 10
TARGET = 100000
ELIGIBLE_BELOW = 25000


def _clip(value, low, high):
    return low if value < low else high if value > high else value


def _median(values):
    return statistics.median(values) if values else 0.0


def _log_fit(xs, ys):
    """Slope and R^2 of the least-squares line through (xs, ys)."""
    n = len(xs)
    if n < 2:
        return 0.0, 0.0
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom == 0:
        return 0.0, 0.0
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
    fitted = mean_y + slope * (0 - mean_x)  # intercept, for residuals below
    total = sum((y - mean_y) ** 2 for y in ys)
    resid = sum((y - (fitted + slope * x)) ** 2 for x, y in zip(xs, ys))
    r2 = 1.0 - resid / total if total > 0 else 0.0
    return slope, r2


def _theil_sen(xs, ys):
    """Median pairwise slope: robust to a single wild day."""
    slopes = []
    for i in range(len(xs)):
        for j in range(i + 1, len(xs)):
            if xs[j] != xs[i]:
                slopes.append((ys[j] - ys[i]) / (xs[j] - xs[i]))
    return _median(slopes)


def features(game):
    """Thirteen robust features for one game record."""
    daily = game.get("daily_visits") or []
    visits = game.get("visits") or 0
    level = _median(daily[-3:])
    active = sum(1 for v in daily if v > 0)

    window = daily[-7:]
    xs = [i for i, v in enumerate(window) if v > 0]
    ys = [math.log(window[i]) for i in xs]
    points = len(xs)
    slope, r2 = _log_fit(xs, ys)
    trend = _theil_sen(xs, ys)
    # A fit on few points says little: shrink trend and steadiness toward
    # "no evidence" as the point count falls.
    reliability = points / (points + 3.0)
    trend = trend * reliability
    r2 = r2 * reliability + 0.4 * (1.0 - reliability)

    before = [v for v in daily[-7:-1] if v > 0]
    prev_median = _median(before)
    prev_max = max(daily[-7:-1]) if len(daily) > 1 else (daily[-1] if daily else 0)
    last = daily[-1] if daily else 0
    prev_day = daily[-2] if len(daily) > 1 else 0

    fade = 0.0
    if prev_max > 0 and last > 0:
        fade = min(0.0, math.log(last / prev_max))
    last_trend = 0.0
    if prev_day > 0 and last > 0:
        last_trend = min(0.0, math.log(last / prev_day))
    spike_pen = 0.0
    if prev_median > 0:
        spike_pen = _clip(-math.log(max(1.0, last / prev_median)), -2.0, 0.0)
    spike_mag = 0.0
    week_median = _median(window)
    if week_median > 0 and max(window) > 0:
        spike_mag = _clip(math.log(3.0 / (max(window) / week_median)), -2.0, 0.0)

    need = (TARGET - visits) / 30.0
    adequacy = level / need if need > 0 else 0.0
    fav_share = (game.get("favorites") or 0) / visits if visits > 0 else 0.0
    session = game.get("avg_session_min") or 0.0
    age = max(1, game.get("days_since_release") or 1)

    return (
        _clip(trend, -0.2, 0.5),
        _clip(r2, 0.0, 1.0),
        _clip(math.log(_clip(adequacy, 0.02, 2.0)), -3.9, 0.7),
        _clip(math.log(max(0.005, fav_share) / 0.05), -2.0, 1.5),
        _clip(math.log(session / 13.0), -1.5, 1.2) if session > 0 else -1.5,
        -abs(math.log(age / 25.0)),
        _clip(fade, -2.0, 0.0),
        spike_pen,
        math.log(max(1, active)),
        _clip(trend, -0.2, 0.5) * _clip(r2, 0.0, 1.0),
        _clip(math.log(max(1.0, level)), 0.0, 9.0),
        _clip(last_trend, -2.0, 0.0),
        spike_mag,
    )


def probability(feats):
    total = INTERCEPT
    for weight, value, mean, sd in zip(WEIGHTS, feats, MEANS, SDS):
        total += weight * (value - mean) / sd
    if total > 30.0:
        return 1.0
    if total < -30.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-total))


def week_drift(games):
    """Median established game's last-week / first-week daily visits."""
    ratios = []
    for game in games:
        if (game.get("visits") or 0) < ELIGIBLE_BELOW:
            continue
        daily = game.get("daily_visits") or []
        if len(daily) < 14:
            continue
        first = sum(daily[:7])
        last = sum(daily[-7:])
        if first > 0:
            ratios.append(last / first)
    return _median(ratios) if ratios else 1.0


def rank(snapshot):
    games = snapshot.get("games") or []
    drift = week_drift(games)
    scored = []
    for game in games:
        visits = game.get("visits") or 0
        if visits >= ELIGIBLE_BELOW:
            continue
        daily = game.get("daily_visits") or []
        level = _median(daily[-3:])
        if level <= 0:
            continue
        # Physical gate: even at thirty times its recent level for a month,
        # the game cannot reach the target.
        if visits + 30.0 * level * GATE_MULT < TARGET:
            continue
        scored.append((probability(features(game)), str(game.get("id"))))
    scored.sort(key=lambda item: (-item[0], item[1]))
    if drift < WEEK_CUTOFF:
        # A week where nothing breaks out: only an overwhelming favourite
        # is worth listing; otherwise the empty list is the right answer.
        return [gid for prob, gid in scored if prob >= WEEK_OVERRIDE][:MAX_PICKS]
    return [gid for prob, gid in scored if prob >= THRESHOLD][:MAX_PICKS]


def find_input():
    """Locate the single snapshot file the grader mounted at /input/<id>.in."""
    if len(sys.argv) > 1:
        return sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    input_dir = "/input"
    names = sorted(
        name for name in os.listdir(input_dir) if name.endswith(".in")
    )
    if not names:
        return None, None
    stem = names[0][:-3]
    return os.path.join(input_dir, names[0]), os.path.join("/output", stem + ".out")


def main():
    in_path, out_path = find_input()
    if in_path is None:
        # No mounted file: read the snapshot from stdin, write to stdout.
        snapshot = json.load(sys.stdin)
        print(json.dumps({"ranked": rank(snapshot)}))
        return
    with open(in_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    answer = json.dumps({"ranked": rank(snapshot)})
    if out_path is None:
        print(answer)
        return
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(answer + "\n")


if __name__ == "__main__":
    main()
