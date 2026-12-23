# Launch from the web page

```bash
spade-catan web
```

Open <http://localhost:8000>. There you can do without the console what
[`play`, `compare` and `view`](configure-a-game.md) do:

- **One game**: seat from 2 to 4 players, choose the rules, and launch. It takes you to the
  board, and *All games* brings you back.
- **Compare players**: the same players in many games. The table fills up as they end, with
  the wins and their 95% interval.
- **Open a saved game**: what `--export` or *Save the game* saved.

Below the form is **the same command for the console**, ready to copy. Every game that you
launch gets a seed, so its command repeats the same board and dice.

What you launch goes on while the program is open, even if you close the page. For each one
you can watch it, stop it, take its options to the form again, or download it: a game as a
web page that needs no program, a comparison as CSV.

## Play yourself

Press **Play yourself**, or choose `human` for one of the seats, and launch. From the
console it is `spade-catan play --players human,bdi,heuristic --web`.

- When it is your turn, *Your turn* lists what you can do. Where to build and where the
  robber goes are chosen on the board, also when it is tilted.
- **Trades**: say what you give and what you want. If several accept, or ask for something
  else, you choose. When they offer you something you can accept, refuse or ask for
  something else. You are not asked about offers that you cannot pay.
- **You see what a player sees**: the cards of the others and how they reason are hidden
  until the end. Then, everything is shown, from the first step.
- You have an hour for each decision and a minute for each offer, or what you write in
  *Seconds to decide* and a third of it. If the time ends, the referee plays for you.

Only one person can play, and not in a comparison. For the others you are one more agent,
a [`HumanPlayer`](api.md#humanplayer).

## Options

| Option | By default | |
|---|---|---|
| `--web PORT` | 8000 | the port of the page |
| `--agents LIST` | | your own players, separated by commas, to choose them in the page |
| `--at-once N` | 2 | games played at the same time. The others wait for their turn |
| `--llm-model NAME`, `--llm-url URL` | | as in [`play`](configure-a-game.md#language-models). With a model, `llm` can be chosen |

`--port` and `--verbose` go before `web`, as always.

## Your own agents

Give them when you start the program:

```bash
spade-catan web --agents my_player.py:Builder,bdi:settler.asl,llm:ollama/llama3.2
```

They appear in the list of players with the others. The page **cannot** load an agent by
the path of its file, on purpose: loading an agent runs its code, and any other web open in
your browser could try to ask for it.

The code is read at the start. If you change it, start the program again.

## Good to know

- **Only for your computer.** The page listens on `localhost`, and rejects the requests that
  come from other webs. It has no users or passwords: do not publish it with a proxy.
- **A game waits for you**, and meanwhile it takes one of the places of `--at-once`. Stop it
  if you leave it.
- **Nothing is kept.** When you close the program its games are gone, and it remembers the
  last 20 that ended. Save those that matter to you.
- **Models cost money**, and a comparison asks them many times. Their keys stay in the
  environment of the program: the page never sees them.
- **All share one process.** An agent that blocks while it thinks freezes the others and the
  page: write [an agent that waits](create-an-agent.md#4-an-agent-that-waits).
- [One agent per process](configure-a-game.md#one-agent-per-process) is only for the console.

## From Python, or from another program

```python
# my_lobby.py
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

The page uses these addresses, and so can you. A configuration is a
[`GameConfig`](api.md#gameconfig) in JSON.

| | |
|---|---|
| `GET /options` | the players that can be chosen, the limits and the default |
| `POST /games` | launches a game: receives a configuration, returns its `id` |
| `POST /comparisons` | the same, with `games` |
| `POST /command` | the console command of a configuration |
| `POST /saved` | opens a saved game: receives the file, returns its `id` |
| `GET /runs` | everything launched, with its state and its result |
| `POST /runs/ID/stop` | stops it (send `{}`) |
| `GET /games/ID/` | the board; `game` below it has its data, and `replay.html` the page to keep |
| `GET /comparisons/ID/games.csv` | one row per player and game |

```bash
curl http://localhost:8000/games -H "Content-Type: application/json" -d '{"players": ["bdi", "random"], "vps": 6}'
```

A mistake is a 400, with the reason in `error`.
