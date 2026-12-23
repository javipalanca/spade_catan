# Reference

To look things up. The [guides](../guides/how-it-works.md) explain how to use them.

| Page | What it has |
| --- | --- |
| [Command line](cli.md) | Every command and option of `spade-catan`. |
| [Actions](actions.md) | What a player can do, and the format of each move. |
| [GameView](game-view.md) | What a player knows about the game. |
| [Players and strategies](players.md) | `Strategy`, `Offer`, `PlayerAgent`, `BDIPlayer`, `LLMPlayer`, `HumanPlayer`. |
| [Games](games.md) | `play_game`, `player_factory`, `GameConfig`, `GameResult`, comparisons and saved games. |
| [Agents](agents.md) | `RefereeAgent`, `SpectatorAgent`, `BoardAgent`, `LobbyAgent`. |
| [Messages](messages.md) | What the agents say to each other, to write one from scratch. |
| [HTTP](http.md) | The addresses of the web pages, to use them from another program. |

The classes and functions are generated from their docstrings. Those of the public API can be imported from
`spade_catan`.

Colors are `"RED"`, `"BLUE"`, `"ORANGE"` and `"WHITE"`. Amounts of cards are five numbers, always in this order: wood,
brick, sheep, wheat and ore.
