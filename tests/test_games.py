"""Whole games between agents, some of them badly behaved."""

import asyncio
import json
from uuid import uuid4

import aiohttp
import pytest
import spade

from spade_catan import (
    BoardAgent,
    HeuristicStrategy,
    PlayerAgent,
    RefereeAgent,
    SpectatorAgent,
    play_game,
    player_factory,
)

TIMEOUT = 30


class SilentAgent(PlayerAgent):
    async def decide(self, view, actions, can_trade):
        await asyncio.sleep(3600)


class CrashingAgent(PlayerAgent):
    async def decide(self, view, actions, can_trade):
        raise RuntimeError("a bug in the strategy")


class IllegalAgent(PlayerAgent):
    async def decide(self, view, actions, can_trade):
        return {"action": [self.color, "BUILD_CITY", 9999]}


class LiarAgent(PlayerAgent):
    """Says that others agreed to give it cards."""

    async def decide(self, view, actions, can_trade):
        if can_trade and sum(view.hand):
            i = next(i for i, n in enumerate(view.hand) if n)
            give, want = [0] * 5, [0] * 5
            give[i], want[(i + 1) % 5] = 1, 1
            offer = {"give": give, "want": want}
            victim = view.opponents[0]
            return {"trade": {"with": victim, "offer": offer, "negotiation": "x"}}
        return await super().decide(view, actions, False)


class PromiseBreaker(PlayerAgent):
    """Agrees with its peers, and denies it to the referee."""

    def _keeps_word(self, body):
        return False


async def table(port, *classes, vps_to_win=4, decision_timeout=5.0):
    """A short game; returns the referee and what the spectator told."""
    tag, told = uuid4().hex[:8], []
    referee_jid = f"ref-{tag}@localhost"
    seats = dict(
        zip(("RED", "BLUE", "ORANGE"), (f"p{i}-{tag}@localhost" for i in range(3)))
    )
    players = [
        cls(jid, "x", referee_jid, HeuristicStrategy(), port=port)
        for cls, jid in zip(classes, seats.values())
    ]
    watcher = SpectatorAgent(
        f"w-{tag}@localhost", "x", referee_jid, tell=told.append, port=port
    )
    referee = RefereeAgent(
        referee_jid,
        "x",
        seats,
        spectators=(str(watcher.jid),),
        seed=5,
        vps_to_win=vps_to_win,
        decision_timeout=decision_timeout,
        port=port,
    )
    agents = [*players, watcher, referee]
    await spade.start_agents(agents, barrier=True, timeout=30)
    await spade.wait_until_finished(referee)
    if referee.result is not None:
        await spade.wait_until_finished([*players, watcher])
    return referee, players, told


async def test_game_with_trades(xmpp):
    result = await asyncio.wait_for(
        play_game([player_factory("heuristic")] * 4, seed=1, port=xmpp), TIMEOUT
    )
    assert result.points[result.winner] >= 10
    assert result.stats["trades"] > 0
    for problem in ("timeouts", "illegal", "trades_illegal", "trades_refused"):
        assert result.stats[problem] == 0


async def test_random_players(xmpp):
    result = await asyncio.wait_for(
        play_game([player_factory("random")] * 2, seed=2, vps_to_win=4, port=xmpp),
        TIMEOUT,
    )
    assert result.stats["illegal"] == result.stats["timeouts"] == 0


async def test_everybody_learns_the_result(xmpp):
    referee, players, told = await asyncio.wait_for(
        table(xmpp, PlayerAgent, PlayerAgent, PlayerAgent), TIMEOUT
    )
    assert {p.winner for p in players} == {referee.result.winner}
    assert told[-1].startswith(f"{referee.result.winner} wins")


@pytest.mark.parametrize(
    "bad, timeout, stat",
    [
        (SilentAgent, 0.05, "timeouts"),
        (CrashingAgent, 5, "illegal"),
        (IllegalAgent, 5, "illegal"),
        (LiarAgent, 5, "trades_refused"),
    ],
)
async def test_bad_player_does_not_stop_the_game(xmpp, bad, timeout, stat):
    referee, _, told = await asyncio.wait_for(
        table(xmpp, bad, PlayerAgent, PlayerAgent, decision_timeout=timeout), TIMEOUT
    )
    assert referee.result.winner
    assert referee.result.stats[stat] > 0
    if bad is LiarAgent:
        assert not any("RED trades" in line for line in told)


async def test_broken_promises_move_no_cards(xmpp):
    referee, _, told = await asyncio.wait_for(
        table(xmpp, *[PromiseBreaker] * 3, vps_to_win=8), TIMEOUT
    )
    assert referee.result.stats["trades_refused"] > 0
    assert referee.result.stats["trades"] == 0
    assert not any(" trades " in line for line in told)


async def test_board(xmpp, unused_tcp_port):
    boards = []

    def make_board(*args, **kwargs):
        boards.append(BoardAgent(*args, web_port=unused_tcp_port, **kwargs))
        return boards[-1]

    players = [player_factory("heuristic")] * 4
    game = play_game(players, seed=1, watchers=[make_board], port=xmpp)
    result = await asyncio.wait_for(game, TIMEOUT)
    board = boards[0]
    try:
        async with aiohttp.ClientSession(f"http://localhost:{unused_tcp_port}") as web:
            async with web.get("/") as answer:
                assert "<svg" in await answer.text()
            async with web.get("/game", params={"since": 10}) as answer:
                data = await answer.json()
            async with web.get("/game", params={"since": "x"}) as answer:
                assert answer.status == 400
    finally:
        await board.stop()

    assert len(data["layout"]["tiles"]) == 19
    assert len(data["frames"]) == len(board.frames) - 10
    assert data["result"]["winning_color"] == result.winner
    embedded = board.replay().split("const SAVED = ")[1].split(";\nconst LOBBY")[0]
    assert json.loads(embedded)["frames"] == board.frames

    # each trade comes with the negotiation that led to it
    trades = [f for f in board.frames if f["action"][1] == "CONFIRM_TRADE"]
    assert len(trades) == result.stats["trades"] > 0
    for frame in trades:
        color, _, value = frame["action"]
        first, last = frame["talk"][0], frame["talk"][-1]
        assert first["color"] == color and first["text"].startswith("offers")
        assert last == {"color": color, "text": f"closes the deal with {value[10]}"}
