"""What the agents say to each other.

Two conversations, told apart by the ``protocol`` metadata of the messages:

``catan-game``, between the referee and everybody else (``type`` in the body):

    before    request  referee -> player     board and seats; answered with agree
    decide    request  referee -> player     answered with an action or a trade
    confirm   request  referee -> player     "did you agree to this trade?";
                                             answered with agree or refuse
    step      inform   referee -> everybody  what just happened
    after     inform   referee -> everybody  the result

``catan-trade``, between players, without the referee: a FIPA Contract Net.

    cfp -> propose | refuse -> accept-proposal | reject-proposal -> inform

``catan-mind``, from each player to who may read its mind (the board): an inform with
how it reached its last answer. The referee and the other players never see it.

``catan-human``, between a player that is a person and the board where it plays:

    request (a question) -> inform (what the person chose), or cancel (too late)
"""

import asyncio
import json
from dataclasses import dataclass
from typing import Any

from catanatron.models.enums import RESOURCES
from spade.behaviour import CyclicBehaviour
from spade.message import Message
from spade.template import Template

GAME = "catan-game"
TRADE = "catan-trade"
MIND = "catan-mind"
HUMAN = "catan-human"


def make_message(
    to: str, protocol: str, performative: str, thread: str, body: dict[str, Any]
) -> Message:
    return Message(
        to=str(to),
        thread=thread,
        body=json.dumps(body),
        metadata={"protocol": protocol, "performative": performative},
    )


def reply_to(msg: Message, performative: str, body: dict[str, Any]) -> Message:
    reply = msg.make_reply()
    reply.set_metadata("performative", performative)
    reply.body = json.dumps(body)
    return reply


async def wait_message(behaviour: CyclicBehaviour, timeout: float) -> Message | None:
    """``receive()``, for loops: it ends the behaviour if somebody has killed it.

    A killed behaviour does not wait, so a loop until a deadline would block everybody.
    """
    msg = await behaviour.receive(timeout=timeout)
    if msg is None and behaviour.is_killed():
        raise asyncio.CancelledError  # as receive() does, if it was already waiting
    return msg


def performative_of(msg: Message) -> str | None:
    return msg.get_metadata("performative")


def body_of(msg: Message) -> dict[str, Any]:
    """The body of a message, or ``{}`` if it is not a JSON object."""
    try:
        body = json.loads(msg.body)
    except (TypeError, ValueError):
        return {}
    return body if isinstance(body, dict) else {}


def template(protocol: str, performative: str | None = None, thread: str | None = None):
    result = Template(thread=thread)
    result.set_metadata("protocol", protocol)
    if performative:
        result.set_metadata("performative", performative)
    return result


@dataclass(frozen=True)
class Offer:
    """A trade, always from the side of the player whose turn it is.

    It is immutable, and two equal offers are ``==``.

    Attributes:
        give: what that player gives: five amounts, of wood, brick, sheep, wheat and ore.
        want: what it receives.
    """

    give: tuple[int, ...]
    want: tuple[int, ...]

    @property
    def value(self) -> tuple[int, ...]:
        """The value of Catanatron's OFFER_TRADE action."""
        return self.give + self.want

    def to_json(self) -> dict[str, list[int]]:
        """As it travels in the messages: ``{"give": [...], "want": [...]}``."""
        return {"give": list(self.give), "want": list(self.want)}

    @classmethod
    def from_json(cls, data: Any) -> "Offer | None":
        """The offer, or None if ``data`` is not a legal one.

        Neither side can be empty, and a resource cannot be on both.
        """
        if not isinstance(data, dict):
            return None
        sides = []
        for key in ("give", "want"):
            side = data.get(key)
            if not isinstance(side, list) or len(side) != len(RESOURCES):
                return None
            if any(type(n) is not int or n < 0 for n in side) or not sum(side):
                return None
            sides.append(tuple(side))
        if any(g and w for g, w in zip(*sides)):
            return None  # the same resource on both sides
        return cls(*sides)

    def __str__(self) -> str:
        return f"{describe(self.give)} for {describe(self.want)}"


def describe(cards: tuple[int, ...]) -> str:
    return " + ".join(f"{n} {r.lower()}" for n, r in zip(cards, RESOURCES) if n)
