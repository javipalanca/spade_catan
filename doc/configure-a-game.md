# Configure a game

Everything can be launched from the console, and all but the last line of this table also
from [a web page](web-page.md). `spade-catan COMMAND --help` has the summary.

| Command | What it does |
|---|---|
| [`play`](#play) | a whole game in this process, with its own XMPP server |
| [`compare`](#compare) | many games, to see who plays better |
| [`view`](#view) | a saved game: its table, its page, its CSV files |
| [`web`](web-page.md) | a page to launch and compare games: `--agents`, `--at-once` |
| [`referee`, `player`, `board`](#one-agent-per-process) | one agent, to spread a game over processes or machines |

These go **before** the command: `--port` (of XMPP, 5222 by default; `play` and `compare`
also use the port 47 above) and `--verbose`, which tells the errors of the players.

```bash
spade-catan --port 6000 --verbose play --players bdi,random
```

## The players

`--players` takes from 2 to 4, separated by commas and without spaces. They can be
repeated and mixed:

| Write | And sits |
|---|---|
| `random` | any legal action |
| `reactive` | condition-action rules, without goals or memory |
| `heuristic` | picks something to build and does what brings it closer |
| `bdi` | an AgentSpeak agent that commits to its intentions |
| `bdi:FILE.asl` | the same, with your program |
| `llm`, `llm:MODEL` | [a language model](#language-models) |
| `human` | [you](web-page.md#play-yourself), in the page: it needs `--web` |
| `FILE.py:CLASS` | [your own agent](create-an-agent.md) |
| `MODULE:CLASS` | your own agent, in a package or in the current folder |

The first is RED, and then BLUE, ORANGE and WHITE. The engine draws who starts.

## play

```bash
spade-catan play --players bdi,heuristic,reactive,random --seed 7 --vps 8 --web
```

| Option | By default | |
|---|---|---|
| `--players LIST` | `bdi,heuristic,reactive,random` | who plays |
| `--vps N` | 10 | points to win, from 3 to 20 |
| `--seed N` | random | the board and the dice. `random` and `llm` still choose differently each time |
| `--trades N` | 3 | how many deals a player may bring to the referee in a turn |
| `--no-trade` | | forbids trades between players (the bank stays open) |
| `--think SECONDS` | 5, 120 with an `llm`, 3600 with a `human` | time for each decision. A negotiation waits for the answers a third of it (else 1, 40 or 60 seconds) |
| `--games N` | 1 | plays several, one after another |
| `--watch` | | tells the game in the terminal |
| `--web [PORT]` | 8000 | shows the board in the browser, until Ctrl+C |
| `--replay FILE.html` | | saves the board as a page that works without a server |
| `--export FILE.json` | | saves the game and its statistics |

`--web`, `--replay` and `--export` can be used together, but for one game only.

## compare

```bash
spade-catan compare --players bdi,heuristic,reactive,random --games 40 --csv games.csv
```

Plays many games changing the colors, and shows the wins of each kind of player with the
95% interval. It takes `--players`, `--games` (40), `--csv FILE` (one row per player and
game), `--seed`, `--vps`, `--trades`, `--no-trade` and `--think`, as in `play`.

Two players of the same kind count together. Your own classes count by their name.

## view

```bash
spade-catan view game.json                       # the table of players
spade-catan view game.json --replay game.html    # the page again
spade-catan view game.json --csv tables/         # one CSV file per table
```

It opens what `--export` saved, and also what the button *Save the game* of the page
downloads. [The format](api.md#saved-games) is JSON.

## Language models

They need an extra, `uv sync --extra llm` or `pip install -e ".[llm]"`, and a model by its
[LiteLLM name](https://docs.litellm.ai/docs/providers):

```bash
spade-catan play --players llm,bdi --llm-model ollama/llama3.2 --web
spade-catan compare --players llm:openai/gpt-4o-mini,llm:ollama/llama3.2 --games 10
```

| Option | Variable | |
|---|---|---|
| `--llm-model NAME` | `SPADE_LLM_MODEL` | the model of the players that are just `llm` |
| `--llm-url URL` | `SPADE_LLM_BASE_URL` | the address of its API, if it is not the usual one |

The API key goes in the variable of its provider, as `OPENAI_API_KEY`. A model is asked
dozens of times per game: mind the time and the cost.

## One agent per process

The agents can run in several processes or machines, and talk through an XMPP server. For
a test, SPADE brings one. Each line goes in its own terminal:

```bash
spade run --memory
spade-catan board screen@localhost pw ref@localhost --web 8000
spade-catan player red@localhost pw ref@localhost --kind bdi --board screen@localhost
spade-catan player blue@localhost pw ref@localhost --kind my_player.py:Builder --board screen@localhost
spade-catan referee ref@localhost pw red@localhost blue@localhost --board screen@localhost
```

- The arguments of `player` and `board` are their JID, their password and the JID of the
  referee. Those of `referee` are its JID, its password and the JIDs of the players.
- **The referee waits 30 seconds** for the players. The board has to be running before the
  referee starts.
- `--board JID` is optional. In `referee` it lets that board see the cards of everybody; in
  `player`, how it reasons. The board does not show the negotiations, which are private
  between processes, only the trades that were made.
- `referee` takes `--seed`, `--vps`, `--trades`, `--no-trade` and `--think`; `player` takes
  `--kind`, `--think` and the options of the models. Give the same `--think` to all. With
  an `llm`, use `--think 120`: here nobody else knows that it plays. With a `human`, which
  needs `--board`, use `--think 600`, and it plays in the page of that board.
- For another server use its JIDs, as `red@example.com`, with accounts that exist there.

## From Python

`play` is a function too:

```python
# my_games.py
import spade

from spade_catan import BoardAgent, play_game, player_factory, save_game

boards = []


def board(*args, **kwargs):
    boards.append(BoardAgent(*args, **kwargs))
    return boards[-1]


async def main():
    result = await play_game(
        [player_factory("bdi"), player_factory("reactive")],
        seed=7,
        vps_to_win=6,
        watchers=[board],
    )
    print(result.winner, result.points, result.stats["trades"])
    save_game(boards[0].snapshot(), "game.json")
    await boards[0].stop()


if __name__ == "__main__":
    spade.run(main(), embedded_xmpp_server=True)
```

[Its arguments](api.md#play_game) are the options of the console.
