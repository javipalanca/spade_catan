# Compare players

A game of Catan is won with strategy and with luck, so one game says little. `compare` plays many:

```bash
spade-catan compare --players bdi,heuristic,reactive,random --games 60 --seed 1
```

```text
player     wins   (95% interval)  points  trades  failures  ms/decision
heuristic   45%   ( 33% –  58%)     8.3     2.9       0.0          1.2
bdi         40%   ( 29% –  53%)     7.8     1.8       0.0          1.9
reactive    15%   (  8% –  26%)     6.7     0.0       0.0          0.9
random       0%   (  0% –   6%)     2.5     0.0       0.0          0.8
60 games of 4 players (25% of wins would be luck)
```

These 60 games took about a minute. Yours will not be identical, because `random` does not follow the seed.

| Column | |
| --- | --- |
| `wins` | The games that it won, of those that it played. |
| `95% interval` | Where its real percentage of wins probably is. |
| `points`, `trades` | On average, per game. The trades are those that it proposed. |
| `failures` | Decisions, per game, that the referee had to take for it. |
| `ms/decision` | How long it thinks. |

To be fair, the players change color in each game, and the engine draws who starts.

## Who is better?

**Look at the intervals, not only at the wins.**

- Those of `heuristic` (33% – 58%) and `reactive` (8% – 26%) do not touch: `heuristic` is better in this table.
- Those of `heuristic` and `bdi` overlap almost completely: these games do not say which one is better.

With more games the intervals shrink, but slowly: to halve them you need four times as many. If two players are close,
seat only them, so that the others add no noise:

```bash
spade-catan compare --players bdi,heuristic --games 200
```

!!! tip "Things that spoil a comparison"
    - **Failures.** If a player has them, you are comparing the referee too. See the errors with `--verbose` first.
    - **The table.** Who wins depends on the rivals: a player may be the best against `random` and not against `bdi`.
    - **Choosing after looking.** If you try twenty variants with the same games, one will look good by chance. Play the
      best one again with another `--seed`.

## Experiments

Change one thing each time. For example, is it worth trading?

```bash
spade-catan compare --players bdi,heuristic --games 100 --seed 5
spade-catan compare --players bdi,heuristic --games 100 --seed 5 --no-trade
```

`--csv` saves one row per player and game, for your own analysis:

```bash
spade-catan compare --players bdi,heuristic --games 100 --csv games.csv
```

```python title="analyse.py"
import pandas as pd

games = pd.read_csv("games.csv")
print(games.groupby("style")[["won", "points", "turns", "trades"]].mean())
```

Two players of the same kind count together, and your own classes count by their name. The page of
[`spade-catan web`](web-page.md) also compares, and [from Python](from-python.md#compare) you can do any other
experiment.
