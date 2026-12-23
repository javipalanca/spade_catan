# API reference

What `from spade_catan import ...` offers. Colors are `"RED"`, `"BLUE"`, `"ORANGE"` and
`"WHITE"`; resources, always in this order, `WOOD`, `BRICK`, `SHEEP`, `WHEAT`, `ORE`.

- To write players: [`Strategy`](#strategy), [`GameView`](#gameview), [actions](#actions),
  [`Offer`](#offer), [`PlayerAgent`](#playeragent), [`BDIPlayer`](#bdiplayer),
  [`LLMPlayer`](#llmplayer)
- To play: [`play_game`](#play_game), [`player_factory`](#player_factory),
  [`GameResult`](#gameresult), [`GameConfig`](#gameconfig), [`compare_players`](#compare_players)
- To watch: [`BoardAgent`, `SpectatorAgent`](#spectatoragent-and-boardagent),
  [`RefereeAgent`](#refereeagent), [`LobbyAgent`](#lobbyagent), [saved games](#saved-games)

## Strategy

How a player thinks. Only `choose_action` is mandatory.

| Member | |
|---|---|
| `choose_action(view, actions)` | returns one of `actions` |
| `propose_trade(view)` | in my turn, an `Offer` or `None`. Asked before each `choose_action` in which trading is possible |
| `answer_offer(view, offer, proposer)` | the same offer (accept), another (counter-offer) or `None` (refuse) |
| `choose_proposal(view, proposals)` | the color whose proposal I take, or `None`. `proposals` maps colors to offers |
| `note(kind, text)` | explains the decision being taken. `kind` is any word, shown beside the text; the page highlights `goal`, `intention`, `plan`, `action` and `error` |
| `style` | the name of this kind of player; by default, that of the class |

`RandomStrategy`, `ReactiveStrategy` and `HeuristicStrategy` are strategies.

## GameView

What a player knows. It is read-only, and new in each decision.

| Member | |
|---|---|
| `color`, `opponents` | mine, and a list with the others |
| `hand` | my cards: five amounts |
| `points` | mine, with the victory cards that nobody else sees |
| `public_points(color)` | those that everybody sees |
| `rivals()` | color → (points, cards in hand, length of its road, knights played) |
| `vps_to_win`, `turn`, `has_rolled` | |
| `available(piece)` | pieces that I have left of `"ROADS"`, `"SETTLEMENTS"` or `"CITIES"` |
| `development_cards_left` | in the deck |
| `buildings` | node → (color, `"SETTLEMENT"` or `"CITY"`) |
| `free_nodes` | where the distance rule allows a settlement, whoever builds it |
| `settlement_spots` | those that my roads reach |
| `production(node)` | resource → probability of getting it in each roll |
| `map` | the `CatanMap` of Catanatron: tiles, ports... It does not change |
| `state` | everything, as the referee sends it: see below |

`spade_catan.view.COSTS` has the cost of `"CITY"`, `"SETTLEMENT"`, `"ROAD"` and
`"DEVELOPMENT_CARD"`, as five amounts. The neighbours of a node are in
`catanatron.models.board.STATIC_GRAPH.neighbors(node)`.

`state` is the JSON of Catanatron, without the secrets of the others. The most useful:
`state["board"]` (`buildings`, `roads`, `robber_coordinate`, `road_lengths`...),
`state["resource_freqdeck"]` (what is left in the bank), `state["current_prompt"]` and
`state["player_state"]`, with keys as `P0_KNIGHT_IN_HAND`, where 0 is the position of the
color in `state["colors"]`.

## Actions

An action is a list `[color, kind, value]`. You never build one: you choose it.

| Kind | Value | Example |
|---|---|---|
| `ROLL` | | `null` |
| `END_TURN` | | `null` |
| `BUILD_SETTLEMENT` | the node | `0` |
| `BUILD_CITY` | the node | `22` |
| `BUILD_ROAD` | its two nodes | `[8, 9]` |
| `BUY_DEVELOPMENT_CARD` | | `null` |
| `PLAY_KNIGHT_CARD` | | `null` |
| `PLAY_YEAR_OF_PLENTY` | the resources to take: two, or one | `["WOOD", "ORE"]` |
| `PLAY_MONOPOLY` | the resource | `"WOOD"` |
| `PLAY_ROAD_BUILDING` | | `null` |
| `MARITIME_TRADE` | four that I pay (`null` if the port asks for fewer), and the one I get | `["WOOD", "WOOD", null, null, "WHEAT"]` |
| `MOVE_ROBBER` | the tile, and whom to rob (or `null`) | `[[0, 0, 0], "RED"]` |
| `DISCARD_RESOURCE` | one card; you are asked for each | `"WOOD"` |

In Python, `null` is `None`. A knight, or a 7, is followed by a `MOVE_ROBBER`. The trades
between players are not here: they are [negotiated](create-an-agent.md#trading).

## Offer

`Offer(give, want)`: two tuples of five amounts, always seen from the player whose turn it
is. It is immutable and can be compared. `str(offer)` is `"1 wood for 1 ore"`. The same
resource cannot be on both sides, and neither side can be empty.

## PlayerAgent

```
PlayerAgent(jid, password, referee, strategy, negotiation_timeout=1.0, mind_readers=())
```

The SPADE agent that plays one game with a strategy, and stops when it ends.
`mind_readers` are the JIDs that are told how it reasons.

| To override | |
|---|---|
| `async decide(view, actions, can_trade)` | `{"action": action}` or `{"trade": trade}` |
| `async answer(offer, proposer)` | as `answer_offer`; the game is in `self.view` |
| `async choose(offer, proposals)` | as `choose_proposal` |

| To use | |
|---|---|
| `await negotiate(offer)` | asks the other players: the agreed trade, or `None` |
| `view`, `color`, `strategy` | the last `GameView`, my color, and the strategy |
| `seats` | color → JID |
| `winner` | when the game has ended |

## BDIPlayer

`BDIPlayer(jid, password, referee, asl=PROGRAM, reasoning_timeout=2.0)`: a `PlayerAgent`
that is also a `BDIAgent` of SPADE-BDI. [Its beliefs and actions](create-an-agent.md#3-a-bdi-agent)
are explained with the program. Override `add_custom_actions(actions)` to add actions, and
use `self.bdi.set_beliefs(name, values)` in `decide` to add beliefs.

## LLMPlayer

`spade_catan.llm_player.LLMPlayer(jid, password, referee, provider)`, with a provider of
SPADE-LLM. It needs the extra `llm`.

## HumanPlayer

A `PlayerAgent` that asks a person. It sends each question to its boards (`mind_readers`,
at least one), and [the page](web-page.md#play-yourself) of a `BoardAgent` answers it. The
messages are [`catan-human`](messages.md#a-person-that-plays-catan-human).

## play_game

```
await play_game(players, seed=None, vps_to_win=10, max_trades_per_turn=3,
                decision_timeout=5.0, negotiation_timeout=1.0, watchers=(), port=5222)
```

Plays a game with all the agents in this process, and returns its `GameResult`. It needs an
XMPP server in `port`: `spade.run(main(), embedded_xmpp_server=True)` starts one.

- `players`: from 2 to 4 factories, functions that are called as
  `make(jid, password, referee, **kwargs)` and return a `PlayerAgent`. A subclass with
  that constructor is one.
- `watchers`: factories of spectators, called in the same way. The boards see the
  cards and the reasoning of everybody, and you have to stop them.

## player_factory

`player_factory(kind, model=None, base_url=None)`: the factory of
[anything that `--players` takes](configure-a-game.md#the-players), also `FILE.py:CLASS`.
Raises `ValueError` if it cannot be.

## GameResult

| Field | |
|---|---|
| `winner` | the color, or `None` if nobody won in 1000 turns |
| `turns` | |
| `points` | color → points |
| `players` | color → counters: `decisions`, `trades` (those it proposed), `trades_refused`, `trades_illegal`, `timeouts`, `illegal`, `seconds` |
| `stats` | the sum of those counters, without `seconds` |
| `styles` | color → kind of player |

## GameConfig

`GameConfig(players, vps=10, seed=None, trades=3, think=None)`: what can be chosen of a
game, the same for the console and the web page. `players` are kinds, as in `--players`.
Raises `ValueError` if something is not possible. `game_options()` are the arguments for
`play_game` (without players or seed), `command()` the line of the console, and
`to_json()` a dict.

## compare_players

`await spade_catan.compare.compare_players(players, games, seed=0, progress=..., standings=None, **options)`:
plays `games` games, with the `options` of `play_game`, and returns `Standings`: `.table()`
is the text, `.summary()` a list with a dict per kind of player, `.rows()` a list of dicts, one per player and game, and `.csv()` the same.

## SpectatorAgent and BoardAgent

`SpectatorAgent(jid, password, referee, tell=print)` follows a game and tells it line by
line. To do something else, override `on_before(body)`, `on_step(body)` and
`on_after(body)`, with [the messages of the referee](messages.md#what-the-referee-tells).

`BoardAgent(..., web_port=None)` is the one with the web page. `snapshot()` gives the
whole game as a dict, `replay()` the page with the game inside, and `stats`
its tables, once it has ended. If a person plays in it, `human` is its JID and `visible()`
is the `snapshot()` without what that person must not see: it is what the page receives.

## RefereeAgent

```
RefereeAgent(jid, password, players, spectators=(), hand_viewers=(), seed=None,
             vps_to_win=10, decision_timeout=5.0, join_timeout=30.0, max_trades_per_turn=3)
```

`players` maps colors to JIDs. Only `hand_viewers`, some of the spectators, see the cards
of everybody. At the end, `result` is the `GameResult` (without `styles`).

## LobbyAgent

`LobbyAgent(jid, password, kinds, web_port=8000, at_once=2, keep=20)`: the agent of
[the web page](web-page.md). `kinds` maps the names that can be chosen to their factories.
`launch(config, games=None)` launches a `GameConfig` from Python, and `stop_runs()` stops
everything.

## Saved games

| Function | |
|---|---|
| `save_game(snapshot, path)` | saves a finished game as JSON |
| `load_game(path)` | reads it, also if it was saved in the page |
| `save_tables(stats, folder)` | one CSV file per table |
| `game_stats(snapshot)` | calculates the tables |

The file has `format` (`"spade-catan-game"`), `version`, `layout` (the board), `frames`
(every step), `result`, `styles` and `stats`. The tables of `stats` are lists of rows:

| Table | One row per |
|---|---|
| `players` | player, with everything it did |
| `timeline` | turn and player: points, cards, buildings |
| `production` | player and resource: cards that the dice gave |
| `dice` | total: times that it came out, and expected |
| `trades` | trade between players |

```
import pandas as pd
from spade_catan import load_game

timeline = pd.DataFrame(load_game("game.json")["stats"]["timeline"])
timeline.pivot(index="turn", columns="player", values="points").plot()
```
