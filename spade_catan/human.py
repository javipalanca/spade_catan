"""A player that asks a person, through the page of a board."""

import asyncio
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from spade.behaviour import CyclicBehaviour

from .player import PlayerAgent, bare
from .protocol import HUMAN, Offer, body_of, make_message, template
from .strategies import Action, Strategy
from .view import GameView

#: What is wrong with an answer, in a ``ValueError``, or what it means.
Reader = Callable[[dict[str, Any]], Any]


class Person(Strategy):
    """It never decides: the person does."""

    style = "human"

    def choose_action(self, view: GameView, actions: list[Action]) -> Action:
        raise NotImplementedError


class HumanPlayer(PlayerAgent):
    """Its boards show each question, and send back what the person chooses.

    It is an agent as the others: the referee and the rivals notice no difference. It
    needs at least one board among its ``mind_readers``.
    """

    style = "human"

    def __init__(self, jid: str, password: str, referee: str, **kwargs: Any) -> None:
        super().__init__(jid, password, referee, Person(), **kwargs)
        if not self.mind_readers:
            raise ValueError("a human needs a board to play")
        self._no_deal = ""  # why my last offer ended in nothing
        self._questions: dict[str, asyncio.Future[dict[str, Any]]] = {}

    async def setup(self) -> None:
        await super().setup()
        self.add_behaviour(self.Listen(), template(HUMAN))

    async def ask(
        self, about: str, read: Reader, wait: float | None = None, **details: Any
    ) -> Any:
        """Asks until the answer is right.

        Args:
            about: the kind of question.
            read: gives the meaning of an answer, or raises a ``ValueError`` with what is
                wrong in it.
            wait: the seconds to answer.
            **details: what the page needs to ask it.

        Raises:
            TimeoutError: nobody answered in time.
        """
        clock = asyncio.get_running_loop().time
        deadline = None if wait is None else clock() + wait
        while True:
            thread = uuid4().hex
            answer = self._questions[thread] = (
                asyncio.get_running_loop().create_future()
            )
            left = None if deadline is None else max(deadline - clock(), 0)
            question = {"about": about, "seconds": left, **details}
            try:
                await self._tell("request", thread, question)
                try:
                    return read(await asyncio.wait_for(answer, left))
                except ValueError as error:
                    details["error"] = str(error)
            finally:  # also if the referee no longer waits
                del self._questions[thread]
                await self._tell("cancel", thread, {})

    async def _tell(self, performative: str, thread: str, body: dict[str, Any]) -> None:
        for board in self.mind_readers:
            await self.send(make_message(board, HUMAN, performative, thread, body))

    # ----- what the person decides -----
    async def decide(
        self, view: GameView, actions: list[Any], can_trade: bool
    ) -> dict[str, Any]:
        def read(answer: dict[str, Any]) -> Action | Offer:
            if "offer" not in answer:
                option = answer.get("action")
                if type(option) is not int or not 0 <= option < len(actions):
                    raise ValueError("that is not one of your options")
                return actions[option]
            offer = Offer.from_json(answer["offer"])
            if not can_trade or offer is None:
                raise ValueError("that trade is not possible")
            if any(h < g for h, g in zip(view.hand, offer.give)):
                raise ValueError("you do not have those cards")
            return offer

        details = {"actions": actions, "can_trade": can_trade, "hand": view.hand}
        while True:
            chosen = await self.ask("move", read, **details)
            if not isinstance(chosen, Offer):
                return {"action": chosen}
            self._no_deal = "nobody accepted that trade"
            trade = await self.negotiate(chosen)
            if trade:
                return {"trade": trade}
            details["error"] = self._no_deal

    async def choose(self, offer: Offer, proposals: dict[str, Offer]) -> str | None:
        self._no_deal = "there was no deal"
        hand = self.view.hand
        possible = {
            color: proposal.to_json()
            for color, proposal in proposals.items()
            if all(h >= g for h, g in zip(hand, proposal.give))
        }
        if not possible:
            self._no_deal = "they asked for cards that you do not have"
            return None

        def read(answer: dict[str, Any]) -> str | None:
            if answer.get("choose") not in (None, *possible):
                raise ValueError("that player did not accept")
            return answer.get("choose")

        return await self.ask(
            "proposals", read, offer=offer.to_json(), proposals=possible, hand=hand
        )

    async def answer(self, offer: Offer, proposer: str) -> Offer | None:
        hand = self.view.hand
        if any(h < w for h, w in zip(hand, offer.want)):
            return None  # I cannot pay it: there is nothing to decide

        def read(answer: dict[str, Any]) -> Offer | None:
            if answer.get("answer") == "refuse":
                return None
            if answer.get("answer") == "accept":
                return offer
            counter = Offer.from_json(
                {"give": answer.get("give"), "want": list(offer.want)}
            )
            if answer.get("answer") != "counter" or counter is None:
                raise ValueError("that trade is not possible")
            return counter

        try:
            return await self.ask(
                "offer",
                read,
                # so that the answer arrives before the proposer stops waiting
                wait=self.negotiation_timeout * 0.9,
                offer=offer.to_json(),
                proposer=proposer,
                hand=hand,
            )
        except TimeoutError:
            return None

    class Listen(CyclicBehaviour):
        """What the person chose, from the boards."""

        async def run(self) -> None:
            msg = await self.receive(timeout=10)
            if msg is None or bare(msg.sender) not in self.agent.mind_readers:
                return
            answer = self.agent._questions.get(msg.thread)
            if answer and not answer.done():
                answer.set_result(body_of(msg))
