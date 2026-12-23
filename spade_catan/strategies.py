"""How a player thinks. No messages here: plain functions of a GameView."""

import random
from abc import ABC, abstractmethod
from typing import Any, ClassVar

from catanatron.models.board import STATIC_GRAPH
from catanatron.models.enums import RESOURCES

from .protocol import Offer, describe
from .view import COSTS, GameView

#: [color, action type, value], as in Catanatron's own wire protocol
Action = list[Any]
Cards = tuple[int, ...]
#: A step of a reasoning: {"kind": "goal", "text": "..."}
Note = dict[str, str]


class Strategy(ABC):
    """How a player thinks. Subclass it to write one: only ``choose_action`` is mandatory.

    By default it does not trade. There is an object per player and game, so what it
    keeps in ``self`` is its memory of that game.

    Attributes:
        style: how this kind of player is called in the board and in the comparisons.
            By default, the name of the class.
        notes: the explanations given with ``note()`` in the current decision.
    """

    style = "Strategy"

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        # not inherited: else a variant would be counted together with the original
        if "style" not in vars(cls):
            cls.style = cls.__name__

    def __init__(self) -> None:
        self.notes: list[Note] = []

    def note(self, kind: str, text: str) -> None:
        """Explains the answer that is being thought: a step of the reasoning.

        Only the board is told, never the rivals.

        Args:
            kind: any word, shown beside the text. The page highlights ``goal``,
                ``intention``, ``plan``, ``action`` and ``error``.
            text: the explanation.
        """
        self.notes.append({"kind": kind, "text": text})

    @abstractmethod
    def choose_action(self, view: GameView, actions: list[Action]) -> Action:
        """The move, each time the referee asks for one.

        Args:
            view: what I know about the game.
            actions: every legal move, as ``[color, kind, value]``.

        Returns:
            One of ``actions``.
        """

    def propose_trade(self, view: GameView) -> Offer | None:
        """My turn: what to ask the others for.

        It is asked before each ``choose_action`` in which trading is possible.

        Returns:
            What I give and what I want, or None to ask for nothing.
        """
        return None

    def answer_offer(self, view: GameView, offer: Offer, proposer: str) -> Offer | None:
        """Another player offers me a trade.

        Args:
            view: what I know about the game.
            offer: I would receive ``offer.give`` and pay ``offer.want``.
            proposer: the color of who offers it.

        Returns:
            The same offer to accept it, another one as a counter-offer (also seen from
            the proposer), or None to refuse.
        """
        return None

    def choose_proposal(
        self, view: GameView, proposals: dict[str, Offer]
    ) -> str | None:
        """Whose answer to my offer I take.

        Args:
            view: what I know about the game.
            proposals: color -> what that player would accept, which may be a
                counter-offer.

        Returns:
            A color, or None to take nobody's.
        """
        return None


class RandomStrategy(Strategy):
    """Any legal action. It never trades."""

    style = "random"

    def __init__(self, seed: int | None = None) -> None:
        super().__init__()
        self.random = random.Random(seed)

    def choose_action(self, view: GameView, actions: list[Action]) -> Action:
        self.note("rule", f"any of my {len(actions)} options")
        return self.random.choice(actions)


def missing(hand: Cards, cost: Cards) -> int:
    return sum(max(c - h, 0) for h, c in zip(hand, cost))


def lacking(hand: Cards, cost: Cards) -> str:
    return describe(tuple(max(c - h, 0) for h, c in zip(hand, cost)))


def plain(name: str) -> str:
    """BUILD_CITY -> build city"""
    return name.lower().replace("_", " ")


def one(resource: int) -> Cards:
    return tuple(int(i == resource) for i in range(len(RESOURCES)))


def swap(hand: Cards, paid: Cards, received: Cards) -> Cards:
    return tuple(h - p + r for h, p, r in zip(hand, paid, received))


