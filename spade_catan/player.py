"""The agent that plays: it decides on its own and trades with its peers."""

import asyncio
import logging
from collections.abc import Sequence
from typing import Any
from uuid import uuid4

from catanatron.serialization import map_from_json
from spade.agent import Agent
from spade.behaviour import CyclicBehaviour, OneShotBehaviour
from spade.message import Message

from .protocol import (
    GAME,
    MIND,
    TRADE,
    Offer,
    body_of,
    make_message,
    performative_of,
    reply_to,
    template,
    wait_message,
)
from .strategies import Strategy
from .view import GameView

logger = logging.getLogger("spade_catan.player")


def bare(jid: Any) -> str:
    return str(jid).split("/")[0]


class PlayerAgent(Agent):
    """The SPADE agent that plays one game with a strategy, and stops when it ends.

    To think asynchronously (a language model, a remote planner...), override ``decide``.

    Attributes:
        view: the last ``GameView``.
        color: mine, once the game starts.
        seats: color -> JID.
        strategy: how it thinks.
        winner: the color that won, when the game has ended.
    """

    _thinking: asyncio.Task[None] | None = None  # also if it could not be made

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        # as in Strategy: a subclass is another kind of player
        if "style" not in vars(cls):
            cls.style = cls.__name__

    def __init__(
        self,
        jid: str,
        password: str,
        referee: str,
        strategy: Strategy,
        negotiation_timeout: float = 1.0,
        mind_readers: Sequence[str] = (),
        **kwargs: Any,
    ) -> None:
        """
        Args:
            jid: the address of this agent.
            password: of its XMPP account.
            referee: the JID of the referee.
            strategy: how it thinks.
            negotiation_timeout: the seconds that it waits for the answers to an offer.
            mind_readers: the JIDs that are told how it reasons, usually those of boards.
            **kwargs: for ``spade.agent.Agent``, as ``port``.
        """
        super().__init__(jid, password, **kwargs)
        self.referee_jid = bare(referee)
        self.strategy = strategy
        self.negotiation_timeout = negotiation_timeout
        self.mind_readers = tuple(bare(j) for j in mind_readers)
        self.color: str | None = None
        self.seats: dict[str, str] = {}  # color -> jid
        self.view: GameView | None = None
        self.winner: str | None = None
        self._map: Any = None
        self._answers: dict[str, Offer] = {}  # negotiation -> what I proposed
        self._commitments: dict[str, tuple[str, Offer]] = {}  # with whom, what

    async def setup(self) -> None:
        """Adds its behaviours. If you override it, call this one too."""
        self.add_behaviour(self.Play(), template(GAME))
        self.add_behaviour(
            self.AnswerOffers(),
            template(TRADE, "cfp")
            | template(TRADE, "accept-proposal")
            | template(TRADE, "reject-proposal"),
        )

    async def decide(
        self, view: GameView, actions: list[Any], can_trade: bool
    ) -> dict[str, Any]:
        """The answer to the referee.

        If it takes too long, it is cancelled and the referee plays for this player.

        Args:
            view: what I know about the game.
            actions: every legal move.
            can_trade: whether a trade can be the answer.

        Returns:
            ``{"action": action}``, with one of ``actions``, or ``{"trade": trade}``, with
            what ``negotiate()`` returned.
        """
        if can_trade:
            offer = self.strategy.propose_trade(view)
            trade = await self.negotiate(offer) if offer else None
            if trade:
                return {"trade": trade}
        return {"action": self.strategy.choose_action(view, actions)}

    async def answer(self, offer: Offer, proposer: str) -> Offer | None:
        """Somebody wants to trade: as ``Strategy.answer_offer``, with ``self.view``."""
        return self.strategy.answer_offer(self.view, offer, proposer)

    async def choose(self, offer: Offer, proposals: dict[str, Offer]) -> str | None:
        """The answers to my ``offer``: as ``Strategy.choose_proposal``."""
        return self.strategy.choose_proposal(self.view, proposals)

    @property
    def style(self) -> str:
        """The kind of player: that of its strategy, or the name of a subclass."""
        return self.strategy.style

    async def _share(self, about: str, decision: str | None = None) -> None:
        """Tells the last reasoning to who may read my mind, and forgets it."""
        notes, self.strategy.notes = self.strategy.notes, []
        body = {"about": about, "style": self.style, "notes": notes}
        for jid in self.mind_readers:
            await self.send(make_message(jid, MIND, "inform", decision or "", body))

    async def negotiate(self, offer: Offer) -> dict[str, Any] | None:
        """Asks the other players, in my turn.

        Returns:
            The agreed trade, for ``decide`` to return it, or None.
        """
        negotiation = Negotiation(offer, self.negotiation_timeout)
        self.add_behaviour(negotiation, template(TRADE, thread=negotiation.thread))
        await negotiation.join()
        return negotiation.agreement

    def color_of(self, jid: Any) -> str | None:
        """Who plays with that JID."""
        return next((c for c, j in self.seats.items() if j == bare(jid)), None)

    def _update(self, body: dict[str, Any]) -> None:
        self.view = GameView(body["state"], self.color, self._map)

    async def _answer(self, msg: Message, body: dict[str, Any]) -> None:
        """Decides apart from ``Play``, which keeps listening to the referee."""
        try:
            answer = await self.decide(
                self.view, body["playable_actions"], body["can_trade"]
            )
        except Exception as error:  # the referee will play for me
            logger.warning("%s could not decide: %r", self.color, error)
            logger.debug("details", exc_info=True)
            self.strategy.note("error", f"I could not decide: {error!r}")
            answer = {"error": repr(error)}
        await self._share("decision", msg.thread)
        await self.send(reply_to(msg, "inform", answer))

    def _stop_thinking(self) -> None:
        if self._thinking and not self._thinking.done():
            self._thinking.cancel()

    def _keeps_word(self, body: dict[str, Any]) -> bool:
        """Did I agree to that trade, and can I still pay it?"""
        agreed = self._commitments.pop(body.get("negotiation"), None)
        offer = Offer.from_json(body.get("offer"))
        return (
            offer is not None
            and agreed == (body.get("with"), offer)
            and all(h >= w for h, w in zip(self.view.hand, offer.want))
        )

    async def stop(self, *args: Any, **kwargs: Any) -> None:
        self._stop_thinking()
        await super().stop(*args, **kwargs)

    class Play(CyclicBehaviour):
        """The conversation with the referee."""

        async def run(self) -> None:
            msg = await self.receive(timeout=10)
            if msg is None or bare(msg.sender) != self.agent.referee_jid:
                return
            me, body = self.agent, body_of(msg)
            kind = body.get("type")
            if kind == "before":
                me.color, me.seats = body["color"], body["players"]
                me._map = map_from_json(body["map"])
                me._update(body)
                await me._share("hello")
                await self.send(reply_to(msg, "agree", {}))
            elif me.view is None:
                return  # it needs the board first
            elif kind == "step":
                me._update(body)
            elif kind == "decide":
                me._update(body)
                me._stop_thinking()  # the referee no longer waits for the last one
                me._thinking = me.submit(me._answer(msg, body))
            elif kind == "confirm":
                performative = "agree" if me._keeps_word(body) else "refuse"
                await self.send(reply_to(msg, performative, {}))
            elif kind == "after":
                me._stop_thinking()
                me.winner = body["winning_color"]
                me.submit(me.stop())

    class AnswerOffers(CyclicBehaviour):
        """Contract Net, as participant: somebody wants to trade."""

        async def run(self) -> None:
            msg = await self.receive(timeout=10)
            if msg is None or self.agent.view is None:
                return
            me = self.agent
            proposer = me.color_of(msg.sender)
            if proposer is None or proposer == me.color:
                return
            performative = performative_of(msg)
            if performative == "cfp":
                offer = Offer.from_json(body_of(msg).get("offer"))
                answer = await self._consider(offer, proposer) if offer else None
                if not answer:
                    await self.send(reply_to(msg, "refuse", {}))
                    return
                me._answers[msg.thread] = answer
                await self.send(reply_to(msg, "propose", {"offer": answer.to_json()}))
                return
            answer = me._answers.pop(msg.thread, None)
            if performative == "accept-proposal" and answer:
                me._commitments[msg.thread] = (proposer, answer)
                await self.send(reply_to(msg, "inform", {}))

        async def _consider(self, offer: Offer, proposer: str) -> Offer | None:
            me = self.agent
            try:
                answer = await me.answer(offer, proposer)
            except Exception as error:  # noqa: BLE001 - whatever it is, I refuse
                logger.warning("%s could not answer: %r", me.color, error)
                me.strategy.note("error", f"I could not answer: {error!r}")
                answer = None
            await me._share(f"{proposer} offers {offer}")
            return answer


