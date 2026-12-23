"""An agent that follows the game and tells it."""

import asyncio
from collections.abc import Callable
from typing import Any

from spade.agent import Agent
from spade.behaviour import CyclicBehaviour
from spade.message import Message
from spade.template import BaseTemplate

from .player import bare
from .protocol import GAME, Offer, body_of, template

#: Not worth a line each.
QUIET = {"END_TURN", "DISCARD_RESOURCE"}


class SpectatorAgent(Agent):
    """Follows a game and tells it line by line.

    To do something else with what happens, override ``on_before``, ``on_step`` and
    ``on_after``. Each receives the body of a message of the referee.

    Attributes:
        finished: an ``asyncio.Event``, set when the game ends.
    """

    def __init__(
        self,
        jid: str,
        password: str,
        referee: str,
        tell: Callable[[str], None] = print,
        **kwargs: Any,
    ) -> None:
        """
        Args:
            jid: the address of this agent.
            password: of its XMPP account.
            referee: the JID of the referee.
            tell: what to do with each line.
            **kwargs: for ``spade.agent.Agent``.
        """
        super().__init__(jid, password, **kwargs)
        self.referee_jid = bare(referee)
        self.tell = tell
        self.finished = asyncio.Event()  # the game, not the agent

    async def setup(self) -> None:
        self.add_behaviour(self.Watch(), self.what_i_hear())

    def what_i_hear(self) -> BaseTemplate:
        """The messages that it listens to."""
        return template(GAME)

    class Watch(CyclicBehaviour):
        async def run(self) -> None:
            msg = await self.receive(timeout=10)
            if msg is None:
                return
            if bare(msg.sender) != self.agent.referee_jid:
                self.agent.on_other(msg)
                return
            body = body_of(msg)
            kind = body.get("type")
            if kind == "before":
                self.agent.on_before(body)
            elif kind == "step":
                self.agent.on_step(body)
            elif kind == "after":
                self.agent.on_after(body)
                self.agent.finished.set()

    def on_other(self, msg: Message) -> None:
        """Somebody that is not the referee."""

    def on_before(self, body: dict[str, Any]) -> None:
        """The game is about to start."""

    def on_step(self, body: dict[str, Any]) -> None:
        """Something happened."""
        line = narrate(body["record"])
        if line:
            points = " ".join(f"{c[0]}{p}" for c, p in body["points"].items())
            self.tell(f"[{body['turn']:>3} | {points}] {line}")

    def on_after(self, body: dict[str, Any]) -> None:
        """The game is over. This agent stops, unless you override it."""
        winner = body["winning_color"] or "nobody"
        self.tell(f"{winner} wins after {body['turns']} turns")
        self.submit(self.stop())


def narrate(record: list[Any]) -> str | None:
    (color, kind, value), result = record
    if kind in QUIET:
        return None
    if kind == "ROLL":
        return f"{color} rolls {sum(result)}"
    if kind == "CONFIRM_TRADE":
        offer = Offer(tuple(value[:5]), tuple(value[5:10]))
        return f"{color} trades {offer} with {value[10]}"
    if kind == "MARITIME_TRADE":
        paid = [r for r in value[:4] if r]
        return f"{color} pays {len(paid)} {paid[0].lower()} to the bank for {value[4].lower()}"
    if kind == "MOVE_ROBBER":
        return f"{color} moves the robber" + (
            f" and robs {value[1]}" if value[1] else ""
        )
    what = kind.lower().replace("_", " ")
    return f"{color}: {what}" + (f" {value}" if value is not None else "")
