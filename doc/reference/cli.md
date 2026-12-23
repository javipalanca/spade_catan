# Command line

```text
spade-catan [--port N] [--verbose] COMMAND [options]
```

| Command | What it does |
| --- | --- |
| [`play`](#play) | A whole game in this process, with its own XMPP server. |
| [`compare`](#compare) | Many games, to see who plays better. |
| [`web`](#web) | A page to launch and compare games. |
| [`view`](#view) | A saved game: its table, its page, its CSV files. |
| [`referee`, `player`, `board`](#referee-player-and-board) | One agent, to spread a game over processes or machines. |

`spade-catan COMMAND --help` has the summary. These two go **before** the command:

| Option | By default | |
| --- | --- | --- |
| `--port N` | 5222 | The port of the XMPP server. `play`, `compare` and `web` start one, that also uses the port 47 above. |
| `--verbose` | | Tells the errors of the players. |

```bash
spade-catan --port 6000 --verbose play --players bdi,random
```

## Players

`--players` takes from 2 to 4 kinds, separated by commas and without spaces. They can be repeated and mixed:

| Write | And sits |
| --- | --- |
| `random` | any legal action |
| `reactive` | condition-action rules, without goals or memory |
| `heuristic` | picks something to build and does what brings it closer |
| `bdi` | an AgentSpeak agent that commits to its intentions |
| `bdi:FILE.asl` | the same, with [your program](../guides/bdi.md) |
| `llm`, `llm:MODEL` | [a language model](../guides/language-models.md) |
| `human` | [you](../guides/play-yourself.md), in the page: it needs `--web` |
| `FILE.py:CLASS` | [your own agent](../getting-started/first-agent.md) |
| `MODULE:CLASS` | your own agent, in a package or in the current folder |

The first is RED, and then BLUE, ORANGE and WHITE. The engine draws who starts.

## The rules

`play`, `compare` and `referee` share them:

| Option | By default | |
| --- | --- | --- |
| `--vps N` | 10 | Points to win, from 3 to 20. |
| `--seed N` | random | The board and the dice. `random` and `llm` still choose differently each time. |
| `--trades N` | 3 | How many deals a player may bring to the referee in a turn. |
| `--no-trade` | | Forbids the trades between players. The bank stays open. |
| `--think SECONDS` | [it depends](#time) | Time for each decision. |

### Time

| Who plays | A decision | An offer |
| --- | --- | --- |
| by default | 5 seconds | 1 second |
| with an `llm` | 120 seconds | 40 seconds |
| with a `human` | 1 hour | 1 minute |
| with `--think N` | N seconds | a third of N |

## play

```bash
spade-catan play --players bdi,heuristic,reactive,random --seed 7 --vps 8 --web
```

[The rules](#the-rules), and:

| Option | By default | |
| --- | --- | --- |
| `--players LIST` | `bdi,heuristic,reactive,random` | [Who plays](#players). |
| `--games N` | 1 | Plays several, one after another. |
| `--watch` | | Tells the game in the terminal. |
| `--web [PORT]` | 8000 | Shows [the board](../guides/board.md) in the browser, until ++ctrl+c++. |
| `--replay FILE.html` | | Saves the board as a page that works without a server. |
| `--export FILE.json` | | [Saves the game](../guides/saved-games.md) and its statistics. |

`--web`, `--replay` and `--export` can be used together, but for one game only.

## compare

```bash
spade-catan compare --players bdi,heuristic,reactive,random --games 40 --csv games.csv
```

[The rules](#the-rules), and:

| Option | By default | |
| --- | --- | --- |
| `--players LIST` | `bdi,heuristic,reactive,random` | [Who plays](#players). |
| `--games N` | 40 | How many. |
| `--csv FILE` | | Saves one row per player and game. |

[Compare players](../guides/compare.md) explains the result.

## web

```bash
spade-catan web --agents my_player.py:Builder,bdi:settler.asl
```

[The page](../guides/web-page.md) to launch games. The rules are chosen in it.

| Option | By default | |
| --- | --- | --- |
| `--web PORT` | 8000 | The port of the page. |
| `--agents LIST` | | Your own players, separated by commas, to choose them in the page. |
| `--workshop [FOLDER]` | `my_agents` | Opens [the workshop](../guides/workshop.md), to write agents in the page. Without this option it is closed. |
| `--at-once N` | 2 | Games played at the same time. The others wait for their turn. |

## view

```bash
spade-catan view game.json                       # the table of players
spade-catan view game.json --replay game.html    # the page again
spade-catan view game.json --csv tables/         # one CSV file per table
```

It opens what `--export` saved, or what **Save the game** downloaded.

## referee, player and board

For [one agent per process](../guides/distributed.md):

```text
spade-catan referee JID PASSWORD PLAYER_JID PLAYER_JID...
spade-catan player JID PASSWORD REFEREE_JID --kind KIND
spade-catan board JID PASSWORD REFEREE_JID
```

| Option | Of | |
| --- | --- | --- |
| `--kind KIND` | `player` | One of [the players](#players). |
| `--board JID` | `referee`, `player` | The board that may see the cards of everybody, or how this player reasons. |
| `--web PORT`, `--replay`, `--export` | `board` | As in `play`. |
| `--think SECONDS` | `referee`, `player` | Give the same to all. |

`referee` also takes [the rules](#the-rules).

## Language models

For `play`, `compare`, `web` and `player`:

| Option | Variable | |
| --- | --- | --- |
| `--llm-model NAME` | `SPADE_LLM_MODEL` | The model of the players that are just `llm`. |
| `--llm-url URL` | `SPADE_LLM_BASE_URL` | The address of its API, if it is not the usual one. |
