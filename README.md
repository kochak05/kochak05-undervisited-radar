# Undervisited Radar

[![Undervisited Radar bounty](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Entry rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kochak05/kochak05-undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kochak05/kochak05-undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

An entry for the make.fun bounty [Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4).

## What it does

`main.py` reads one snapshot of Roblox game records and writes a ranked
shortlist of the games most likely to pass 100,000 total visits within the
30 days after the snapshot. Only games under 25,000 total visits are ever
listed, at most 10 of them, likeliest first. When no game plausibly crosses
100,000, it writes an empty list.

## How it forecasts

For each eligible game it builds a 30-day projection from the game's own
14 daily visit counts:

- **Spike-robust level.** One-day blow-ups and their decaying tails are
  removed before measuring the game's recent daily level, so a single viral
  day cannot masquerade as sustained demand.
- **Robust growth.** The daily growth rate is a Theil–Sen slope over the
  last 10 days, so noisy days do not steer it. Slopes from very short
  histories (new launches with only a few days of data) are shrunk toward
  zero, because a two-day slope is mostly noise.
- **Staying power.** Favorites share and average session length set how
  long growth is allowed to persist and lift the projection: games people
  favorite and play longer keep growing; the rest fade.
- **Week drift.** The platform's own drift, measured from the established
  games' daily totals, shifts both growth persistence and the listing
  threshold. In viral weeks more games are listed; in flat or falling
  weeks the bar rises, and in a week where nothing is moving the list
  comes out empty.

The constants were calibrated on the 12 practice snapshots in the bounty
kit. On those, the program passes all 13 public examples: the tiny example
with a perfect score, all three no-breakout weeks with an empty list, and
every breakout week above the 0.4 bar.

## Run it

The grader runs it with no arguments: it reads the single snapshot file in
`/input` and writes the answer to `/output`.

```sh
python3 main.py
```

For a local run against one snapshot, pass the directories explicitly:

```sh
python3 main.py <input_dir> <output_dir>
```

Python 3.13, standard library only, no network. The output is
deterministic: two runs on the same snapshot write identical bytes.

## License

MIT. See [LICENSE](LICENSE).
