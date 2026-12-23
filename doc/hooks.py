"""Adds to the site a game to watch, with the page of the current code."""

from pathlib import Path

from spade_catan import load_game
from spade_catan.board import replay


def on_post_build(config, **kwargs):
    game = load_game(Path(config.docs_dir) / "assets" / "demo.json")
    demo = Path(config.site_dir) / "demo.html"
    demo.write_text(replay(game), encoding="utf-8")
