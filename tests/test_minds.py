"""How each kind of player reasons."""

import asyncio
import json

import pytest
from catanatron import Color, Game, Player
from catanatron.serialization import action_to_json
from spade_llm import ScriptedProvider
from test_units import ORE, SHEEP, WOOD, set_hand, view_of

from spade_catan import (
    BDIPlayer,
    BoardAgent,
    PlayerAgent,
    RandomStrategy,
    ReactiveStrategy,
    SpectatorAgent,
    play_game,
    player_factory,
)
from spade_catan.compare import compare_players, wilson
from spade_catan.llm_player import Decision, LLMPlayer, OfferAnswer, find_json
from spade_catan.protocol import Offer

TIMEOUT = 40


@pytest.fixture
def game():
    game = Game([Player(c) for c in Color], seed=3)
    while game.state.is_initial_build_phase:
        game.execute(game.playable_actions[0])
    game.execute(next(a for a in game.playable_actions if a.action_type.name == "ROLL"))
    return game


def options(game):
    return [action_to_json(a) for a in game.playable_actions]


def kinds(notes):
    return [note["kind"] for note in notes]


# ----- reactive -----
def test_reactive_takes_the_first_rule(game):
    color = game.state.current_color()
    strategy = ReactiveStrategy()
    actions = [[color.value, "END_TURN", None], [color.value, "ROLL", None]]
    assert strategy.choose_action(view_of(game, color), actions)[1] == "ROLL"
    assert strategy.notes == [{"kind": "rule", "text": "I can roll → roll"}]


# ----- BDI -----
@pytest.fixture
async def bdi(xmpp, game):
    """A BDI player that reasons, without a game around."""
    agent = BDIPlayer("bdi@localhost", "x", "nobody@localhost", port=xmpp)
    await agent.start()
    agent.color = game.state.current_color().value
    yield agent
    await agent.stop()


def intentions(notes):
    return [note["text"] for note in notes if note["kind"] == "intention"]


async def test_bdi_keeps_its_commitment(bdi, game):
    """Unlike the heuristic, it does not change its mind when its hand does."""
    actions = [[bdi.color, "END_TURN", None], [bdi.color, "PLAY_KNIGHT_CARD", None]]
    color = game.state.current_color()

    async def decide(hand):
        set_hand(game, color, hand)
        bdi.strategy.notes = []
        view = bdi.view = view_of(game, color)
        await bdi.decide(view, actions, can_trade=False)
        return view, bdi.strategy.notes

    view, notes = await decide((0, 0, 0, 2, 2))  # one ore away from a city
    assert intentions(notes) == ["I commit to city"]
    assert {"belief", "plan", "action"} <= set(kinds(notes))

    # now something else is nearer, but nothing can be built yet
    view, notes = await decide((0, 0, 1, 1, 0))
    assert bdi.strategy.goal(view) != "CITY"
    assert intentions(notes) == ["I am committed to city"]
    assert bdi.bdi.get_belief("committed") == "committed(city)"


async def test_bdi_answers_offers(bdi, game):
    color = game.state.current_color()
    set_hand(game, color, (2, 0, 0, 2, 2))
    bdi.view = view_of(game, color)
    proposer = bdi.view.opponents[0]
    good = Offer(give=ORE, want=WOOD)
    assert await bdi.answer(good, proposer) == good
    assert await bdi.answer(Offer(give=SHEEP, want=WOOD), proposer) == good
    assert await bdi.answer(Offer(give=WOOD, want=ORE), proposer) is None


async def test_bdi_says_when_no_plan_applies(xmpp, tmp_path, game):
    program = tmp_path / "useless.asl"
    program.write_text("+!decide : impossible <- .play(roll).\n")
    agent = BDIPlayer("useless@localhost", "x", "r@localhost", program, 0.2, port=xmpp)
    await agent.start()
    try:
        agent.color = game.state.current_color().value
        view = agent.view = view_of(game, game.state.current_color())
        with pytest.raises(RuntimeError, match="no plan"):
            await agent.decide(view, options(game), can_trade=False)
    finally:
        await agent.stop()


# ----- LLM -----
def llm(provider):
    def make(jid, password, referee, **kwargs):
        return LLMPlayer(jid, password, referee, provider, **kwargs)

    return make


def last_option(messages, tools):
    """A model that always takes the last option: usually, to end its turn."""
    text = messages[-1]["content"]
    if "Do you accept" in text:
        return OfferAnswer(reasoning="never", answer="refuse", ask_instead=[])
    option = int(text.splitlines()[-1].split(".")[0])
    return Decision(
        reasoning="the last one",
        option=option,
        trade_give=[],
        trade_want=[],
        plan="more of the same",
    )


async def test_llm_plays_a_game(xmpp):
    provider = ScriptedProvider(default=last_option)
    players = [llm(provider), *[player_factory("heuristic")] * 2]
    game = play_game(players, seed=4, vps_to_win=5, port=xmpp)
    result = await asyncio.wait_for(game, TIMEOUT)
    assert result.stats["illegal"] == result.stats["timeouts"] == 0
    assert result.styles["RED"] == "llm scripted"
    prompts = [call["messages"][-1]["content"] for call in provider.calls]
    assert any("Your plan: more of the same" in prompt for prompt in prompts)