class HeuristicStrategy(Strategy):
    """Picks something to build and does what brings it closer.

    It chooses again what to build in each decision, so it changes its mind freely.
    """

    style = "heuristic"

    #: How many missing cards each thing is worth when choosing what to build.
    WORTH: ClassVar[dict[str, float]] = {
        "SETTLEMENT": 2.5,
        "CITY": 2,
        "ROAD": 1,
        "DEVELOPMENT_CARD": 0,
    }
    #: Most preferred first; the rest is done only if ``_useful`` says so.
    ORDER = (
        "BUILD_CITY",
        "BUILD_SETTLEMENT",
        "PLAY_YEAR_OF_PLENTY",
        "PLAY_MONOPOLY",
        "PLAY_ROAD_BUILDING",
        "BUILD_ROAD",
        "BUY_DEVELOPMENT_CARD",
        "MARITIME_TRADE",
        "PLAY_KNIGHT_CARD",
    )

    def __init__(self) -> None:
        super().__init__()
        self._last_proposal_turn = -1

    # ----- what to build -----
    def goals(self, view: GameView) -> list[str]:
        """What could be built, with cards enough."""
        options = []
        mine = [kind for color, kind in view.buildings.values() if color == view.color]
        if "SETTLEMENT" in mine and view.available("CITIES"):
            options.append("CITY")
        if view.settlement_spots:
            if view.available("SETTLEMENTS"):
                options.append("SETTLEMENT")
        elif view.available("ROADS"):
            options.append("ROAD")
        if view.development_cards_left:
            options.append("DEVELOPMENT_CARD")
        return options

    def goal(self, view: GameView) -> str:
        hand = view.hand
        return min(
            self.goals(view) or ["CITY"],
            key=lambda o: missing(hand, COSTS[o]) - self.WORTH[o],
        )

    def _explain_goal(self, view: GameView) -> None:
        goal = self.goal(view)
        lack = lacking(view.hand, COSTS[goal])
        self.note("goal", f"{plain(goal)}: " + (f"I lack {lack}" if lack else "ready"))

    # ----- actions -----
    def choose_action(self, view: GameView, actions: list[Action]) -> Action:
        by_type: dict[str, list[Action]] = {}
        for action in actions:
            by_type.setdefault(action[1], []).append(action)

        if "ROLL" in by_type:
            if "PLAY_KNIGHT_CARD" in by_type and self.robbed(view):
                self.note("rule", "the robber is on my land: knight")
                return by_type["PLAY_KNIGHT_CARD"][0]
            self.note("rule", "first of all, the dice")
            return by_type["ROLL"][0]
        cost = COSTS[self.goal(view)]
        self._explain_goal(view)
        if len(by_type) == 1:  # forced: first settlements, robber, discards...
            kind = next(iter(by_type))
            return self.best(view, by_type[kind], cost)
        for kind in self.ORDER:
            useful = self.useful(view, by_type.get(kind, ()), cost)
            if useful:
                return self.best(view, useful, cost)
            if kind in by_type:
                self.note("rejected", f"{plain(kind)}: it does not help now")
        return by_type["END_TURN"][0] if "END_TURN" in by_type else actions[0]

    def useful(self, view: GameView, actions: Any, cost: Cards) -> list[Action]:
        """Those that bring me closer to ``cost``."""
        return [a for a in actions if self._useful(view, a, cost)]

    def best(self, view: GameView, actions: list[Action], cost: Cards) -> Action:
        """Where, or with what: ``actions`` are all of the same type."""
        action = max(actions, key=lambda a: self._score(view, a, cost))
        if len(actions) > 1:
            self.note(
                "choice", f"the best of {len(actions)} ways to {plain(action[1])}"
            )
        return action

    def _useful(self, view: GameView, action: Action, cost: Cards) -> bool:
        _, kind, value = action
        hand = view.hand
        if kind == "BUILD_ROAD":
            return cost == COSTS["ROAD"] or view.state["is_road_building"]
        if kind == "PLAY_ROAD_BUILDING":
            return not view.settlement_spots
        if kind == "BUY_DEVELOPMENT_CARD":
            return cost == COSTS["DEVELOPMENT_CARD"] or sum(hand) > 7
        if kind == "PLAY_YEAR_OF_PLENTY":
            return len(value) == 2 and missing(hand, cost) >= 2
        if kind == "PLAY_MONOPOLY":
            return missing(hand, cost) > 0
        if kind == "MARITIME_TRADE":
            return missing(self._after_bank(hand, value), cost) < missing(hand, cost)
        return True

    @staticmethod
    def _after_bank(hand: Cards, value: list[str | None]) -> Cards:
        after = list(hand)
        for resource in value[:4]:
            if resource is not None:
                after[RESOURCES.index(resource)] -= 1
        after[RESOURCES.index(value[4])] += 1
        return tuple(after)

    def _score(self, view: GameView, action: Action, cost: Cards) -> float:
        _, kind, value = action
        hand = view.hand
        if kind in ("BUILD_SETTLEMENT", "BUILD_CITY"):
            return self._node_score(view, value)
        if kind == "BUILD_ROAD":
            return self._road_score(view, value)
        if kind == "MOVE_ROBBER":
            return self._robber_score(view, value)
        if kind == "DISCARD_RESOURCE":  # what the goal needs least
            i = RESOURCES.index(value)
            return hand[i] - cost[i]
        if kind == "PLAY_MONOPOLY":
            i = RESOURCES.index(value)
            return cost[i] - hand[i]
        if kind == "PLAY_YEAR_OF_PLENTY":
            received = tuple(value.count(r) for r in RESOURCES)
            return -missing(swap(hand, (0,) * 5, received), cost)
        if kind == "MARITIME_TRADE":  # the cheapest rate
            return -sum(r is not None for r in value[:4])
        return 0

    def _node_score(self, view: GameView, node: int) -> float:
        """Production, and a bonus for resources I do not produce yet."""
        mine = {
            resource
            for n, (color, _) in view.buildings.items()
            if color == view.color
            for resource in view.production(n)
        }
        return sum(
            p * (1 if resource in mine else 1.3)
            for resource, p in view.production(node).items()
        )

    def _road_score(self, view: GameView, edge: list[int]) -> float:
        """The best settlement it leads to, less if it is one road further."""
        free = view.free_nodes
        best = 0.0
        for node in edge:
            if node in free:
                best = max(best, self._node_score(view, node))
            for further in STATIC_GRAPH.neighbors(node):
                if further in free and further not in edge:
                    best = max(best, self._node_score(view, further) / 2)
        return best

    def _robber_score(self, view: GameView, value: list[Any]) -> float:
        coordinate, victim = value
        tile = view.map.land_tiles[tuple(coordinate)]
        score = 0.0
        for node in tile.nodes.values():
            color, kind = view.buildings.get(node, (None, None))
            if color is None:
                continue
            weight = 2 if kind == "CITY" else 1
            score += -3 * weight if color == view.color else weight
        if tile.number:  # 6 and 8 hurt the most
            score *= 6 - abs(7 - tile.number)
        return score + (view.public_points(victim) if victim else 0)

    def robbed(self, view: GameView) -> bool:
        tile = view.map.land_tiles[tuple(view.state["board"]["robber_coordinate"])]
        buildings = view.buildings
        return any(
            buildings.get(node, (None,))[0] == view.color
            for node in tile.nodes.values()
        )

    # ----- trades -----
    def propose_trade(self, view: GameView) -> Offer | None:
        """One card I can spare for one I need, once per turn."""
        if view.turn == self._last_proposal_turn:
            return None
        offer = self.offer_for(view, COSTS[self.goal(view)])
        if offer:
            self._explain_goal(view)
            self.note("trade", f"I propose {offer}")
            self._last_proposal_turn = view.turn
        return offer

    @staticmethod
    def offer_for(view: GameView, cost: Cards) -> Offer | None:
        """One card that ``cost`` does not need for one that it does."""
        hand = view.hand
        if not 1 <= missing(hand, cost) <= 2:
            return None
        spare = [h - c for h, c in zip(hand, cost)]
        give = max(range(len(spare)), key=spare.__getitem__)
        if spare[give] < 1:
            return None
        return Offer(give=one(give), want=one(spare.index(min(spare))))

    def answer_offer(self, view: GameView, offer: Offer, proposer: str) -> Offer | None:
        if view.public_points(proposer) >= view.vps_to_win - 2:
            self.note("rule", f"{proposer} is about to win: no help")
            return None
        self._explain_goal(view)
        answer = self.answer_for(view, offer, COSTS[self.goal(view)])
        if answer is None:
            self.note("trade", "that trade does not help me")
        elif answer == offer:
            self.note("trade", "that trade brings me closer")
        else:
            self.note("trade", f"it would, for {describe(answer.give)}")
        return answer

    @staticmethod
    def answer_for(view: GameView, offer: Offer, cost: Cards) -> Offer | None:
        """The offer if it helps to reach ``cost``, or else one that would."""
        hand = view.hand
        if any(h < w for h, w in zip(hand, offer.want)):
            return None
        before = missing(hand, cost)
        if missing(swap(hand, offer.want, offer.give), cost) < before:
            return offer
        # It does not help me. Would it, if they paid with what I need?
        needed = [c - h for h, c in zip(hand, cost)]
        price = needed.index(max(needed))
        if needed[price] < 1 or offer.want[price]:
            return None
        counter = Offer(give=one(price), want=offer.want)
        if missing(swap(hand, counter.want, counter.give), cost) < before:
            return counter
        return None

    def choose_proposal(
        self, view: GameView, proposals: dict[str, Offer]
    ) -> str | None:
        hand, cost = view.hand, COSTS[self.goal(view)]
        good = [
            color
            for color, offer in proposals.items()
            if all(h >= g for h, g in zip(hand, offer.give))
            and missing(swap(hand, offer.give, offer.want), cost) < missing(hand, cost)
        ]
        # the cheapest one; between equals, who has fewer points
        return min(
            good,
            key=lambda c: (sum(proposals[c].give), view.public_points(c)),
            default=None,
        )


