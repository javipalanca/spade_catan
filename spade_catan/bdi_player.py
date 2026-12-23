"""A player that reasons with beliefs, desires and intentions, in AgentSpeak."""

import asyncio
from pathlib import Path
from typing import Any

import agentspeak as asp
from agentspeak.runtime import Intention
from spade.events import Event
from spade_bdi.bdi import BDIAgent

from .player import PlayerAgent
from .protocol import Offer
from .strategies import HeuristicStrategy, plain
from .view import COSTS, GameView

PROGRAM = Path(__file__).with_name("bdi_player.asl")
#: Actions whose use depends on what I want to build.
MEANS = ("PLAY_YEAR_OF_PLENTY", "PLAY_MONOPOLY", "PLAY_ROAD_BUILDING", "MARITIME_TRADE")


class BDIPlayer(PlayerAgent, BDIAgent):
    """The program decides what to do; ``HeuristicStrategy`` only finds where.

    It is also a ``BDIAgent`` of SPADE-BDI, so its beliefs are in ``self.bdi``. Its notes
    are the trace of the AgentSpeak interpreter, not an explanation written afterwards.
    """

    style = "bdi"

    def __init__(
        self,
        jid: str,
        password: str,
        referee: str,
        asl: str | Path = PROGRAM,
        reasoning_timeout: float = 2.0,
        **kwargs: Any,
    ) -> None:
        """
        Args:
            jid: the address of this agent.
            password: of its XMPP account.
            referee: the JID of the referee.
            asl: the file of the AgentSpeak program.
            reasoning_timeout: the seconds that the program has to answer a goal.
            **kwargs: for ``PlayerAgent``.
        """
        self.reasoning_timeout = reasoning_timeout
        if Path(asl) != PROGRAM:
            self.style = f"bdi {Path(asl).stem}"
        self._outcome: asyncio.Future[tuple[str, str]] | None = None
        super().__init__(
            jid, password, referee, HeuristicStrategy(), asl=str(asl), **kwargs
        )
        self.events.add_listener(self._trace)

    # ----- the actions of the program -----
    def add_custom_actions(self, actions: asp.Actions) -> None:
        """The actions that answer a goal. Override it to add yours, and call this one."""
        for name, arity in (
            (".play", 1),
            (".negotiate", 1),
            (".accept", 0),
            (".counter", 0),
            (".refuse", 0),
        ):
            actions.add(name, arity)(self._answer_with(name[1:]))

    def _answer_with(self, name: str) -> Any:
        def action(agent: Any, term: asp.Literal, intention: Intention) -> Any:
            args = [str(asp.grounded(arg, intention.scope)) for arg in term.args]
            if self._outcome and not self._outcome.done():
                self._outcome.set_result((name, *args))
            yield

        return action

    async def reason(self, goal: str, *args: str) -> tuple[str, ...]:
        """Adopts a goal and waits for the action that the program answers with.

        Returns:
            The name of the action and its arguments, as ``("play", "roll")``.
        """
        self._outcome = asyncio.get_running_loop().create_future()
        term = asp.Literal(goal, tuple(asp.Literal(a) for a in args))
        self.bdi_intention_buffer.append(
            (asp.Trigger.addition, asp.GoalType.achievement, term, Intention())
        )
        self.bdi.wake()
        try:
            return await asyncio.wait_for(self._outcome, self.reasoning_timeout)
        except TimeoutError:
            raise RuntimeError(f"no plan answered !{goal}") from None
        finally:
            self._outcome = None

    # ----- perception -----
    def _perceive(self, view: GameView) -> dict[str, str]:
        """The beliefs about my hand; returns the name of each possible goal."""
        goals = {goal.lower(): goal for goal in self.strategy.goals(view)}
        committed = self._committed()
        if committed:
            self.strategy.note("intention", f"I am committed to {plain(committed)}")
        hand = view.hand
        self.bdi.set_beliefs(
            "missing",
            [
                (name, sum(max(c - h, 0) for h, c in zip(hand, COSTS[goal])))
                for name, goal in goals.items()
            ],
        )
        self.bdi.set_beliefs(
            "leader",
            [
                c.lower()
                for c in view.opponents
                if view.public_points(c) >= view.vps_to_win - 2
            ],
        )
        return goals

    async def decide(
        self, view: GameView, actions: list[Any], can_trade: bool
    ) -> dict[str, Any]:
        by_type: dict[str, list[Any]] = {}
        for action in actions:
            by_type.setdefault(action[1].lower(), []).append(action)
        goals = self._perceive(view)
        believe = self.bdi.set_beliefs
        believe("can", list(by_type))
        believe("forced", list(by_type) if len(by_type) == 1 else [])
        believe(
            "useful",
            [
                (kind.lower(), name)
                for name, goal in goals.items()
                for kind in MEANS
                if self.strategy.useful(
                    view, by_type.get(kind.lower(), ()), COSTS[goal]
                )
            ],
        )
        believe(
            "tradeable",
            [n for n, g in goals.items() if self.strategy.offer_for(view, COSTS[g])],
        )
        believe("market", ["open"] if can_trade else [])
        believe("robbed", [()] if self.strategy.robbed(view) else [])
        believe("rich", [()] if sum(view.hand) > 7 else [])

        verb, *args = await self.reason("decide")
        if verb == "negotiate":
            offer = self.strategy.offer_for(view, COSTS[goals[args[0]]])
            trade = await self.negotiate(offer) if offer else None
            if trade:
                return {"trade": trade}
            self.strategy.note("trade", f"nobody took {offer}")
            believe("market", [])  # until the next decision
            verb, *args = await self.reason("decide")
        if verb != "play" or args[0] not in by_type:
            raise RuntimeError(f"the program answered .{verb}({', '.join(args)})")
        options = by_type[args[0]]
        cost = COSTS[goals.get(self._committed() or "") or self.strategy.goal(view)]
        useful = self.strategy.useful(view, options, cost)
        return {"action": self.strategy.best(view, useful or options, cost)}

    def _committed(self) -> str | None:
        for belief in self.bdi_agent.beliefs.get(("committed", 1), ()):
            return str(belief.args[0])
        return None

    async def answer(self, offer: Offer, proposer: str) -> Offer | None:
        view = self.view
        goals = self._perceive(view)
        answers = {
            name: self.strategy.answer_for(view, offer, COSTS[goal])
            for name, goal in goals.items()
        }
        self.bdi.set_beliefs(
            "gains",
            [
                ("accept" if answer == offer else "counter", name)
                for name, answer in answers.items()
                if answer
            ],
        )
        verb, *_ = await self.reason("answer", proposer.lower())
        if verb == "accept":
            return offer
        if verb == "counter":
            return answers.get(self._committed() or "")
        return None

    async def choose(self, offer: Offer, proposals: dict[str, Offer]) -> str | None:
        chosen = await super().choose(offer, proposals)
        self.strategy.note(
            "trade", f"I take the proposal of {chosen}" if chosen else "none is good"
        )
        return chosen

    # ----- its mind, from the events of spade_bdi -----
    def _trace(self, event: Event) -> None:
        data, note = event.data, self.strategy.note
        if event.kind in ("bdi.belief.added", "bdi.belief.removed"):
            sign = "+" if event.kind.endswith("added") else "-"
            if data["functor"] == "committed":
                kept = "I commit to" if sign == "+" else "I drop"
                goal = plain(data["belief"].split("(")[1].rstrip(")"))
                note("intention", f"{kept} {goal}")
            else:
                note("belief", f"{sign}{data['belief']}")
        elif event.kind == "bdi.plan.selected":
            line = (data.get("plan") or {}).get("line")
            note("plan", self._plan_head(line) if line else data["event"])
        elif event.kind == "bdi.action":
            note("action", f"{data['action']}({', '.join(data.get('args') or ())})")
        elif event.kind in ("bdi.goal.failed", "bdi.intention.failed"):
            note("error", f"{data.get('event')}: {data.get('error')}")

    def _plan_head(self, line: int) -> str:
        """The plan as the program says it: when it applies, and where it is."""
        text = " ".join(self.asl_source.splitlines()[line - 1 :])
        return f"{text.partition('<-')[0].strip()}  (line {line})"
