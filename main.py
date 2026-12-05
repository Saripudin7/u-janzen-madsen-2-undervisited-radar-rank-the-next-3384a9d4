#!/usr/bin/env python3
"""Undervisited Radar: rank the games most likely to pass 100k visits.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) and writes
{"ranked": [game ids, likeliest first, at most 10]}.

Approach, fitted on the kit's 12 public practice snapshots:

* A breakout needs visits + next-30-days >= 100_000, so a game must
  grow a lot after the snapshot.  The games that do are the ones whose
  daily visits already rise smoothly: a log-linear fit of the 14 daily
  counts gives a slope, and the R^2 of that fit separates genuine steady
  growers (smooth exponential rise) from one-day spikes (which fade) and
  from flat or fading games.
* The level is the median of the last 7 daily counts, not the mean of
  the last 3: a single spike day would inflate the mean and promote
  exactly the games that crash the next day.
* Predicted 30-day visits = 30 * level * exp(16 * slope * R^2),
  with the slope capped at 0.25/day.  Quality (favorites share and
  session length) multiplies the prediction: games people favorite and
  stay in keep growing longer.
* Fresh launches (3 or fewer days with visits) are deliberately not
  picked: with one to three daily counts there is no trend to fit, and
  on the practice snapshots scoring them from their favorites share
  displaced steady growers and lowered the total score, so they stay
  out of the list.
* Games are ranked by predicted-30-days / visits-still-needed and
  only kept while that ratio is at least 0.5.
* How many to list depends on the week the snapshot comes from, read
  off the snapshot itself: the median slope of eligible games and the
  drift of established games (visits >= 25k) tell a viral week (list
  10) from a normal week (6), a quiet week (3) and a week where
  nothing breaks out (list nothing: any pick would score 0 there).

Pure standard library, deterministic: ties break on the game id, no
randomness, no clock, no network.  Handles the brief's short example
(7 daily counts, no creator field) as well as the full 14-count rows.
"""

import json
import math
import os
import sys

TARGET = 100_000
ELIGIBLE_BELOW = 25_000
GROWTH_K = 16.0
SLOPE_CAP = 0.25
KEEP_RATIO = 0.5


def median(values):
    vals = sorted(values)
    n = len(vals)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return float(vals[mid])
    return (vals[mid - 1] + vals[mid]) / 2.0


def log_slope_r2(daily):
    """Least-squares slope and R^2 of log(daily) over the nonzero days."""
    xs = []
    ys = []
    for i, v in enumerate(daily):
        if v > 0:
            xs.append(float(i))
            ys.append(math.log(float(v)))
    if len(xs) < 3:
        return 0.0, 0.0
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0.0:
        return 0.0, 0.0
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (my + slope * (x - mx))) ** 2 for x, y in zip(xs, ys))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0.0 else 0.0
    return slope, r2


def quality_multiplier(fav_share, session_min):
    """Staying power: favorites share and session length, both clamped."""
    q = 0.5 + 8.0 * max(fav_share - 0.03, 0.0)
    if q < 0.5:
        q = 0.5
    if q > 1.5:
        q = 1.5
    s = 0.7 + 0.03 * (session_min - 10.0)
    if s < 0.7:
        s = 0.7
    if s > 1.3:
        s = 1.3
    return q * s


def game_ratio(game):
    """Predicted 30-day visits divided by the visits still needed."""
    daily = game.get("daily_visits") or []
    visits = game.get("visits") or 0
    need = TARGET - visits
    if need <= 0:
        return 0.0
    level = median(daily[-7:])
    if level <= 0.0:
        return 0.0
    fav_share = (game.get("favorites") or 0) / visits if visits > 0 else 0.0
    # Fresh launches (3 or fewer days with visits) have no usable trend
    # and their level above is 0, so they score 0 here and stay out:
    # on the practice snapshots they proved unpredictable and picking
    # them displaced steady growers.
    slope, r2 = log_slope_r2(daily)
    if slope <= 0.0:
        return 30.0 * level * 0.9 / need
    slope = min(slope, SLOPE_CAP)
    if r2 < 0.0:
        r2 = 0.0
    if r2 > 1.0:
        r2 = 1.0
    mult = math.exp(GROWTH_K * slope * r2)
    mult *= quality_multiplier(fav_share, game.get("avg_session_min") or 0.0)
    return 30.0 * level * mult / need


def week_limit(games):
    """How many picks this snapshot's week can support (0, 3, 6 or 10)."""
    eligible = [g for g in games if (g.get("visits") or 0) < ELIGIBLE_BELOW]
    established = [g for g in games if (g.get("visits") or 0) >= ELIGIBLE_BELOW]
    if not eligible:
        return 0
    slopes = []
    fast = 0
    for g in eligible:
        slope, _ = log_slope_r2(g.get("daily_visits") or [])
        slopes.append(slope)
        if slope > 0.1:
            fast += 1
    med_slope = median(slopes)
    frac_fast = fast / len(eligible)
    est_first = 0.0
    est_last = 0.0
    for g in established:
        daily = g.get("daily_visits") or []
        est_first += sum(daily[:3])
        est_last += sum(daily[-3:])
    est_ratio = est_last / est_first if est_first > 0 else 1.0
    if med_slope < -0.011 and est_ratio < 0.93:
        return 0  # a week where nothing breaks out: an empty list scores 1
    if med_slope > 0.017:
        return 10  # viral week: more breakouts than the list can hold
    if frac_fast >= 0.15:
        return 6  # normal week
    return 3  # quiet week: only a couple of breakouts to find


def solve(snapshot):
    games = snapshot.get("games") or []
    limit = week_limit(games)
    if limit == 0:
        return []
    scored = []
    for game in games:
        visits = game.get("visits") or 0
        if visits >= ELIGIBLE_BELOW:
            continue
        gid = game.get("id")
        if not isinstance(gid, str):
            continue
        ratio = game_ratio(game)
        if ratio >= KEEP_RATIO:
            scored.append((ratio, gid))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _, gid in scored[:limit]]


def find_paths(argv):
    """Input/output paths: argv, else the single case mounted in /input."""
    if len(argv) >= 3:
        return argv[1], argv[2]
    input_dir = "/input"
    output_dir = "/output"
    names = []
    try:
        names = sorted(n for n in os.listdir(input_dir) if n.endswith(".in"))
    except OSError:
        names = []
    if names:
        stem = names[0][:-3]
        return os.path.join(input_dir, names[0]), os.path.join(output_dir, stem + ".out")
    return None, None


def main(argv):
    in_path, out_path = find_paths(argv)
    if in_path is None:
        data = sys.stdin.read()
        snapshot = json.loads(data) if data.strip() else {"games": []}
        sys.stdout.write(json.dumps({"ranked": solve(snapshot)}) + "\n")
        return 0
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    answer = {"ranked": solve(snapshot)}
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(answer) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
