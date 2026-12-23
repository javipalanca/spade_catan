# Getting started

You need Python 3.11 or later, and `git`: Catanatron is installed from its repository.

```bash
git clone https://github.com/javipalanca/spade_catan
cd spade_catan
uv sync                     # or: python -m venv .venv && . .venv/bin/activate && pip install -e .
```

`pip` may take several minutes to resolve the dependencies;
[`uv`](https://docs.astral.sh/uv/) takes seconds. The examples of this documentation say
`spade-catan`: with `uv`, write `uv run spade-catan`.

## The first game

```bash
spade-catan play --web
```

Open <http://localhost:8000>. Four agents that reason in different ways (`bdi`,
`heuristic`, `reactive` and `random`) play a game. They finish in seconds, and the page
plays it at the speed that you choose. When it ends, *See the statistics* shows the tables
and the charts. Ctrl+C in the terminal quits.

You do not need an XMPP server: `play` starts its own.

To play yourself against them:

```bash
spade-catan play --players human,bdi,heuristic --web
```

To choose the players in the page, instead of here, run [`spade-catan web`](web-page.md).

## What else can I do?

```bash
spade-catan play --players bdi,bdi,heuristic      # other players
spade-catan play --watch                          # told in the terminal
spade-catan play --export game.json               # save the game
spade-catan view game.json --replay game.html     # see it again, as a web page
spade-catan compare --games 40                    # who plays better?
```

`spade-catan play --help` lists every option, and
[Configure a game](configure-a-game.md) explains them.

## Next

[Create an agent](create-an-agent.md): twenty lines are enough to sit at the table.
