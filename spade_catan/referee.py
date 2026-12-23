"""The agent that knows the rules and is the only one that touches the game."""

import asyncio
import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from catanatron.game import TURNS_LIMIT, Game, is_valid_action
from catanatron.models.enums import (
    DEVELOPMENT_CARDS,
    RESOURCES,
    Action,
    ActionPrompt,
    ActionRecord,
    ActionType,
)
from catanatron.models.player import Color, Player
from catanatron.protocol import ProtocolError, parse_decide_reply
from catanatron.serialization import (
    SECRET_RESULT,
    SECRET_VALUE,
    action_record_to_json,
    action_to_json,
    client_view,
    state_to_json,
)
from catanatron.state_functions import (
    player_key,
    player_num_dev_cards,
    player_num_resource_cards,
)
from spade.agent import Agent
from spade.behaviour import OneShotBehaviour
from spade.message import Message

from .player import bare
from .protocol import (
    GAME,
    Offer,
    body_of,
    make_message,
    performative_of,
    template,
    wait_message,
)

logger = logging.getLogger("spade_catan.referee")

#: What is played for who does not answer, or answers something illegal.
DEFAULT_ACTIONS = (ActionType.END_TURN, ActionType.ROLL)


def public_record(record: ActionRecord) -> list[Any]:
    """What everybody saw: not which card was drawn or stolen."""
    (color, kind, value), result = action_record_to_json(record)
    return [
        [color, kind, None if kind in SECRET_VALUE else value],
        None if kind in SECRET_RESULT else result,
    ]


def settle_trade(game: Game, color: Color, partner: Color, offer: Offer) -> None:
    """Executes an agreed trade, in the steps that the engine wants."""
    game.execute(Action(color, ActionType.OFFER_TRADE, offer.value))
    while game.state.current_prompt == ActionPrompt.DECIDE_TRADE:
        # The engine may ask everybody, even who made the offer.
        asked = game.state.current_color()
        kind = ActionType.ACCEPT_TRADE if asked == partner else ActionType.REJECT_TRADE
        game.execute(Action(asked, kind, game.state.current_trade))
    game.execute(Action(color, ActionType.CONFIRM_TRADE, (*offer.value, partner)))


@dataclass
class GameResult:
    """How a game ended.

    Attributes:
        winner: the color, or None if nobody won before the turn limit (1000).
        turns: how many it lasted.
        points: color -> points.
        stats: the sum of the counters of ``players``, without ``seconds``.
        players: color -> its counters: ``decisions``, ``trades`` (those it proposed),
            ``trades_refused``, ``trades_illegal``, ``timeouts``, ``illegal`` and
            ``seconds``.
        styles: color -> kind of player. Only ``play_game()`` knows it.
    """

    winner: str | None = None
    turns: int = 0
    points: dict[str, int] = field(default_factory=dict)
    stats: Counter = field(default_factory=Counter)
    players: dict[str, Counter] = field(default_factory=dict)
    styles: dict[str, str] = field(default_factory=dict)


