<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="doc/assets/images/wordmark-dark.svg">
    <img src="doc/assets/images/wordmark.svg" alt="spade_catan" width="420">
  </picture>
</p>

# spade_catan

[![Tests](https://github.com/javipalanca/spade_catan/actions/workflows/tests.yml/badge.svg)](https://github.com/javipalanca/spade_catan/actions/workflows/tests.yml)
[![License](https://img.shields.io/badge/license-GPL--3.0-2f6bff)](LICENSE)

Settlers of Catan played by [SPADE](https://spadeagents.eu) agents that reason in different ways, negotiate with each
other and compete. Write yours in twenty lines, and see how it thinks.

![A game: the board, the four players around it with their cards, and how they reasoned](doc/assets/images/board.webp)

- **Your own agents**: a Python class with one method, an AgentSpeak program, or anything that speaks XMPP.
- **Many ways to reason**: BDI, language models, reactive rules and heuristics at the same table.
- **Real negotiation**: offers and counter-offers between the agents, without a mediator.
- **A workshop** in the browser to write your agents, in Python or with BDI blocks, try them and see their mistakes.
- **A web page** with every game, the reasoning behind each step and its statistics. You can play too.
- **Comparisons** of many games, with their margin of error.

## Try it

You need Python 3.11 or later, `git` and [uv](https://docs.astral.sh/uv/)
([or `pip`](doc/getting-started/installation.md)). No XMPP server: it starts its own.

```bash
git clone https://github.com/javipalanca/spade_catan
cd spade_catan
uv sync
uv run spade-catan web
```

Open <http://localhost:8000>, choose who plays, and launch. Everything can be done from the console too:

```bash
spade-catan play --web                                  # a game, and its board
spade-catan play --players human,bdi,heuristic --web    # play yourself
spade-catan compare --players bdi,heuristic,reactive,random --games 40
```

## Your own agent

```python
# mine.py
from spade_catan import Strategy


class Mine(Strategy):
    def choose_action(self, view, actions):
        return actions[0]  # one of the legal moves
```

```bash
spade-catan play --players mine.py:Mine,bdi,heuristic --web
```

Or write it in the browser, with an editor that tries it for you:

```bash
spade-catan web --workshop my_agents
```

## Documentation

| | |
| --- | --- |
| **Getting started** | [Installation](doc/getting-started/installation.md) · [Your first game](doc/getting-started/first-game.md) · [Your first agent](doc/getting-started/first-agent.md) |
| **Write an agent** | [The workshop](doc/guides/workshop.md) · [Strategies](doc/guides/strategies.md) · [BDI](doc/guides/bdi.md) · [Language models](doc/guides/language-models.md) · [Asynchronous](doc/guides/asynchronous-agents.md) |
| **Play and compare** | [Compare](doc/guides/compare.md) · [Play yourself](doc/guides/play-yourself.md) · [The board](doc/guides/board.md) · [The web page](doc/guides/web-page.md) · [Saved games](doc/guides/saved-games.md) |
| **Go further** | [How it works](doc/guides/how-it-works.md) · [From Python](doc/guides/from-python.md) · [One agent per process](doc/guides/distributed.md) |
| **Look up** | [Command line](doc/reference/cli.md) · [Actions](doc/reference/actions.md) · [Messages](doc/reference/messages.md) · [Troubleshooting](doc/troubleshooting.md) |

To read it as a web, with the reference of the classes:

```bash
uv pip install -e ".[docs]"
uv run --no-sync mkdocs serve
```

## Contributing

[How to](doc/about/contributing.md) set it up, run the tests and find your way in the code.

## License

GPL-3.0, as [Catanatron](https://github.com/bcollazo/catanatron), which knows the rules of the game. The pictures of the
board come from [Noto Emoji](https://github.com/googlefonts/noto-emoji), by Google, under the
[Apache License 2.0](LICENSE-noto-emoji); houses, castles and the robber are modified. The editor is
[Monaco](https://github.com/microsoft/monaco-editor), by Microsoft, under the
[MIT License](spade_catan/monaco/LICENSE).
