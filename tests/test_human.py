"""A person that plays from the page: here, a program that answers its questions."""

import asyncio
import socket

import aiohttp
import pytest

from spade_catan import (
    BoardAgent,
    GameConfig,
    HumanPlayer,
    LobbyAgent,
    play_game,
    player_factory,
)
from spade_catan.__main__ import main


def simple(question):
    """A legal answer to any question: builds, refuses trades and ends its turn."""
    if question["about"] != "move":
        return {"answer": "refuse", "choose": None}
    kinds = [kind for _, kind, _ in question["actions"]]
    for kind in ("ROLL", "BUILD_CITY", "BUILD_SETTLEMENT", "BUILD_ROAD"):
        if kind in kinds:
            return {"action": kinds.index(kind)}
    return {"action": kinds.index("END_TURN") if "END_TURN" in kinds else 0}


class Page:
    """Does what the page does: it asks for the game, and posts answers."""

    def __init__(self, session, path):
        self.session, self.path = session, path
        self.questions = []

    async def get(self, since=0):
        async with self.session.get(f"{self.path}game?since={since}") as answer:
            return await answer.json()

    async def post(self, data):
        async with self.session.post(f"{self.path}answer", json=data) as answer:
            return answer.status

    async def question(self, about=None):
        """The next one (answering those that are not ``about`` that)."""
        while True:
            game = await self.get(10**9)
            if game["result"] or game.get("stopped"):
                return None
            question = game.get("question")
            if question and question["id"] not in self.questions:
                self.questions.append(question["id"])
                if about in (None, question["about"]):
                    return question
                await self.reply(question, simple(question))
            await asyncio.sleep(0.005)

    async def reply(self, question, answer):
        assert await self.post({"id": question["id"], **answer}) == 200


@pytest.fixture
async def lobby(xmpp):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        web = s.getsockname()[1]
    kinds = ("human", "heuristic", "random", "reactive")
    agent = LobbyAgent(
        f"lobby-{web}@localhost",
        "secret",
        {kind: player_factory(kind) for kind in kinds},
        web_port=web,
        port=xmpp,
    )
    await agent.start()
    yield agent
    await agent.stop_runs()
    await agent.stop()


@pytest.fixture
async def session(lobby):
    async with aiohttp.ClientSession(f"http://localhost:{lobby.web_port}") as session:
        for _ in range(50):
            try:
                async with session.get("/options"):
                    break
            except aiohttp.ClientError:
                await asyncio.sleep(0.05)
        yield session


def sit(lobby, session, *rivals, **options):
    run = lobby.launch(GameConfig(("human", *rivals), **options))
    return run, Page(session, f"/games/{run.id}/")


async def test_a_whole_game(lobby, session):
    run, page = sit(lobby, session, "heuristic", "random", vps=4, seed=1)

    async def play():
        while question := await page.question():
            game = await page.get()
            if not game["result"]:
                check_secrets(game)
            await page.reply(question, simple(question))

    await asyncio.wait_for(play(), 40)
    await asyncio.wait_for(run.task, 10)
    game = await page.get()
    assert game["human"] == "RED" and game["styles"]["RED"] == "human"
    assert game["result"]["winning_color"] and "question" not in game
    red = game["result"]["players"]["RED"]
    assert red["decisions"] > 5 and not red.get("illegal") and not red.get("timeouts")
    # at the end, everything is shown
    assert set(game["frames"][-1]["hands"]) == {"RED", "BLUE", "ORANGE"}
    assert any(frame["thoughts"] for frame in game["frames"])


def check_secrets(game):
    assert game["stats"] is None
    for frame in game["frames"]:
        assert set(frame["hands"]) == {"RED"} and not frame["thoughts"]


async def test_trades_and_mistakes(lobby, session):
    run, page = sit(lobby, session, "heuristic", seed=1)

    async def play():
        question = await page.question("move")
        # wrong answers are explained, and it is asked again
        for wrong, error in (
            ({"action": 999}, "not one of your options"),
            ({"action": True}, "not one of your options"),
            ({}, "not one of your options"),
            ({"offer": {"give": [1, 0, 0, 0, 0], "want": [0, 1, 0, 0, 0]}}, "trade"),
        ):
            await page.reply(question, wrong)
            question = await page.question("move")
            assert error in question["error"]
        old = question["id"]
        await page.reply(question, simple(question))
        assert await page.post({"id": old, "action": 0}) == 409  # already answered
        # offers what it has until somebody accepts, and takes it
        while question := await page.question("move"):
            hand = question["hand"]
            if not question["can_trade"] or not any(hand) or all(hand):
                await page.reply(question, simple(question))
                continue
            give, want = hand.index(max(hand)), hand.index(0)
            offer = {
                "give": [int(i == give) for i in range(5)],
                "want": [int(i == want) for i in range(5)],
            }
            await page.reply(question, {"offer": offer})
            question = await page.question()
            if question["about"] == "proposals":
                assert list(question["proposals"]) == ["BLUE"]
                await page.reply(question, {"choose": "BLUE"})
                question = await page.question("move")
                done = [f["action"] for f in run.board.frames][-1]
                assert done[:2] == ["RED", "CONFIRM_TRADE"]
                return
            assert "accepted" in question["error"] or "asked" in question["error"]
            await page.reply(question, simple(question))

    await asyncio.wait_for(play(), 40)