class RefereeAgent(Agent):
    """The only one with the game: it asks, checks, and tells what happened.

    It runs one game and stops.

    Attributes:
        result: the ``GameResult``, when the game has ended.
    """

    def __init__(
        self,
        jid: str,
        password: str,
        players: dict[str, str],
        spectators: tuple[str, ...] = (),
        hand_viewers: tuple[str, ...] = (),
        seed: int | None = None,
        vps_to_win: int = 10,
        decision_timeout: float = 5.0,
        join_timeout: float = 30.0,
        max_trades_per_turn: int = 3,
        **kwargs: Any,
    ) -> None:
        """
        Args:
            jid: the address of this agent.
            password: of its XMPP account.
            players: color (``"RED"``, ``"BLUE"``, ``"ORANGE"``, ``"WHITE"``) -> JID.
            spectators: the JIDs that are told what happens.
            hand_viewers: those of the spectators that also see everybody's cards.
            seed: fixes the board and the dice.
            vps_to_win: the points that win.
            decision_timeout: the seconds that a player has for each decision.
            join_timeout: the seconds that it waits for the players at the start.
            max_trades_per_turn: how many deals a player may bring in a turn.
            **kwargs: for ``spade.agent.Agent``.
        """
        super().__init__(jid, password, **kwargs)
        self.players = {Color[c]: bare(j) for c, j in players.items()}
        if not 2 <= len(self.players) <= 4 or len(set(self.players.values())) != len(
            self.players
        ):
            raise ValueError("a game needs from 2 to 4 different players")
        self.spectators = tuple(bare(j) for j in spectators)
        self.hand_viewers = {bare(j) for j in hand_viewers}
        self.decision_timeout = decision_timeout
        self.join_timeout = join_timeout
        self.max_trades_per_turn = max_trades_per_turn
        # Catanatron's players are only seats here: the agents decide.
        self.game = Game(
            [Player(c) for c in self.players], seed=seed, vps_to_win=vps_to_win
        )
        self.result: GameResult | None = None

    async def setup(self) -> None:
        self.add_behaviour(self.Run(), template(GAME))

    class Run(OneShotBehaviour):
        async def run(self) -> None:
            self.game: Game = self.agent.game
            self.stats: Counter = Counter()
            self.per_player = {c: Counter() for c in self.agent.players}
            self.asked, self.decision = 0, ""
            self.trades_turn, self.trades_tried = -1, 0
            await self._gather_players()
            while (
                self.game.winning_color() is None
                and self.game.state.num_turns < TURNS_LIMIT
            ):
                await self._tick()
            await self._finish()

        async def on_end(self) -> None:
            self.agent.submit(self.agent.stop())

        # ----- the game -----
        async def _tick(self) -> None:
            state = self.game.state
            color = state.current_color()
            if state.num_turns != self.trades_turn:
                self.trades_turn, self.trades_tried = state.num_turns, 0
            can_trade = self._can_trade(color)
            self._count(color, "decisions")
            started = asyncio.get_running_loop().time()
            self.decision = f"{self.game.id}:{self.asked + 1}"
            answer = await self._ask(
                color,
                {
                    "type": "decide",
                    "state": self._view(color),
                    "playable_actions": [
                        action_to_json(a) for a in self.game.playable_actions
                    ],
                    "can_trade": can_trade,
                },
            )
            self.per_player[color]["seconds"] += (
                asyncio.get_running_loop().time() - started
            )
            if answer is None:
                self._count(color, "timeouts")
                logger.warning("%s did not answer in time", color.value)
                await self._execute(self._default_action())
                return
            body = body_of(answer)
            if can_trade and "trade" in body:
                self.trades_tried += 1
                await self._trade(color, body["trade"])
                return
            try:
                action = parse_decide_reply(body, self.game.playable_actions)
            except ProtocolError as error:
                self._count(color, "illegal")
                logger.warning("%s: %s", color.value, error)
                action = self._default_action()
            await self._execute(action)

        def _count(self, color: Color, what: str) -> None:
            self.stats[what] += 1
            self.per_player[color][what] += 1

        def _default_action(self) -> Action:
            actions = self.game.playable_actions
            for kind in DEFAULT_ACTIONS:
                for action in actions:
                    if action.action_type == kind:
                        return action
            return actions[0]

        async def _execute(self, action: Action) -> None:
            self.game.execute(action)
            await self._broadcast_step()

        # ----- trades -----
        def _can_trade(self, color: Color) -> bool:
            """My turn, already rolled, and not too many attempts."""
            anything = Action(
                color, ActionType.OFFER_TRADE, (1, 0, 0, 0, 0, 0, 1, 0, 0, 0)
            )
            return (
                self.trades_tried < self.agent.max_trades_per_turn
                and not self.game.state.is_road_building
                and is_valid_action([], self.game.state, anything)
            )

        def _can_pay(self, color: Color, cards: tuple[int, ...]) -> bool:
            state, key = self.game.state, player_key(self.game.state, color)
            return all(
                state.player_state[f"{key}_{r}_IN_HAND"] >= n
                for r, n in zip(RESOURCES, cards)
            )

        async def _trade(self, color: Color, trade: Any) -> None:
            """Settles a trade the players say they have agreed on."""
            trade = trade if isinstance(trade, dict) else {}
            offer = Offer.from_json(trade.get("offer"))
            partner = next(
                (c for c in self.agent.players if c.value == trade.get("with")), None
            )
            # Catanatron does not check that who offers has the cards.
            if (
                offer is None
                or partner in (None, color)
                or not self._can_pay(color, offer.give)
            ):
                self._count(color, "trades_illegal")
                return
            answer = await self._ask(
                partner,
                {
                    "type": "confirm",
                    "with": color.value,
                    "offer": offer.to_json(),
                    "negotiation": trade.get("negotiation"),
                },
            )
            agreed = answer is not None and performative_of(answer) == "agree"
            if not agreed or not self._can_pay(partner, offer.want):
                self._count(color, "trades_refused")
                return
            settle_trade(self.game, color, partner, offer)
            self._count(color, "trades")
            await self._broadcast_step()

        # ----- messages -----
        def _view(self, color: Color) -> dict[str, Any]:
            """What a player may know, without the log and the (static) map."""
            return self._views([color])[color]

        def _views(self, colors: Any) -> dict[Color, dict[str, Any]]:
            document = state_to_json(self.game)
            del document["map"]
            document["action_records"] = []
            return {c: client_view(document, c) for c in colors}

        async def _send(
            self, jid: str, performative: str, thread: str, body: dict[str, Any]
        ) -> None:
            await self.send(make_message(jid, GAME, performative, thread, body))

        async def _ask(self, color: Color, body: dict[str, Any]) -> Message | None:
            """The answer of a player, or None if it does not come in time."""
            self.asked += 1
            thread = f"{self.game.id}:{self.asked}"
            jid = self.agent.players[color]
            await self._send(jid, "request", thread, body)
            clock = asyncio.get_running_loop().time
            deadline = clock() + self.agent.decision_timeout
            while (left := deadline - clock()) > 0:
                msg = await wait_message(self, left)
                # (late answers to older questions have another thread)
                if msg and msg.thread == thread and bare(msg.sender) == jid:
                    return msg
            return None

        async def _gather_players(self) -> None:
            """Sends the board until every player says it is there."""
            board = state_to_json(self.game)["map"]
            seats = {c.value: jid for c, jid in self.agent.players.items()}
            views = self._views(self.agent.players)
            pending = {jid: c for c, jid in self.agent.players.items()}
            clock = asyncio.get_running_loop().time
            deadline = clock() + self.agent.join_timeout
            for jid in self.agent.spectators:
                body = {
                    "type": "before",
                    "players": seats,
                    "map": board,
                    "vps_to_win": self.game.vps_to_win,
                }
                await self._send(jid, "inform", self.game.id, body)
            while pending:
                if clock() > deadline:
                    raise TimeoutError(f"players that did not join: {list(pending)}")
                for jid, color in pending.items():
                    body = {
                        "type": "before",
                        "color": color.value,
                        "players": seats,
                        "map": board,
                        "state": views[color],
                    }
                    await self._send(jid, "request", self.game.id, body)
                retry = clock() + 2
                while pending and (left := retry - clock()) > 0:
                    msg = await wait_message(self, left)
                    if msg and performative_of(msg) == "agree":
                        pending.pop(bare(msg.sender), None)

        async def _broadcast_step(self) -> None:
            state = self.game.state
            public = public_record(state.action_records[-1])
            for color, view in self._views(self.agent.players).items():
                await self._send(
                    self.agent.players[color],
                    "inform",
                    self.game.id,
                    {"type": "step", "record": public, "state": view},
                )
            body = {
                "type": "step",
                "record": public,
                "turn": state.num_turns,
                "points": self._points("VICTORY_POINTS"),
                "table": self._table(),
                "decision": self.decision,
            }
            for jid in self.agent.spectators:
                secret = {}
                if jid in self.agent.hand_viewers:
                    secret = {"hands": self._hands()}
                await self._send(jid, "inform", self.game.id, {**body, **secret})

        def _hands(self) -> dict[str, Any]:
            """What each player has, and nobody else at the table sees."""
            state, hands = self.game.state, {}
            for color in state.colors:
                key = player_key(state, color)
                hands[color.value] = {
                    "resources": [
                        state.player_state[f"{key}_{r}_IN_HAND"] for r in RESOURCES
                    ],
                    "development": {
                        card: n
                        for card in DEVELOPMENT_CARDS
                        if (n := state.player_state[f"{key}_{card}_IN_HAND"])
                    },
                    "points": state.player_state[f"{key}_ACTUAL_VICTORY_POINTS"],
                }
            return hands

        def _table(self) -> dict[str, Any]:
            """What anybody looking at the table sees."""
            state = self.game.state
            board = state_to_json(self.game)["board"]
            seats = {}
            for color in state.colors:
                key = player_key(state, color)
                seats[color.value] = {
                    "cards": player_num_resource_cards(state, color),
                    "development_cards": player_num_dev_cards(state, color),
                    "knights": state.player_state[f"{key}_PLAYED_KNIGHT"],
                    "road": state.player_state[f"{key}_LONGEST_ROAD_LENGTH"],
                    "has_army": state.player_state[f"{key}_HAS_ARMY"],
                    "has_road": state.player_state[f"{key}_HAS_ROAD"],
                }
            return {
                "buildings": board["buildings"],
                "roads": board["roads"],
                "robber": board["robber_coordinate"],
                "players": seats,
            }

        def _points(self, kind: str) -> dict[str, int]:
            state = self.game.state
            return {
                c.value: state.player_state[f"{player_key(state, c)}_{kind}"]
                for c in state.colors
            }

        async def _finish(self) -> None:
            winner = self.game.winning_color()
            result = GameResult(
                winner=winner.value if winner else None,
                turns=self.game.state.num_turns,
                points=self._points("ACTUAL_VICTORY_POINTS"),
                stats=self.stats,
                players={c.value: n for c, n in self.per_player.items()},
            )
            body = {
                "type": "after",
                "winning_color": result.winner,
                "turns": result.turns,
                "points": result.points,
            }
            for jid in self.agent.players.values():
                await self._send(jid, "inform", self.game.id, body)
            body["players"] = {c: dict(n) for c, n in result.players.items()}
            for jid in self.agent.spectators:
                await self._send(jid, "inform", self.game.id, body)
            self.agent.result = result
