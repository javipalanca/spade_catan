"""Agents written, tried and launched from the web page."""

import asyncio
import os
import socket
import time

import aiohttp
import pytest

from spade_catan import LobbyAgent, player_factory
from spade_catan.workshop import (
    TEMPLATES,
    Blocked,
    Conflict,
    Guard,
    Trial,
    Workshop,
    WorkshopError,
    check,
    words,
)

BUILDER = """
from spade_catan import Strategy

class Mine(Strategy):
    def choose_action(self, view, actions):
        return {}
"""


@pytest.fixture
def workshop(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    shop = Workshop("agents")
    yield shop
    shop.close()


def test_files(workshop):
    first = workshop.write("mine.py", "x = 1\r\n", None)["version"]
    assert workshop.read("mine.py") == {"text": "x = 1\r\n", "version": first}
    with pytest.raises(Conflict, match="already"):
        workshop.write("mine.py", "other", None)
    second = workshop.write("mine.py", "x = 2", first)["version"]
    with pytest.raises(Conflict, match="outside"):
        workshop.write("mine.py", "x = 3", first)
    assert workshop.read("mine.py") == {"text": "x = 2", "version": second}
    assert os.listdir(workshop.folder) == ["mine.py"]  # nothing half written


@pytest.mark.parametrize(
    "name", ["../a.py", "a/b.py", "..", "a.txt", ".a.py", "a,b.py", "C:a.py", "a.py\n"]
)
def test_only_agents_of_the_folder(workshop, name):
    with pytest.raises(WorkshopError):
        workshop.write(name, "", None)
    with pytest.raises(WorkshopError):
        workshop.read(name)


def test_players_are_found_without_running(workshop):
    code = (
        "raise SystemExit\nclass Help: pass\nclass _Base(Strategy): pass\n"
        "class A(spade_catan.Strategy): pass\n"
    )
    workshop.write("a.py", code, None)
    workshop.write("b.py", "class B(A): pass", None)
    workshop.write("broken.py", "class (", None)
    workshop.write("c.asl", "", None)
    assert workshop.kinds() == ["agents/a.py:A", "agents/b.py:B", "bdi:agents/c.asl"]
    with pytest.raises(ValueError, match="ends the program"):
        workshop.load(["agents/a.py:A"])


def test_the_code_is_always_the_last(workshop):
    known = None
    for value in ("1", "2"):  # as long, and in the same second
        text = BUILDER.format(value)
        known = workshop.write("mine.py", text, known)["version"]
        workshop.write(f"other{value}.py", "from mine import Mine as Old", None)
        kinds = ["agents/mine.py:Mine", f"agents/other{value}.py:Old"]
        for make in workshop.load(kinds).values():
            player = make("a@localhost", "", "b@localhost")
            assert player.strategy.choose_action(None, []) == int(value)


def test_syntax():
    assert check("a.py", "x = 1") == check("a.asl", "+!a : b(X) <- .play(X).") == []
    (wrong,) = check("a.py", "x = 1\ny = (")
    assert wrong["line"] == 2
    (wrong,) = check("a.asl", "a.\n+!a : b(X <- .c.")
    assert wrong["line"] == 2 and wrong["message"]
    assert {"hand", "production"} <= {w["name"] for w in words()["view"]}


async def test_whoever_blocks_is_taken_out(workshop, monkeypatch):
    monkeypatch.setattr("spade_catan.workshop.BLOCKED_AFTER", 0.3)
    code = BUILDER.format("0").replace("return 0", "\n        while True: pass")
    workshop.write("mine.py", code, None)
    (make,) = workshop.load(["agents/mine.py:Mine"]).values()
    player = make("a@localhost", "", "b@localhost")
    with Guard(workshop.folder).watch(asyncio.get_running_loop()):
        with pytest.raises(Blocked):
            player.strategy.choose_action(None, [])
        until = time.monotonic() + 0.8  # not one of the workshop: it is let alone
        while time.monotonic() < until:
            pass


# ----- the trials -----
async def tried(workshop, xmpp, kind):
    trial = Trial(workshop, kind, xmpp)
    report = await asyncio.wait_for(asyncio.to_thread(trial.run), 50)
    return report["problems"], report["game"], trial.output


@pytest.mark.parametrize("template", TEMPLATES)
async def test_templates_play(workshop, xmpp, template):
    end = TEMPLATES[template][1].rpartition(".")[2]
    workshop.create(f"my_agent.{end}", template)
    (kind,) = workshop.kinds()
    problems, game, output = await tried(workshop, xmpp, kind)
    assert (problems, output) == ([], "")
    assert game["result"]["winning_color"]


@pytest.mark.parametrize(
    ("name", "text", "line", "message"),
    [
        ("mine.py", BUILDER.format("view.nothing"), 6, "no attribute 'nothing'"),
        ("mine.py", BUILDER.format("[0 for _ in iter(int, 1)]"), 6, "This blocks"),
        ("mine.py", BUILDER.format("7"), None, "not in `actions`"),
        ("mine.py", BUILDER.format("__import__('os')._exit(3)"), None, "closed Python"),
        ("mine.asl", "\n+!decide <- .nope(1).", 2, "no such action"),
        ("mine.asl", "\n+!decide <- .play(", 2, "end of file"),
        ("mine.asl", "+!decide : can(roll) <- .play(roll).", None, "no plan answered"),
    ],
)
async def test_problems_have_a_place(workshop, xmpp, name, text, line, message):
    workshop.write(name, text, None)
    (kind,) = workshop.kinds()
    problems, _, _ = await tried(workshop, xmpp, kind)
    found = [p for p in problems if message in p["message"]]
    assert found, problems
    assert found[0]["line"] == line
    assert found[0]["file"] == ("" if "closed" in message else name)


async def test_what_it_prints(workshop, xmpp):
    workshop.write("mine.py", "print('ñandú')\n" + BUILDER.format("actions[0]"), None)
    _, _, output = await tried(workshop, xmpp, "agents/mine.py:Mine")
    assert output == "ñandú\n"


# ----- the page -----
@pytest.fixture
async def lobby(xmpp, workshop):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        web = s.getsockname()[1]
    agent = LobbyAgent(
        f"lobby-{web}@localhost",
        "secret",
        {"random": player_factory("random")},
        web_port=web,
        workshop=workshop,
        port=xmpp,
    )
    await agent.start()
    yield agent
    await agent.stop_runs()
    await agent.stop()


@pytest.fixture
async def http(lobby):
    jar = aiohttp.CookieJar(unsafe=True)
    base = f"http://localhost:{lobby.web_port}"
    async with aiohttp.ClientSession(base, cookie_jar=jar) as session:
        for _ in range(50):
            try:
                async with session.get("/options"):
                    break
            except aiohttp.ClientError:
                await asyncio.sleep(0.05)
        yield session


async def call(http, path, data=None, **kwargs):
    method = http.get(path) if data is None else http.post(path, json=data, **kwargs)
    async with method as answer:
        return answer.status, await answer.json()


async def test_only_with_the_key(lobby, http, workshop):
    workshop.create("mine.py", "strategy")
    kind = "agents/mine.py:Mine"
    game = {"players": [kind, "random"], "vps": 4}
    for path, data in (
        ("/workshop/files", None),
        ("/workshop/files/mine.py", None),
        ("/workshop/files/new.py", {"template": "strategy"}),
        ("/workshop/check/mine.py", {"text": ""}),
        ("/workshop/tries", {"player": kind}),
    ):
        assert (await call(http, path, data))[0] == 403, path
    assert (await call(http, "/options"))[1]["kinds"] == ["random"]
    assert (await call(http, "/games", game))[0] == 400
    for path in ("/workshop", "/workshop?key=wrong"):
        async with http.get(path) as page:
            assert "The workshop is closed" in await page.text()
            assert workshop.key not in await page.text()

    async with http.get(lobby.workshop_path) as page:
        assert "monaco" in await page.text()
        cookie = page.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert (await call(http, "/options"))[1]["kinds"] == ["random", kind]
    other = {"headers": {"Origin": "http://example.com"}}
    new = "/workshop/files/new.py", {"template": "strategy"}
    assert (await call(http, *new, **other))[0] == 403  # even with it
    assert os.listdir(workshop.folder) == ["mine.py"]


async def test_write_try_and_play(lobby, http, workshop):
    async with http.get(lobby.workshop_path):
        pass
    path = "/workshop/files/mine.py"
    status, made = await call(http, path, {"template": "strategy"})
    assert status == 201
    _, file = await call(http, path)
    assert "class Mine(Strategy)" in file["text"]
    assert (await call(http, path, {"text": "", "version": "old"}))[0] == 409
    text = file["text"].replace("return 0", "return 0  # changed")
    assert (await call(http, path, {"text": text, **made}))[0] == 200
    _, listed = await call(http, "/workshop/files")
    kind = "agents/mine.py:Mine"
    assert listed["files"] == [{"name": "mine.py", "players": [kind]}]

    assert (await call(http, "/workshop/tries", {"player": "random"}))[0] == 400
    _, run = await call(http, "/workshop/tries", {"player": kind})
    await asyncio.wait_for(lobby.runs[run["id"]].task, 30)
    _, trial = await call(http, f"/workshop/tries/{run['id']}")
    assert (trial["state"], trial["problems"]) == ("finished", [])
    assert (await call(http, f"/games/{run['id']}/game"))[1]["frames"]
    assert (await call(http, "/runs"))[1] == []  # it is only of the workshop

    game = {"players": [kind, "random"], "vps": 4, "seed": 1}
    status, run = await call(http, "/games", game)
    assert status == 201
    await asyncio.wait_for(lobby.runs[run["id"]].task, 40)
    ((played,)) = (await call(http, "/runs"))[1]
    assert (played["state"], played["styles"]["RED"]) == ("finished", "Mine")
    assert kind in played["command"]

    _, file = await call(http, path)
    broken = {"text": "import nothing_like_this\n" + text, "version": file["version"]}
    await call(http, path, broken)
    status, answer = await call(http, "/games", game)
    assert status == 400 and "nothing_like_this" in answer["error"]


async def test_stop_a_trial(lobby, http, workshop):
    async with http.get(lobby.workshop_path):
        pass
    code = BUILDER.format("__import__('time').sleep(100)")
    workshop.write("mine.py", code, None)
    _, run = await call(http, "/workshop/tries", {"player": "agents/mine.py:Mine"})
    trial = lobby.runs[run["id"]].trial
    while not trial.process:
        await asyncio.sleep(0.02)
    status, answer = await call(http, f"/runs/{run['id']}/stop", {})
    assert (status, answer) == (200, {"state": "stopped"})
    assert await asyncio.to_thread(trial.process.wait, 10) != 0


async def test_the_editor(lobby, http):
    for name in ("monaco.js", "monaco.css", "worker.js"):
        async with http.get(f"/workshop/monaco/{name}") as answer:
            assert answer.status == 200 and len(await answer.read()) > 100_000
    assert (await call(http, "/workshop/monaco/LICENSE"))[0] == 404


def test_the_folder_is_checked(tmp_path):
    (tmp_path / "file").write_text("")
    for folder in (tmp_path / "file", tmp_path / "a,b"):
        with pytest.raises(ValueError):
            Workshop(folder)
