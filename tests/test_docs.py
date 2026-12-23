"""What the documentation says works: its players play, its commands exist."""

import argparse
import asyncio
import json
import re
import runpy
import shlex
from pathlib import Path

import pytest

import spade_catan
from spade_catan import play_game, player_factory
from spade_catan.__main__ import make_parser

ROOT = Path(__file__).parent.parent
PAGES = [ROOT / "README.md", *sorted((ROOT / "doc").glob("*.md"))]
STUDY = ROOT / "doc" / "web-launcher.md"  # its commands do not exist yet


def blocks(page: Path, language: str) -> list[str]:
    return re.findall(rf"```{language}\n(.*?)```", page.read_text(), re.DOTALL)


@pytest.fixture
def examples(tmp_path, monkeypatch):
    """The files of the documentation: those that start with their name."""
    for page in PAGES[1:]:
        for text in blocks(page, "python") + blocks(page, "asl"):
            name = re.match(r"(?:#|//) (\w+\.\w+)\n", text)
            assert name, f"{page.name}: this example has no name:\n{text}"
            (tmp_path / name[1]).write_text(text)
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.parametrize(
    "kinds",
    [
        ["my_player.py:Builder", "my_trader.py:Trader", "heuristic"],
        ["city_lover.py:CityLover", "bdi:settler.asl", "thinker.py:Thinker"],
    ],
)
async def test_players_play_well(examples, xmpp, kinds):
    players = [player_factory(kind) for kind in kinds]
    game = play_game(players, seed=2, vps_to_win=6, port=xmpp)
    result = await asyncio.wait_for(game, 50)
    assert result.winner
    assert not result.stats["illegal"] and not result.stats["timeouts"]


@pytest.mark.parametrize("name", ["try_it.py", "my_games.py"])
async def test_programs_run(examples, xmpp, monkeypatch, name):
    monkeypatch.syspath_prepend(str(examples))

    def here(*args, **kwargs):
        return play_game(*args, port=xmpp, **kwargs)

    main = runpy.run_path(name)["main"]
    monkeypatch.setitem(main.__globals__, "play_game", here)
    await asyncio.wait_for(main(), 50)


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_commands_exist(examples, page):
    if page == STUDY:
        return
    if page == PAGES[0]:
        (examples / "my_player.py").write_text(
            next(b for b in blocks(page, "python") if b.startswith("# my_player.py"))
        )
    for line in "".join(blocks(page, "bash")).splitlines():
        words = shlex.split(line, comments=True)
        if words[:1] == ["spade-catan"] and words[-1] != "--help":
            make_parser().parse_args(words[1:])


def options(parser: argparse.ArgumentParser) -> set[str]:
    found = set()
    for action in parser._actions:
        found.update(o for o in action.option_strings if o.startswith("--"))
        if isinstance(action, argparse._SubParsersAction):
            found.update(action.choices)
            for sub in action.choices.values():
                found |= options(sub)
    return found - {"--help"}


def test_every_option_is_explained():
    text = (ROOT / "doc" / "configure-a-game.md").read_text()
    assert [o for o in sorted(options(make_parser())) if f"`{o}" not in text] == []


def test_the_reference_is_complete():
    text = (ROOT / "doc" / "api.md").read_text()
    assert [name for name in spade_catan.__all__ if name not in text] == []


def test_messages_are_json():
    for text in blocks(ROOT / "doc" / "messages.md", "json"):
        json.loads(text)


def anchors(page: Path) -> set[str]:
    text = re.sub(r"```.*?```", "", page.read_text(), flags=re.DOTALL)
    titles = re.findall(r"^#+ (.+)$", text, re.MULTILINE)
    slugs = {re.sub(r"[^\w\- ]", "", t.lower()).replace(" ", "-") for t in titles}
    return slugs | set(re.findall(r'<a id="([^"]+)"', text))


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_links_lead_somewhere(page):
    for link in re.findall(r"\]\(([^)]+)\)", page.read_text()):
        if link.startswith("http"):
            continue
        path, _, anchor = link.partition("#")
        target = (page.parent / path).resolve() if path else page
        assert target.exists(), link
        if anchor:
            assert anchor in anchors(target), link
