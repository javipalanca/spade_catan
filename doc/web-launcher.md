# Study: launching from the web

**Status: a study. Nothing of this page is implemented yet.**

Today the page only shows a game that was launched from the console. The aim is to
configure and launch everything from the page too, *without the console losing anything*:
it must still be possible to launch everything with parameters.

## Is it possible?

Yes, with what there is. A throwaway prototype (an agent whose web page starts games with
a POST) showed:

| Question | Answer |
|---|---|
| Can a process play many games, one after another? | Yes: `play_game` already gives new JIDs to each game |
| And at the same time? | Yes. With 1, 2 and 4 games of four players they took 1.4, 4.0 and 5.9 s, without a single timeout |
| Does the web answer meanwhile? | Yes: the slowest request took 0.2 s |
| Does the page of the board need changes to live in `/games/ID/`? | No: it asks for its data with a relative address |
| Can a game be cancelled? | **Not yet**: if `play_game` is cancelled, its agents stay alive. It has to stop them |
| Can `spade.web` serve it? | Yes, with `GET` and `POST` (it has no `DELETE`) |

They are single measures in one machine, enough to see that it is viable and no more.

## Proposal

```bash
spade-catan web                                         # not implemented
spade-catan web --agents my_player.py:Builder,bdi:settler.asl
```

A new `LobbyAgent`, that lives as long as the process, with a page where you can:

1. **Configure**: who sits in each place, points to win, seed, trades and time to think.
2. **Launch and watch**: each game has its own address, and the board that exists now.
3. **Compare**: the same players in many games, with the table filling up as they end.
4. **Open** a saved game, and go back to those of this session.

The page would show **the console command equivalent** to what is chosen. It teaches the
console, and makes any game repeatable.

### One configuration for both

So that console and web cannot drift apart, both would build the same object, `GameConfig`
(players, points, seed, trades, times), with its validation in one place. The console
creates it from its arguments and the web from its JSON. A test would check that every
option of `play` is in both.

### Routes

| | |
|---|---|
| `GET /` | the page |
| `GET /options` | the kinds of player and the limits, for the form |
| `POST /games` | launches one: receives a `GameConfig`, returns its address |
| `GET /games` | those of this session, with their state |
| `GET /games/ID/`, `GET /games/ID/game` | the board and its data, as now |
| `POST /games/ID/stop` | cancels it |
| `POST /comparisons`, `GET /comparisons/ID` | the same with many games |

## Your own agents

They must be available in the page as well, but **the page must not accept the path of a
file**. Loading an agent runs its code: with a text field, any web that you visit while
the program is open could try to run something in your computer.

So the agents are given when the program starts, with `--agents`, and the page lets you
choose among them. To upload or to edit agents in the browser would need to isolate their
code, and is out of this proposal.

## Risks

| Risk | Answer |
|---|---|
| Another web page sends requests to `localhost` | Accept only JSON, and check `Host` and `Origin` |
| Somebody in the network launches games | Listen only on `localhost`, as now |
| Language models cost money | Keys stay in the environment and never go to the browser; models are given at the start, as the agents |
| Too many games | A limit at once (2, for instance), and a queue |
| A slow strategy freezes the page, as it shares the process | Warn of it. If it is a problem, a process per game |
| Memory | Forget the oldest games: keep 20, for instance |

## In what order

1. `GameConfig`, and `play_game` cleaning up when it is cancelled. The console does not
   change.
2. `spade-catan web`: form, launch, watch, stop, and the equivalent command.
3. Comparisons.
4. Open saved games.

Steps 1 and 2 are already useful by themselves. What it is **not** advisable to bring to
the web is spreading agents over several machines: each one needs its own terminal
anyway.

Playing yourself against the agents would come later, and this makes it easier: you would
be one more kind of player in the form.
