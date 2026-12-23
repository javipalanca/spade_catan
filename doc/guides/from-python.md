# From Python

Everything that the console does is a function or an agent that you can use in your programs.

## A game

```python title="my_games.py"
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

- [`play_game`](../reference/games.md#spade_catan.play_game) plays a game and returns its result. It needs an XMPP
  server: `embedded_xmpp_server=True` starts one.
- [`player_factory`](../reference/games.md#spade_catan.player_factory) takes the same as `--players`, also
  `"my_player.py:Builder"`.
- `watchers` are the spectators. Boards go on after the game, so that somebody can look at them: stop them.

## Compare

```python title="my_comparison.py"
import spade

from spade_catan import player_factory
from spade_catan.compare import compare_players


async def main():
    kinds = [player_factory("heuristic"), player_factory("reactive")]
    standings = await compare_players(kinds, games=4, vps_to_win=5)
    print(standings.table())
    for kind in standings.summary():
        print(kind["style"], kind["wins"], kind["low"], kind["high"])


if __name__ == "__main__":
    spade.run(main(), embedded_xmpp_server=True)
```

The arguments of `play_game` can be used too, so you can study the effect of any of them.

## A spectator

To do something with what happens, override the methods of a
[`SpectatorAgent`](../reference/agents.md#spade_catan.SpectatorAgent):

```python title="robberies.py"
import spade

from spade_catan import SpectatorAgent, play_game, player_factory


class Police(SpectatorAgent):
    """Tells only the robberies."""

    def on_step(self, body):
        (color, kind, value), _ = body["record"]
        if kind == "MOVE_ROBBER" and value[1]:
            self.tell(f"turn {body['turn']}: {color} robs {value[1]}")


async def main():
    players = [player_factory("heuristic"), player_factory("reactive")]
    await play_game(players, seed=3, vps_to_win=6, watchers=[Police])


if __name__ == "__main__":
    spade.run(main(), embedded_xmpp_server=True)
```

[What the referee tells](../reference/messages.md#what-the-referee-tells) has the content of `body`.

## The page

```python title="my_lobby.py"
import spade

from spade_catan import LobbyAgent, player_factory


async def main():
    kinds = {name: player_factory(name) for name in ("bdi", "heuristic", "random")}
    lobby = LobbyAgent("lobby@localhost", "secret", kinds, web_port=8000)
    await lobby.start()
    await spade.wait_until_finished(lobby)


if __name__ == "__main__":
    spade.run(main(), embedded_xmpp_server=True)
```
