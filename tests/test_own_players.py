"""Players that are not in the package, as the console takes them."""

import asyncio
import json
import socket
import subprocess
import sys

import pytest

from spade_catan import HeuristicStrategy, Strategy, play_game, player_factory
from spade_catan.__main__ import make_parser

FILE = """
from helper import first
from spade_catan import HeuristicStrategy, PlayerAgent, Strategy

class First(Strategy):
    def choose_action(self, view, actions):
        return first(actions)

class Agent(PlayerAgent):
    def __init__(self, jid, password, referee, **kwargs):
        super().__init__(jid, password, referee, HeuristicStrategy(), **kwargs)

class Unfinished(Strategy):
    pass

number = 3
"""


@pytest.fixture
def folder(tmp_path, monkeypatch):
    (tmp_path / "helper.py").write_text("def first(actions): return actions[0]\n")
    (tmp_path / "own_players.py").write_text(FILE)
    (tmp_path / "broken.py").write_text("1 / 0\n")
    (tmp_path / "mine.asl").write_text(
        "+!decide : can(roll) <- .play(roll).\n"
        "+!decide : forced(A) <- .play(A).\n"
        "+!decide <- .play(end_turn).\n"
        "+!answer(P) <- .refuse.\n"
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path


async def test_they_play(folder, xmpp):
    text = "own_players.py:First,own_players:Agent,bdi:mine.asl,bdi"
    kinds = make_parser().parse_args(["play", "--players", text]).players
    game = play_game([player_factory(k) for k in kinds], 1, vps_to_win=4, port=xmpp)
    result = await asyncio.wait_for(game, 40)
    assert result.styles == {
        "RED": "First",
        "BLUE": "Agent",
        "ORANGE": "bdi mine",
        "WHITE": "bdi",
    }
    assert not result.stats["illegal"] and not result.stats["timeouts"]


@pytest.mark.parametrize(
    ("kind", "error"),
    [
        ("nobody", "is not one of"),
        ("random:3", "is not one of"),
        ("missing.py:Mine", "FileNotFoundError"),
        ("missing_module:Mine", "ModuleNotFoundError"),
        ("broken.py:Mine", "ZeroDivisionError"),
        ("own_players.py:Nobody", "AttributeError"),
        ("own_players.py:number", "is not a Strategy"),
        ("own_players.py:Unfinished", "does not define choose_action"),
        ("bdi:missing.asl", "there is no file"),
    ],
)
def test_mistakes_are_explained(folder, capsys, kind, error):
    with pytest.raises(SystemExit):
        make_parser().parse_args(["play", "--players", f"{kind},random"])
    assert error in capsys.readouterr().err


def test_a_variant_has_its_own_name():
    class Variant(HeuristicStrategy):
        pass

    class Named(HeuristicStrategy):
        style = "my name"

    assert (Variant.style, Named.style) == ("Variant", "my name")
    assert HeuristicStrategy.style == "heuristic"
    assert issubclass(Variant, Strategy)


def test_one_process_per_agent(folder, port):
    """The console, with an agent of ours and a board."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        web = s.getsockname()[1]

    def launch(*args):
        command = [sys.executable, "-m", "spade_catan", "--port", str(port), *args]
        return subprocess.Popen(command, stdout=subprocess.PIPE, text=True)

    ref, eyes = "ref-cli@localhost", ("--board", "screen-cli@localhost")
    board = launch(
        *("board", "screen-cli@localhost", "pw", ref),
        *("--web", str(web), "--export", "game.json"),
    )
    agents = [board]
    try:
        assert "board in" in board.stdout.readline()  # before the referee
        kinds = {"red": "own_players.py:Agent", "blue": "bdi:mine.asl"}
        for name, kind in kinds.items():
            jid = f"{name}-cli@localhost"
            agents.append(launch("player", jid, "pw", ref, "--kind", kind, *eyes))
        seats = [f"{name}-cli@localhost" for name in kinds]
        agents.append(launch("referee", ref, "pw", *seats, "--vps", "4", *eyes))
        for agent in agents[1:]:
            agent.communicate(timeout=40)
            assert agent.returncode == 0
        while "game saved" not in (line := board.stdout.readline()):
            assert line
    finally:
        for agent in agents:
            agent.kill()
            agent.wait(10)
    game = json.loads((folder / "game.json").read_text())
    assert game["styles"] == {"RED": "Agent", "BLUE": "bdi mine"}
    assert game["frames"][-1]["hands"]
    assert any(frame["thoughts"] for frame in game["frames"])


def test_the_whole_path(folder):
    """Also in Windows, where it has another colon: C:\\..."""
    assert player_factory(f"{folder / 'own_players.py'}:Agent").__name__ == "Agent"
    with pytest.raises(ValueError, match=r"cannot load Mine from C:.nowhere.mine\.py"):
        player_factory("C:\\nowhere\\mine.py:Mine")


def test_namesakes_of_another_folder(tmp_path):
    for folder in ("one", "two"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "base.py").write_text(
            "from spade_catan import RandomStrategy\n"
            f"class Base(RandomStrategy): style = '{folder}'\n"
        )
        (tmp_path / folder / "mine.py").write_text(
            "from base import Base\nclass Mine(Base): style = Base.style\n"
        )
    for folder in ("one", "two"):
        make = player_factory(f"{tmp_path / folder / 'mine.py'}:Mine")
        assert make("a@localhost", "", "b@localhost").style == folder