async def test_a_rival_offers(lobby, session):
    """Accepting, asking for something else, and not answering in time."""
    run, page = sit(lobby, session, "heuristic", seed=4, think=3)  # 1 s to answer

    async def next_offer():
        while question := await page.question("offer"):
            return question

    async def play():
        question = await next_offer()
        assert question["proposer"] == "BLUE" and 0 < question["seconds"] <= 0.9
        await page.reply(question, {"answer": "accept"})
        while not any(f["action"][1] == "CONFIRM_TRADE" for f in run.board.frames):
            await asyncio.sleep(0.005)
        question = await next_offer()
        counter = [int(not w) for w in question["offer"]["want"]]
        await page.reply(question, {"answer": "counter", "give": counter})
        question = await next_offer()
        turn = run.board.frames[-1]["turn"]
        assert await page.question("move")  # nobody answered: the game goes on
        assert run.board.frames[-1]["turn"] >= turn
        assert await page.post({"id": question["id"], "answer": "accept"}) == 409

    await asyncio.wait_for(play(), 40)


async def test_stopped_while_it_thinks(lobby, session):
    run, page = sit(lobby, session, "random")
    question = await asyncio.wait_for(page.question("move"), 20)
    async with session.post(f"/runs/{run.id}/stop", json={}) as answer:
        assert (await answer.json())["state"] == "stopped"
    assert (await page.get())["stopped"]
    assert await page.post({"id": question["id"], "action": 0}) in (200, 409)


async def test_other_webs_cannot_play(lobby, session):
    _, page = sit(lobby, session, "random")
    question = await asyncio.wait_for(page.question("move"), 20)
    evil = {"Origin": "http://evil.example"}
    data = {"id": question["id"], "action": 0}
    async with session.post(f"{page.path}answer", json=data, headers=evil) as answer:
        assert answer.status == 403


async def test_it_needs_a_board(xmpp):
    with pytest.raises(ValueError, match="needs a board"):
        await play_game([HumanPlayer, player_factory("random")], port=xmpp)


async def test_too_slow(xmpp):
    """The referee plays for who does not answer, as with any other."""
    game = play_game(
        [HumanPlayer, player_factory("heuristic")],
        seed=1,
        vps_to_win=3,
        decision_timeout=0.02,
        watchers=[BoardAgent],
        port=xmpp,
    )
    result = await asyncio.wait_for(game, 40)
    assert result.players["RED"]["timeouts"] == result.players["RED"]["decisions"]


@pytest.mark.parametrize(
    ("line", "error"),
    [
        ("play --players human,random", "add --web"),
        ("play --players human,human --web", "only one human"),
        ("compare --players human,random", "never end"),
        ("player me@localhost pw ref@localhost --kind human", "--board"),
    ],
)
def test_the_console_explains(monkeypatch, capsys, line, error):
    monkeypatch.setattr("sys.argv", ["spade-catan", *line.split()])
    with pytest.raises(SystemExit):
        main()
    assert error in capsys.readouterr().err


async def test_the_page_explains(lobby, session):
    data = {"players": ["human", "random"], "games": 3}
    async with session.post("/comparisons", json=data) as answer:
        assert answer.status == 400
        assert "never end" in (await answer.json())["error"]


def test_the_console_says_which_port_is_busy(monkeypatch, capsys):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        for line, option in (
            (f"--port {port} play", "--port"),
            (f"play --web {port}", "--web"),
        ):
            words = (
                ["--port", "46001", *line.split()]
                if option == "--web"
                else line.split()
            )
            monkeypatch.setattr("sys.argv", ["spade-catan", *words])
            with pytest.raises(SystemExit):
                main()
            error = capsys.readouterr().err
            assert f"the port {port} is in use" in error and option in error
