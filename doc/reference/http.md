# HTTP

The web pages are served by the agents, and another program can use the same addresses. They only answer to this
computer, and reject the requests of other webs.

## The launcher

Of [`spade-catan web`](../guides/web-page.md). A configuration is a
[`GameConfig`](games.md#spade_catan.GameConfig) in JSON.

| | |
| --- | --- |
| `GET /options` | The players that can be chosen, the limits and the default. |
| `POST /games` | Launches a game: receives a configuration, returns its `id`. |
| `POST /comparisons` | The same, with `games`. |
| `POST /command` | The console command of a configuration. |
| `POST /saved` | Opens a saved game: receives the file, returns its `id`. |
| `GET /runs` | Everything launched, with its state and its result. |
| `POST /runs/ID/stop` | Stops it. Send `{}`. |
| `GET /games/ID/` | The board. Below it are `game` and `answer`, as in [the board](#the-board), and `replay.html`, the page to keep. |
| `GET /comparisons/ID/games.csv` | One row per player and game. |

```bash
curl http://localhost:8000/games -H "Content-Type: application/json" -d '{"players": ["bdi", "random"], "vps": 6}'
```

What is sent has to be `application/json`. A mistake is a 400, with the reason in `error`.

### The workshop

With [`--workshop`](../guides/workshop.md). Only the first two rows answer without the cookie that the key gives.

| | |
| --- | --- |
| `GET /workshop?key=KEY` | The page. It gives the cookie. |
| `GET /workshop/monaco/FILE`, `/workshop/blocks.js` | The editor and the blocks. |
| `GET /workshop/files` | The files, the players of each one, and the templates. |
| `GET /workshop/files/NAME` | Its `text` and its `version`. |
| `POST /workshop/files/NAME` | Creates it, from a `template`, or saves a `text` over the `version` that you know. If there is another, 409. |
| `POST /workshop/check/NAME` | The mistakes of syntax of a `text`, which is not run. |
| `POST /workshop/tries` | Tries a `player`, and returns its `id`. |
| `GET /workshop/tries/ID` | How it went: `state`, `problems`, `output` and `result`. |

## The board

Of `play --web` and `board`:

| | |
| --- | --- |
| `GET /game?since=N` | The game, from the step N. If a person plays, only what that person may see, and its `question`. |
| `POST /answer` | The answer to that question: `{"id": ...}` with [what was chosen](messages.md#a-person-that-plays-catan-human). |
| `GET /spade` | The page that SPADE gives to every agent. |
