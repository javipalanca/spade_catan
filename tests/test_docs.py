"""What the documentation says works: its players play, its commands exist."""

import argparse
import asyncio
import json
import re
import runpy
import shlex
import textwrap
from pathlib import Path

import pytest

import spade_catan
from spade_catan import load_game, play_game, player_factory
from spade_catan.__main__ import make_parser
from spade_catan.board import replay

ROOT = Path(__file__).parent.parent
DOC = ROOT / "doc"
README = ROOT / "README.md"
PAGES = [README, *sorted(DOC.rglob("*.md"))]
#: Those that need something else: a saved game, or pandas.
NOT_RUN = {"an_action.py", "analyse.py", "luck.py"}


def read(page: Path) -> str:
    return page.read_text(encoding="utf-8")


def named(page: Path, language: str) -> list[tuple[str, str]]:
    """The title and the text of the blocks of code, also of those that are indented."""
    found = re.findall(
        rf"^( *)```{language}(?: title=\"([^\"]+)\")?\n(.*?)^ *```",
        read(page),
        re.DOTALL | re.MULTILINE,
    )
    return [(title, textwrap.dedent(text)) for _, title, text in found]


def blocks(page: Path, language: str) -> list[str]:
    return [text for _, text in named(page, language)]


def page_id(page: Path) -> str:
    return str(page.relative_to(ROOT))


@pytest.fixture
def examples(tmp_path, monkeypatch):
    """The files of the documentation: the blocks that have a title."""
    for page in PAGES[1:]:
        for name, text in named(page, "python") + named(page, "asl"):
            if text.startswith("--8<--"):
                continue  # a file of the program
            assert name, f"{page.name}: this example has no title:\n{text}"
            assert not (tmp_path / name).exists(), f"there are two {name}"
            (tmp_path / name).write_text(text, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.parametrize(
    "kinds",
    [
        ["my_player.py:Builder", "my_trader.py:Trader", "heuristic"],
        ["city_lover.py:CityLover", "bdi:settler.asl", "thinker.py:Thinker"],
        ["haggler.py:Haggler", "counter.py:Counter", "looking.py:Looking"],
        ["first.py:First", "cautious.py:Cautious", "heuristic"],
    ],
)
async def test_players_play_well(examples, xmpp, kinds):
    players = [player_factory(kind) for kind in kinds]
    game = play_game(players, seed=2, vps_to_win=6, port=xmpp)
    result = await asyncio.wait_for(game, 50)
    assert result.winner
    assert not result.stats["illegal"] and not result.stats["timeouts"]


@pytest.mark.parametrize(
    "name", ["try_it.py", "my_games.py", "my_comparison.py", "robberies.py"]
)
async def test_programs_run(examples, xmpp, monkeypatch, name):
    monkeypatch.syspath_prepend(str(examples))

    def here(*args, **kwargs):
        return play_game(*args, port=xmpp, **kwargs)

    main = runpy.run_path(name)["main"]
    monkeypatch.setitem(main.__globals__, "play_game", here)
    monkeypatch.setattr("spade_catan.compare.play_game", here)
    await asyncio.wait_for(main(), 50)


def test_every_example_is_tested(examples):
    text = read(Path(__file__))
    names = {path.name for path in examples.iterdir()} - NOT_RUN
    assert [name for name in sorted(names) if name not in text] == []


def test_the_others_run(examples):
    runpy.run_path("neighbours.py")
    assert runpy.run_path("my_lobby.py")["main"]


@pytest.mark.parametrize("page", PAGES, ids=page_id)
def test_commands_exist(examples, page):
    (examples / "mine.py").write_text(blocks(README, "python")[0])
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
    text = read(DOC / "reference" / "cli.md")
    assert [o for o in sorted(options(make_parser())) if f"`{o}" not in text] == []


def test_the_reference_is_complete():
    text = "".join(map(read, (DOC / "reference").glob("*.md")))
    names = [f"::: spade_catan.{name}\n" for name in spade_catan.__all__]
    assert [name for name in names if name not in text] == []


def test_every_page_is_in_the_menu():
    menu = read(ROOT / "mkdocs.yml")
    pages = [page.relative_to(DOC).as_posix() for page in PAGES[1:]]
    assert [page for page in pages if f" {page}\n" not in menu] == []


def test_messages_are_json():
    for text in blocks(DOC / "reference" / "messages.md", "json"):
        json.loads(text)


def test_the_demo_opens():
    assert "/*GAME*/ null" not in replay(load_game(DOC / "assets" / "demo.json"))


def test_links_of_the_readme():
    """Those of the other pages are checked by ``mkdocs build --strict``."""
    for link in re.findall(r"\]\(([^)]+)\)", read(README)):
        if not link.startswith("http"):
            assert (ROOT / link.partition("#")[0]).exists(), link


def test_the_same_logo_everywhere():
    package = Path(spade_catan.__file__).parent
    logo = (package / "logo.svg").read_text(encoding="utf-8").strip()
    copy = ROOT / "doc" / "assets" / "images" / "logo.svg"
    assert copy.read_text(encoding="utf-8").strip() == logo
    pages = list(package.glob("*.html"))
    assert len(pages) == 4
    for page in pages:
        assert logo.replace("#", "%23") in page.read_text(encoding="utf-8"), page.name