async def test_llm_without_schemas(xmpp):
    """A server that rejects them, and a model that talks around its answer."""

    class PlainProvider(ScriptedProvider):
        async def get_llm_response(self, *args, output_schema=None, **kwargs):
            if output_schema is not None:
                raise ValueError("response_format is not supported")
            return await super().get_llm_response(*args, **kwargs)

    def answer(messages, tools):
        question, _, fields = messages[-1]["content"].partition("\n\nAnswer only")
        assert '"reasoning": str' in fields
        decision = last_option([{"content": question}], tools)
        return f"Sure!\n```json\n{decision.model_dump_json()}\n```"

    players = [llm(PlainProvider(default=answer)), player_factory("heuristic")]
    game = play_game(players, seed=4, vps_to_win=5, port=xmpp)
    result = await asyncio.wait_for(game, TIMEOUT)
    assert result.stats["illegal"] == 0


async def test_llm_that_fails_does_not_stop_the_game(xmpp):
    provider = ScriptedProvider(default="I would rather play chess")
    players = [llm(provider), player_factory("heuristic")]
    game = play_game(players, seed=4, vps_to_win=5, port=xmpp)
    result = await asyncio.wait_for(game, TIMEOUT)
    assert result.players["RED"]["illegal"] > 0
    assert result.players["BLUE"]["illegal"] == 0


@pytest.mark.parametrize(
    "text", ['{"a": 1}', '```json\n{"a": 1}\n```', '```\n{"a": 1}```']
)
def test_find_json(text):
    assert json.loads(find_json(text)) == {"a": 1}


# ----- all of them -----
async def test_the_board_reads_every_mind(xmpp):
    boards = []

    def make_board(*args, **kwargs):
        boards.append(BoardAgent(*args, **kwargs))
        return boards[-1]

    styles = ["bdi", "heuristic", "reactive", "random"]
    players = [player_factory(style) for style in styles]
    game = play_game(players, seed=3, watchers=[make_board], port=xmpp)
    await asyncio.wait_for(game, TIMEOUT)
    board = boards[0]
    await board.stop()
    assert board.snapshot()["styles"] == dict(
        zip(("RED", "BLUE", "ORANGE", "WHITE"), styles)
    )
    for frame in board.frames:
        first = frame["thoughts"][0]
        assert first["about"] == "decision"
        # who decides explains it (discards are decided by others in the same turn)
        assert first["color"] == frame["action"][0]
        assert first["notes"]


async def test_compare(xmpp):
    players = [player_factory("heuristic"), player_factory("random")]
    comparison = compare_players(players, 4, vps_to_win=5, port=xmpp)
    standings = await asyncio.wait_for(comparison, TIMEOUT)
    rows = standings.rows()
    assert len(rows) == 8
    assert sum(row["won"] for row in rows) == 4
    # they swap colors
    assert {r["color"] for r in rows if r["style"] == "random"} == {"RED", "BLUE"}
    assert "4 games of 2 players" in standings.table()
    assert len(standings.csv().splitlines()) == 9


def test_wilson():
    low, high = wilson(50, 100)
    assert (round(low, 3), round(high, 3)) == (0.404, 0.596)
    assert wilson(0, 10)[0] == 0


def test_unknown_player():
    with pytest.raises(ValueError):
        player_factory("psychic")


async def test_only_the_board_sees_the_hands(xmpp):
    boards, plain = [], []

    def make_board(*args, **kwargs):
        boards.append(BoardAgent(*args, **kwargs))
        return boards[-1]

    class Watcher(SpectatorAgent):
        def on_step(self, body):
            plain.append(body)

    heard = []

    class Nosy(PlayerAgent):
        async def decide(self, view, *args, **kwargs):
            heard.append(view.state)
            return await super().decide(view, *args, **kwargs)

    def nosy(jid, password, referee, **kwargs):
        return Nosy(jid, password, referee, RandomStrategy(), **kwargs)

    players = [nosy, player_factory("heuristic")]
    game = play_game(
        players, seed=3, vps_to_win=5, watchers=[make_board, Watcher], port=xmpp
    )
    await asyncio.wait_for(game, TIMEOUT)
    await boards[0].stop()
    assert boards[0].frames and plain and heard
    for frame in boards[0].frames:
        for color, public in frame["players"].items():
            hand = frame["hands"][color]
            assert sum(hand["resources"]) == public["cards"]
            assert sum(hand["development"].values()) == public["development_cards"]
            assert hand["points"] == frame["points"][color]
    assert not any("hands" in body for body in plain)
    assert not any(
        "P1_WOOD_IN_HAND" in s["player_state"]
        and "P0_WOOD_IN_HAND" in s["player_state"]
        for s in heard
    )