class Negotiation(OneShotBehaviour):
    """Contract Net, as initiator: asks everybody and takes the best proposal."""

    def __init__(self, offer: Offer, timeout: float) -> None:
        super().__init__()
        self.offer = offer
        self.timeout = timeout
        self.thread = f"trade-{uuid4().hex}"
        self.agreement: dict[str, Any] | None = None

    async def run(self) -> None:
        me: PlayerAgent = self.agent
        peers = {c: jid for c, jid in me.seats.items() if c != me.color}
        for jid in peers.values():
            await self._tell(jid, "cfp", {"offer": self.offer.to_json()})

        proposals: dict[str, Offer] = {}
        async for color, msg in self._answers(set(peers)):
            proposal = Offer.from_json(body_of(msg).get("offer"))
            if performative_of(msg) == "propose" and proposal:
                proposals[color] = proposal

        chosen = await self._choose(proposals) if proposals else None
        for color in proposals:
            verdict = "accept-proposal" if color == chosen else "reject-proposal"
            await self._tell(peers[color], verdict, {})
        if chosen is None:
            return
        # The peer acknowledges, so it knows of the deal before the referee asks.
        async for _, msg in self._answers({chosen}):
            if performative_of(msg) == "inform":
                self.agreement = {
                    "with": chosen,
                    "offer": proposals[chosen].to_json(),
                    "negotiation": self.thread,
                }
        logger.debug("%s: %s with %s", me.color, proposals[chosen], chosen)

    async def _choose(self, proposals: dict[str, Offer]) -> str | None:
        try:
            return await self.agent.choose(self.offer, proposals)
        except Exception as error:  # noqa: BLE001 - no deal
            logger.warning("%s could not choose: %r", self.agent.color, error)
            return None

    async def _tell(self, jid: str, performative: str, body: dict[str, Any]) -> None:
        await self.send(make_message(jid, TRADE, performative, self.thread, body))

    async def _answers(self, pending: set[str]):
        """One message of each pending player, until the timeout."""
        clock = asyncio.get_running_loop().time
        deadline = clock() + self.timeout
        while pending and (left := deadline - clock()) > 0:
            msg: Message | None = await wait_message(self, left)
            color = self.agent.color_of(msg.sender) if msg else None
            if color in pending:
                pending.discard(color)
                yield color, msg
