# Saved games

```bash
spade-catan play --export game.json
```

It is the same file that **Save the game** downloads from [the page](board.md#statistics). It has every step of the game,
how the players reasoned, and its statistics.

## Open it again

```bash
spade-catan view game.json                       # the table of players
spade-catan view game.json --replay game.html    # the page, as when it was played
spade-catan view game.json --csv tables/         # one CSV file per table
```

The page of [`spade-catan web`](web-page.md) opens it too.

## Analyse it

The tables are lists of rows, ready for pandas:

```python title="luck.py"
import pandas as pd

from spade_catan import load_game

game = load_game("game.json")
players = pd.DataFrame(game["stats"]["players"])
print(players[["player", "kind", "points", "luck"]])

timeline = pd.DataFrame(game["stats"]["timeline"])
timeline.pivot(index="turn", columns="player", values="points").plot()
```

| Table | One row per |
| --- | --- |
| `players` | player, with everything it did |
| `timeline` | turn and player: points, cards, buildings |
| `production` | player and resource: cards that the dice gave |
| `dice` | total: times that it came out, and expected |
| `trades` | trade between players |

## The format

It is a JSON object:

| Key | |
| --- | --- |
| `format`, `version` | `"spade-catan-game"`, and the number of the format. |
| `layout` | The board: tiles, ports and nodes. |
| `frames` | Every step: `turn`, `action`, `points`, `players`, `buildings`, `roads`, `robber`, `hands`, `talk` (the negotiations) and `thoughts` (how they reasoned). |
| `result` | How it ended, with the counters of each player. |
| `styles` | Color → kind of player. |
| `stats` | The tables. |

[`save_game`, `load_game` and `save_tables`](../reference/games.md#saved-games) do all this from Python.
