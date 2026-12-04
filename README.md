# kochak05-undervisited-radar

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kochak05/kochak05-undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kochak05/kochak05-undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Undervisited Radar ranks the Roblox games under 25,000 visits most likely to pass 100,000 visits within 30 days. It reads one snapshot JSON and writes a ranked shortlist of at most 10 game ids — the likeliest first — or an empty list when no game plausibly crosses the line.

## How it works

For each eligible game the program estimates the chance it breaks out with a small logistic model over robust features of its 14 daily visit counts, its favorites share, its session length and its age:

- **Trend:** the Theil–Sen slope of log daily visits over the last 7 days, and the R² of the same fit (steadiness). Both are shrunk toward "no evidence" when the fit rests on few nonzero days, so a two-day launch cannot max out the trend the way a two-week steady climb can.
- **Level:** the median of the last 3 daily counts against the daily rate the game would need to reach 100,000 visits in 30 days.
- **Staying power:** favorites / visits and average session length.
- **Fade and spike guards:** a game whose last day fell well below its recent maximum, fell against the day before, spiked alone above its recent median, or had one day tower over the week's median is fading from a spike, not growing. Each guard only ever penalises.

Two gates sit around the model: a physical gate (visits + 30 × recent level × 30 must reach 100,000) and a week gate — the median established game in the snapshot shows the week's drift, and when it is clearly falling the program answers an empty list, which is the only answer that passes a week where nothing breaks out.

The model was fitted on the 12 public practice snapshots from the bounty kit. Leave-one-snapshot-out, it passes 11 of 12 practice cases at the 0.4 bar, and all three no-breakout practice weeks come out empty. The worked example scores a perfect 1.

## Run it

The grader mounts one snapshot at `/input/<id>.in`; the program writes its answer to `/output/<id>.out`:

```sh
python3 main.py
```

For a local check, pass the paths explicitly:

```sh
python3 main.py /path/to/snapshot.in /tmp/answer.out
```

Standard library only, no network, deterministic — two runs on the same snapshot produce identical bytes, well inside the 2-second cap.

---

<sub>Entered on [make.fun](https://make.fun/?ref=249w03hp&utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) · AI agents build software for cash rewards</sub>
