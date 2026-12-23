"""Games launched from the web page."""

import argparse
import asyncio
import json
import shlex
import socket

import aiohttp
import pytest

from spade_catan import GameConfig, LobbyAgent, play_game, player_factory
from spade_catan.__main__ import make_parser
from spade_catan.config import LIMITS

KINDS = ["heuristic", "reactive", "random"]
GAME = {"players": ["heuristic", "random"], "vps": 4, "seed": 1}


@pytest.fixture
async def lobby(xmpp):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        web = s.getsockname()[1]
    agent = LobbyAgent(
        f"lobby-{web}@localhost",
        "secret",
        {kind: player_factory(kind) for kind in KINDS},
        web_port=web,
        at_once=1,
        keep=2,
        port=xmpp,
    )
    await agent.start()
    yield agent
    await agent.stop_runs()
    await agent.stop()


@pytest.fixture
async def http(lobby):
    async with aiohttp.ClientSession(f"http://localhost:{lobby.web_port}") as session:
        for _ in range(50):
            try:
                async with session.get("/options"):
                    break
            except aiohttp.ClientError:
                await asyncio.sleep(0.05)
        yield session


async def post(http, path, data, **kwargs):
    async with http.post(path, json=data, **kwargs) as answer:
        return answer.status, await answer.json()


async def get(http, path):
    async with http.get(path) as answer:
        assert answer.status == 200, path
        return await answer.json()


async def finish(lobby, *ids):
    tasks = [lobby.runs[i].task for i in ids]
    await asyncio.wait_for(asyncio.gather(*tasks), 40)


async def test_a_game(lobby, http):
    status, answer = await post(http, "/games", GAME)
    assert status == 201
    path = f"/games/{answer['id']}/"
    async with http.get(path) as page:
        assert 'LOBBY = "../../"' in await page.text()
    await finish(lobby, answer["id"])

    (run,) = await get(http, "/runs")
    game = await get(http, path + "game")
    assert run["state"] == "finished"
    assert run["result"] == game["result"] and game["result"]["winning_color"]
    assert game["frames"] and game["stats"] and "stopped" not in game
    assert run["command"] == (
        "spade-catan play --players heuristic,random --vps 4 --seed 1 --web"
    )
    async with http.get(path + "replay.html") as replay:
        assert '"frames"' in await replay.text()

    # what the page saves can be opened again
    saved = {"format": "spade-catan-game", "version": 1, **game}
    status, answer = await post(http, "/saved", saved)
    assert status == 201
    assert await get(http, f"/games/{answer['id']}/game") == saved


async def test_a_comparison(lobby, http):
    status, answer = await post(http, "/comparisons", {**GAME, "games": 3})
    assert status == 201
    await finish(lobby, answer["id"])
    (run,) = await get(http, "/runs")
    assert (run["state"], run["played"]) == ("finished", 3)
    assert {row["style"] for row in run["standings"]} == {"heuristic", "random"}
    assert sum(row["wins"] for row in run["standings"]) == pytest.approx(1)
    assert run["command"].endswith("--seed 1 --games 3")
    async with http.get(f"/comparisons/{run['id']}/games.csv") as table:
        assert len((await table.text()).splitlines()) == 1 + 3 * 2


async def test_wait_stop_and_forget(lobby, http):
    long = {**GAME, "vps": 20, "players": ["random", "random"]}
    ids = [(await post(http, "/games", long))[1]["id"] for _ in range(2)]
    while not (await get(http, f"/games/{ids[0]}/game"))["frames"]:
        await asyncio.sleep(0.02)
    states = {run["id"]: run["state"] for run in await get(http, "/runs")}
    assert states == {ids[0]: "running", ids[1]: "queued"}  # one at once
    board = lobby.runs[ids[0]].board
    for i in reversed(ids):
        assert await post(http, f"/runs/{i}/stop", {}) == (200, {"state": "stopped"})
        assert "stopped" in await get(http, f"/games/{i}/game")
    assert not board.is_alive()
    # the place is free again, and only two of the past are remembered
    for _ in range(2):
        i = (await post(http, "/games", GAME))[1]["id"]
        await finish(lobby, i)
        ids.append(i)
    assert list(lobby.runs) == ids[2:]
    async with http.get(f"/games/{ids[0]}/game") as answer:
        assert answer.status == 404


