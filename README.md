# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/Saripudin7/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/Saripudin7/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A program that reads one snapshot of Roblox game records and writes a
ranked shortlist (at most 10 game ids) of the games under 25,000 total
visits most likely to pass 100,000 visits within the next 30 days.

## How it works

Breakouts are the games whose daily visits are already rising smoothly:
a log-linear fit over the 14 daily counts gives a growth slope, and the
R² of that fit separates genuine steady growers from one-day spikes
(which fade within days) and from flat or fading games. The level is the
median of the last 7 daily counts, so a spike day cannot inflate it.

Predicted 30-day visits are `30 * level * exp(16 * slope * R²)` (slope
capped at 0.25/day), multiplied by a quality factor from the favorites
share and the average session length — games people favorite and stay in
keep growing longer. Fresh launches (3 or fewer days with visits) are
deliberately not picked: with one to three daily counts there is no
trend to fit, and on the practice snapshots they proved unpredictable
and displaced steady growers.

Games are ranked by predicted-30-days / visits-still-needed and kept
while that ratio is at least 0.5. How many to list depends on the week
the snapshot comes from, read off the snapshot itself: the median slope
of eligible games and the drift of established games tell a viral week
(list 10) from a normal week (6), a quiet week (3) and a week where
nothing breaks out (list nothing — any pick would score 0 there).

## Run it

```sh
python3 main.py /input/<case>.in /output/<case>.out
```

With no arguments it reads the single case mounted in `/input` and
writes the answer to `/output`. Pure Python 3 standard library,
deterministic (ties break on the game id), no network, well inside the
2-second cap. It handles the brief's short example (7 daily counts, no
creator field) as well as the full 14-count rows.

## Practice results

On the kit's 13 public examples (grade-local): 12 of 13 pass the 0.4
bar, 92 of 100 dev points — the only miss is one quiet week where a
breakout came from a game that was flat at the snapshot.
