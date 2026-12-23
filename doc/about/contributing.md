# Contributing

Ideas, errors and agents are welcome in [GitHub](https://github.com/javipalanca/spade_catan/issues).

## Set up

```bash
git clone https://github.com/javipalanca/spade_catan
cd spade_catan
uv venv
uv pip install -e ".[dev,docs]"
```

## Before a pull request

```bash
uv run --no-sync pytest
uvx ruff check .
uvx ruff format .
```

The test of the blocks needs Node.js, and is skipped without it. The others play whole games, with an XMPP server that they start themselves. GitHub runs them on Linux, macOS and Windows.

## The code

| Module | |
| --- | --- |
| `referee.py` | The game: asks, checks and tells. |
| `player.py` | The agent that plays, and its negotiations. |
| `strategies.py`, `view.py` | How players think, and what they know. Without messages. |
| `bdi_player.py`, `bdi_player.asl` | The BDI player and its program. |
| `llm_player.py`, `human.py` | The players that ask a model, and a person. |
| `protocol.py` | The messages, and the offers. |
| `spectator.py`, `board.py`, `board.html` | Those who watch, and the page of a game. |
| `lobby.py`, `lobby.html`, `web.py` | The page that launches games. |
| `workshop.py`, `trial.py`, `workshop.html`, `blocks.js`, `templates/` | The workshop, and the process that tries an agent. |
| `table.py`, `compare.py`, `config.py` | To play one game, or many. |
| `stats.py` | The statistics and the saved games. |
| `__main__.py` | The console. |

The pages are single HTML files, without dependencies or a build step. The exception is the editor of the workshop, in
`monaco/`: it is Monaco with only what is used. To change what it has, or its version, edit `tools/monaco`, and then:

```bash
cd tools/monaco
npm install
npm run build
```

## The documentation

It is in `doc/`, in Markdown, and it is built with MkDocs as that of SPADE:

```bash
uv run --no-sync mkdocs serve
```

The API reference comes from the docstrings. The tests run the examples of these pages and check their commands, so an
example with a title, as `title="my_player.py"`, has to work.