class ReactiveStrategy(Strategy):
    """Condition-action rules: the first that applies, without goals or memory."""

    style = "reactive"
    RULES: ClassVar[tuple[tuple[str, str], ...]] = (
        ("I can roll", "ROLL"),
        ("I can build a city", "BUILD_CITY"),
        ("I can build a settlement", "BUILD_SETTLEMENT"),
        ("I have a knight", "PLAY_KNIGHT_CARD"),
        ("I have a card of two resources", "PLAY_YEAR_OF_PLENTY"),
        ("I have a monopoly", "PLAY_MONOPOLY"),
        ("I have a card of two roads", "PLAY_ROAD_BUILDING"),
        ("I can build a road", "BUILD_ROAD"),
        ("I can buy a card", "BUY_DEVELOPMENT_CARD"),
        ("the bank gives what I have none of", "MARITIME_TRADE"),
        ("nothing else to do", "END_TURN"),
    )

    def __init__(self) -> None:
        super().__init__()
        self._eyes = HeuristicStrategy()  # only to compare places

    def choose_action(self, view: GameView, actions: list[Action]) -> Action:
        hand = view.hand
        for condition, kind in self.RULES:
            options = [a for a in actions if a[1] == kind]
            if kind == "MARITIME_TRADE":
                options = [a for a in options if not hand[RESOURCES.index(a[2][4])]]
            if options:
                self.note("rule", f"{condition} → {plain(kind)}")
                return self._eyes.best(view, options, hand)
        kind = actions[0][1]  # the robber, discards...
        self.note("rule", f"I must {plain(kind)}")
        return self._eyes.best(view, [a for a in actions if a[1] == kind], (0,) * 5)

    def answer_offer(self, view: GameView, offer: Offer, proposer: str) -> Offer | None:
        hand = view.hand
        spare = all(h > w for h, w in zip(hand, offer.want) if w)
        new = any(g and not h for h, g in zip(hand, offer.give))
        if spare and new:
            self.note("rule", "I have none of that and more of this → accept")
            return offer
        self.note("rule", "otherwise → refuse")
        return None
