# spade_catan

Settlers of Catan played by [SPADE](https://github.com/javipalanca/spade) agents that
negotiate with each other. [Catanatron](https://github.com/bcollazo/catanatron) only
provides the rules: every decision is made by an agent, and every trade is agreed
between agents.

## Try it

```bash
pip install -e ".[dev]"     # or `uv pip install`, faster: pip is slow to resolve SPADE's dependencies
spade-catan play --web                  # the board in http://localhost:8000
spade-catan play --replay game.html     # the same page, with the game saved inside
spade-catan play --watch                # told in the terminal
spade-catan play --players bdi,bdi,reactive,random --web
spade-catan compare --players bdi,heuristic,reactive,random --games 40
pytest
```

`play` runs every agent in one process, where SPADE delivers messages in memory. To
send them through XMPP, run each agent in its own process (or machine: use the JIDs of
your server). The referee waits 30 seconds for the players:

```bash
spade run --memory
spade-catan referee ref@localhost pw red@localhost blue@localhost
spade-catan player red@localhost pw ref@localhost
spade-catan player blue@localhost pw ref@localhost --kind bdi
```

## The agents

- **`RefereeAgent`**: the only one with the game. It asks whose turn it is, checks the
  answer and tells everybody what happened. Each player receives its own hand and what
  is public. For who does not answer in time, or answers something illegal, it plays a
  default action.
- **`PlayerAgent`**: decides with a `Strategy` and trades with the other players.
- **`SpectatorAgent`**: tells the game.
- **`BoardAgent`**: a spectator with a web page, served by SPADE's own web server. A
  game lasts a few seconds, so the page plays it at the speed you choose. It also shows
  the negotiations, which it can only overhear from players in its own process.

## The players

| Kind | How it decides |
|---|---|
| `random` | Any legal action |
| `reactive` | The first condition-action rule that applies: no goals, no memory |
| `heuristic` | Chooses what to build *in each decision*, and does what brings it closer |
| `bdi` | Beliefs, desires and intentions, in AgentSpeak: [`bdi_player.asl`](spade_catan/bdi_player.asl), run by [SPADE-BDI](https://github.com/javipalanca/spade_bdi). It *commits* to what it wants to build until it is done or impossible, or something else can be built at once |
| `llm` | Asks a language model, through [SPADE-LLM](https://github.com/javipalanca/spade_llm) |

They can all sit at the same table. `bdi`, `heuristic` and `reactive` share the code that
compares *places* (where to build, whom to rob), so the difference between them is how
they decide *what* to do.

For `llm`, install `.[llm]` and give a [LiteLLM](https://docs.litellm.ai/docs/providers)
model, with its API key in the environment. `llm:MODEL` sits several models together:

```bash
spade-catan play --players llm,bdi --llm-model ollama/llama3.2 --web
spade-catan compare --players llm:openai/gpt-4o-mini,llm:ollama/llama3.2 --games 10
```

A model is asked dozens of times per game: mind the time and the cost.

## Read their minds

The page of `--web` and `--replay` shows, for each step, how who decided reached its
decision, and how the others answered its offers. For `bdi` it is the trace of the
AgentSpeak interpreter: the beliefs that changed, the intention it holds, the plans
selected (with their line in the program) and the action. For `llm` it is what the
model says about its reasons, which need not be how it really chose.

The players sit around the board, in the order of play, with their cards, their points and
what they say when they trade; who plays stands out. The referee shows the hands only to
its `hand_viewers` (the board, in `play_game`), never to rivals or other spectators. The
points include the victory point cards that rivals do not see.

In the page, space plays and pauses, and the arrows move one step. `Next trade` jumps to
the next deal, and the lines behind the slider are the points of each player (the green
marks are trades). Hover a player to see only its pieces. As in a map, hold the
wheel of the mouse and move it to tilt and turn the board (or the right button, or
Shift); the wheel zooms, dragging moves, and a double click goes back. The `3D` button,
or the key 3, does it without a mouse. The sea is a WebGL shader: without
WebGL the page draws simple waves, and if the computer is slow it gives up the details by
itself, before the game slows down. `Very fast` plays without
animations, as does a system that asks for reduced motion.

Players only tell this to their `mind_readers` (the board), never to their rivals.

## Statistics

When a game ends, the page offers its statistics: a table of the players, how each one was
turn by turn, the dice, what they gave, and the trades. *Luck* is the cards that the dice
gave to a player minus those expected with its buildings. `Save the game` downloads
everything in one JSON file, and `Save the tables` in CSV. Without the page:

```bash
spade-catan play --export game.json
spade-catan view game.json                       # the table of players
spade-catan view game.json --replay game.html    # the page again
spade-catan view game.json --csv tables/         # one CSV file per table
```

The file has every step of the game, and its tables are lists of rows:

```python
import pandas as pd
from spade_catan import load_game

game = load_game("game.json")
timeline = pd.DataFrame(game["stats"]["timeline"])
timeline.pivot(index="turn", columns="player", values="points").plot()
```

The tables are `players`, `timeline`, `production`, `dice` and `trades` (see
[`stats.py`](spade_catan/stats.py)).

## Compare

`compare` plays many games, changing colors in each one, and gives the wins with their
95% interval: if the intervals of two players overlap widely, play more games before
saying that one is better. `failures` are the decisions that the referee had to take for
them. `--csv FILE` saves every game.

## Trades

A FIPA Contract Net between players, that the referee does not see:

```
player on turn                others                 referee
      | ---- cfp ---------------> |                      |
      | <--- propose / refuse --- |   (a proposal may be a counter-offer)
      | ---- accept-proposal ---> |                      |
      | <--- inform ------------- |                      |
      | ---- the agreed trade --------------------------> |
      |                           | <---- confirm? ----- |
      |                           | ----- agree -------> |   the cards move
```

The referee asks the other side, so nobody can invent a deal. A player may break its
word (`refuse`), and the proposer can see that the trade did not happen.

## Write a player

Subclass `Strategy` (plain functions, no messages):

```python
class Mine(Strategy):
    def choose_action(self, view, actions): ...           # one of actions
    def propose_trade(self, view): ...                    # an Offer, or None
    def answer_offer(self, view, offer, proposer): ...    # accept, counter or None
    def choose_proposal(self, view, proposals): ...       # a color, or None
```

For another BDI player, write another program: `BDIPlayer(..., asl="mine.asl")`. To think
in any other way, override `PlayerAgent.decide()`, which is asynchronous. It
is cancelled if the referee stops waiting (`decision_timeout`: 5 seconds by default, 120 if
an `llm` plays; `--think SECONDS` changes it).

## Limits

- Only the player on turn starts trades, as in the rules, and `heuristic`
  makes one proposal per turn.
- Players remember no reputation yet.
- `--seed` fixes the board and the dice, but not what `random` and `llm` choose.
- Catanatron is pinned to a commit of its `main` branch: the PyPI release (3.2.1) lacks
  `Game.playable_actions`.

GPL-3.0, as Catanatron.

## License

GPL-3.0, as Catanatron. The pictures of the board (tiles, houses, castles and robber) come
from [Noto Emoji](https://github.com/googlefonts/noto-emoji), by Google, under the
[Apache License 2.0](LICENSE-noto-emoji); houses, castles and the robber are modified.