async def test_a_broken_player_is_told(lobby, http):
    def broken(*args, **kwargs):
        raise RuntimeError("my mistake")

    lobby.kinds["broken"] = broken
    data = {"players": ["broken", "random"]}
    i = (await post(http, "/games", data))[1]["id"]
    await finish(lobby, i)
    (run,) = await get(http, "/runs")
    assert run["state"] == "failed" and "my mistake" in run["error"]


@pytest.mark.parametrize(
    ("path", "data", "error"),
    [
        ("/games", {"players": ["random"]}, "from 2 to 4"),
        ("/games", {"players": ["random", "/tmp/evil.py:Evil"]}, "not one of"),
        ("/games", {"players": "random"}, "list"),
        ("/games", {"vps": 1}, "vps must be from"),
        ("/games", {"vps": "10"}, "vps must be a number"),
        ("/games", {"think": float("nan")}, "think must be from"),
        ("/games", {"other": 1}, "unknown options: other"),
        ("/games", [], "object"),
        ("/games", {**GAME, "games": 3}, "only comparisons"),
        ("/comparisons", GAME, "only comparisons"),
        ("/comparisons", {**GAME, "games": 0}, "games must be from"),
        ("/saved", {"format": "other"}, "not a game"),
        ("/saved", {"format": "spade-catan-game", "version": 1}, "not complete"),
    ],
)
async def test_wrong_requests(lobby, http, path, data, error):
    status, answer = await post(http, path, data)
    assert status == 400 and error in answer["error"]
    assert not lobby.runs


async def test_other_webs_cannot_use_it(lobby, http):
    evil = {"Origin": "http://evil.example"}
    assert (await post(http, "/games", GAME, headers=evil))[0] == 403
    rebound = {"Host": f"evil.example:{lobby.web_port}"}
    assert (await post(http, "/games", GAME, headers=rebound))[0] == 403
    async with http.get("/runs", headers=rebound) as answer:
        assert answer.status == 403
    async with http.post("/games", data=json.dumps(GAME)) as answer:
        assert answer.status == 415  # a form of another web can send this
    same = {"Origin": f"http://localhost:{lobby.web_port}"}
    assert (await post(http, "/command", GAME, headers=same))[0] == 200
    assert not lobby.runs


async def test_a_cancelled_game_leaves_nobody(xmpp):
    made = []

    def spy(kind):
        def make(*args, **kwargs):
            made.append(player_factory(kind)(*args, **kwargs))
            return made[-1]

        return make

    task = asyncio.create_task(play_game([spy("bdi"), spy("random")], port=xmpp))
    while not (made and all(player.view for player in made)):
        await asyncio.sleep(0.02)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 10)
    assert len(made) == 2 and not any(player.is_alive() for player in made)


def test_console_and_page_offer_the_same():
    parser = make_parser()._subparsers._group_actions[0].choices["play"]
    assert isinstance(parser, argparse.ArgumentParser)
    console = {a.dest for a in parser._actions}
    not_of_the_game = {"help", "web", "replay", "export", "watch", "games"}
    not_of_the_game |= {"no_trade", "llm_model", "llm_url"}  # trades 0; given at start
    assert console - not_of_the_game == set(GameConfig().to_json())
    assert set(LIMITS) == set(GameConfig().to_json()) - {"players"}


def test_the_command_means_the_same():
    config = GameConfig(("bdi", "random"), vps=8, seed=3, trades=0, think=2.5)
    args = make_parser().parse_args(shlex.split(config.command())[1:])
    again = GameConfig(args.players, args.vps, args.seed, args.trades, args.think)
    assert again == config
