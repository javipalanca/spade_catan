import asyncio

import pytest
from catanatron import Color, Game, Player
from catanatron.models.enums import RESOURCES, Action, ActionRecord, ActionType
from catanatron.serialization import client_view, state_to_json
from catanatron.state_functions import player_key

from spade_catan.protocol import Offer, wait_message
from spade_catan.referee import public_record, settle_trade
from spade_catan.strategies import HeuristicStrategy, one
from spade_catan.view import GameView

WOOD, BRICK, SHEEP, WHEAT, ORE = (one(i) for i in range(5))


@pytest.fixture
def game():
    """Four players after the first settlements; who starts has rolled."""
    game = Game([Player(c) for c in Color], seed=3)
    while game.state.is_initial_build_phase:
        game.execute(game.playable_actions[0])
    game.execute(next(a for a in game.playable_actions if a.action_type.name == "ROLL"))
    return game


def set_hand(game, color, hand):
    key = player_key(game.state, color)
    for resource, amount in zip(RESOURCES, hand):
        game.state.player_state[f"{key}_{resource}_IN_HAND"] = amount


def hand_of(game, color):
    return view_of(game, color).hand


def view_of(game, color):
    state = client_view(state_to_json(game), color)
    return GameView(state, color.value, game.state.board.map)


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        {"give": [1, 0, 0, 0, 0]},
        {"give": [1, 0, 0, 0], "want": [0, 1, 0, 0, 0]},
        {"give": [0, 0, 0, 0, 0], "want": [0, 1, 0, 0, 0]},  # a gift
        {"give": [1, 0, 0, 0, 0], "want": [1, 0, 0, 0, 0]},  # the same resource
        {"give": [2, -1, 0, 0, 0], "want": [0, 0, 1, 0, 0]},
        {"give": [True, 0, 0, 0, 0], "want": [0, 0, 1, 0, 0]},
        {"give": [1.5, 0, 0, 0, 0], "want": [0, 0, 1, 0, 0]},
    ],
)
def test_illegal_offers(data):
    assert Offer.from_json(data) is None


def test_offer_round_trip():
    offer = Offer(WOOD, ORE)
    assert Offer.from_json(offer.to_json()) == offer
    assert str(offer) == "1 wood for 1 ore"


def test_drawn_and_stolen_cards_are_secret():
    bought = Action(Color.RED, ActionType.BUY_DEVELOPMENT_CARD, "MONOPOLY")
    assert "MONOPOLY" not in str(public_record(ActionRecord(bought, "MONOPOLY")))
    robbed = Action(Color.RED, ActionType.MOVE_ROBBER, ((0, 0, 0), Color.BLUE))
    record = public_record(ActionRecord(robbed, "WHEAT"))
    assert record == [["RED", "MOVE_ROBBER", [[0, 0, 0], "BLUE"]], None]


@pytest.mark.parametrize("seat", range(4))
def test_settle_trade_moves_the_cards_only_between_the_two(game, seat):
    """From every seat: the engine sometimes asks the proposer about its own offer."""
    while game.state.current_turn_index != seat:
        kinds = {a.action_type.name: a for a in game.playable_actions}
        game.execute(
            kinds.get("END_TURN") or kinds.get("ROLL") or game.playable_actions[0]
        )
    while not game.state.player_state[f"P{seat}_HAS_ROLLED"]:
        game.execute(
            next(a for a in game.playable_actions if a.action_type.name == "ROLL")
        )
    while game.state.current_prompt.name != "PLAY_TURN":
        game.execute(game.playable_actions[0])
    color = game.state.current_color()
    others = [c for c in game.state.colors if c != color]
    for partner in others:
        for c in game.state.colors:
            set_hand(game, c, (1, 1, 1, 1, 1))
        settle_trade(game, color, partner, Offer(WOOD, ORE))
        assert hand_of(game, color) == (0, 1, 1, 1, 2)
        assert hand_of(game, partner) == (2, 1, 1, 1, 0)
        for c in others:
            if c != partner:
                assert hand_of(game, c) == (1, 1, 1, 1, 1)
        assert game.state.current_color() == color


def test_view_hides_other_hands(game):
    me, other = game.state.colors[:2]
    view = view_of(game, me)
    assert sum(view.hand) >= 0
    with pytest.raises(KeyError):
        view._get("WOOD_IN_HAND", other.value)


def test_heuristic_answers(game):
    color, proposer = game.state.colors[1], game.state.colors[0].value
    strategy = HeuristicStrategy()
    # one ore away from a city, with wood to spare
    set_hand(game, color, (2, 0, 0, 2, 2))
    view = view_of(game, color)
    assert strategy.goal(view) == "CITY"
    good = Offer(give=ORE, want=WOOD)
    assert strategy.answer_offer(view, good, proposer) == good
    # brick is useless: it asks for ore
    counter = strategy.answer_offer(view, Offer(give=BRICK, want=WOOD), proposer)
    assert counter == good
    # it does not have it, or it needs it
    assert strategy.answer_offer(view, Offer(give=ORE, want=SHEEP), proposer) is None
    assert strategy.answer_offer(view, Offer(give=WOOD, want=ORE), proposer) is None
    # nor does it help the leader
    game.state.player_state[
        f"{player_key(game.state, game.state.colors[0])}_VICTORY_POINTS"
    ] = 8
    assert strategy.answer_offer(view_of(game, color), good, proposer) is None


def test_heuristic_proposes_once_per_turn(game):
    color = game.state.current_color()
    set_hand(game, color, (2, 0, 0, 2, 2))
    strategy, view = HeuristicStrategy(), view_of(game, color)
    assert strategy.propose_trade(view) == Offer(give=WOOD, want=ORE)
    assert strategy.propose_trade(view) is None


def test_heuristic_takes_the_cheapest_proposal(game):
    color = game.state.current_color()
    set_hand(game, color, (2, 0, 0, 2, 2))
    a, b, c = view_of(game, color).opponents
    proposals = {
        a: Offer(give=(2, 0, 0, 0, 0), want=ORE),
        b: Offer(give=WOOD, want=ORE),
        c: Offer(give=BRICK, want=ORE),  # cannot pay it
    }
    chosen = HeuristicStrategy().choose_proposal(view_of(game, color), proposals)
    assert chosen == b


async def test_a_killed_behaviour_leaves_its_loops():
    """receive() does not wait then: a loop until a deadline would block everybody."""

    class Killed:
        async def receive(self, timeout):
            return None

        def is_killed(self):
            return True

    with pytest.raises(asyncio.CancelledError):
        await wait_message(Killed(), 5)
