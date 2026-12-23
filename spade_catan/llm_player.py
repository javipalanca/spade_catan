"""A player that asks a language model, through the providers of spade_llm."""

from typing import Any, Literal

from catanatron.models.enums import RESOURCES
from pydantic import BaseModel, Field
from spade_llm.context import ContextManager
from spade_llm.providers import BaseLLMProvider

from .player import PlayerAgent
from .protocol import Offer, describe
from .strategies import HeuristicStrategy, lacking, plain
from .view import COSTS, GameView

Resource = Literal["WOOD", "BRICK", "SHEEP", "WHEAT", "ORE"]

SYSTEM = """You play Settlers of Catan against other agents and you want to win.
Costs: road = wood + brick; settlement (1 point) = wood + brick + sheep + wheat;
city (2 points, replaces a settlement) = 2 wheat + 3 ore; development card = sheep +
wheat + ore. The longest road (5 or more) and the largest army (3 knights or more) give
2 points each. With more than 7 cards, a 7 makes you discard half.
Reason briefly, and answer only with what is asked."""


class Decision(BaseModel):
    reasoning: str = Field(description="Why, in one or two sentences")
    option: int = Field(description="The number of the chosen option")
    trade_give: list[Resource] = Field(
        default=[],
        description="Only to propose a trade: the cards you give (else empty)",
    )
    trade_want: list[Resource] = Field(
        default=[],
        description="Only to propose a trade: the cards you want (else empty)",
    )
    plan: str = Field(
        default="", description="A note to yourself for your next decisions"
    )


class OfferAnswer(BaseModel):
    reasoning: str = Field(description="Why, in one sentence")
    answer: Literal["accept", "counter", "refuse"]
    ask_instead: list[Resource] = Field(
        default=[],
        description="Only for a counter-offer: what they should give you (else empty)",
    )


class ProposalChoice(BaseModel):
    reasoning: str = Field(description="Why, in one sentence")
    player: str | None = Field(description="Whose proposal you take, or null")


class LLMPlayer(PlayerAgent):
    """The model chooses among the legal options, numbered.

    With only one option it is not asked. Each question is a new conversation: what it
    remembers is the ``plan`` that it writes for itself.

    It needs the extra ``llm``.
    """

    def __init__(
        self,
        jid: str,
        password: str,
        referee: str,
        provider: BaseLLMProvider,
        **kwargs: Any,
    ) -> None:
        """
        Args:
            jid: the address of this agent.
            password: of its XMPP account.
            referee: the JID of the referee.
            provider: the model, through SPADE-LLM.
            **kwargs: for ``PlayerAgent``.
        """
        super().__init__(jid, password, referee, HeuristicStrategy(), **kwargs)
        self.provider = provider
        self.plan = ""
        self._schemas = True  # whether the server understands them
        self._last_proposal_turn = -1

    @property
    def style(self) -> str:
        model = getattr(self.provider, "model", "")
        return f"llm {model.split('/')[-1]}".strip()

    async def _ask(self, question: str, schema: type[BaseModel]) -> Any:
        if self._schemas:
            try:
                answer = await self._complete(question, schema, schema)
            except Exception:  # noqa: BLE001 - some servers do not support schemas
                answer = await self._complete(
                    question + describe_schema(schema), schema
                )
                self._schemas = False  # it works this way: go on like this
        else:
            answer = await self._complete(question + describe_schema(schema), schema)
        self.strategy.note("reasoning", answer.reasoning)
        return answer

    async def _complete(
        self, question: str, model: type[BaseModel], schema: Any = None
    ) -> Any:
        context = ContextManager(system_prompt=SYSTEM)
        context.add_message_dict({"role": "user", "content": question}, "game")
        response = await self.provider.get_llm_response(
            context, conversation_id="game", output_schema=schema
        )
        answer = response.get("structured")
        if isinstance(answer, model):
            return answer
        return model.model_validate_json(find_json(response.get("text")))

    async def decide(
        self, view: GameView, actions: list[Any], can_trade: bool
    ) -> dict[str, Any]:
        if len(actions) == 1:
            self.strategy.note("rule", "only one option: the model is not asked")
            return {"action": actions[0]}
        # a proposal per turn, as the others
        can_trade = can_trade and view.turn != self._last_proposal_turn
        options = [f"{i}. {describe_action(view, a)}" for i, a in enumerate(actions, 1)]
        if can_trade and sum(view.hand):
            options.insert(0, "0. propose a trade to the other players (say which)")
        question = "\n".join(
            [describe_table(view), f"Your plan: {self.plan or 'none yet'}"]
            + ["Your options:", *options]
        )
        decision = await self._ask(question, Decision)
        self.plan = decision.plan[:500]
        self.strategy.note("intention", self.plan)
        if decision.option == 0 and can_trade:
            self._last_proposal_turn = view.turn
            offer = make_offer(decision.trade_give, decision.trade_want)
            if offer and all(h >= g for h, g in zip(view.hand, offer.give)):
                self.strategy.note("trade", f"I propose {offer}")
                trade = await self.negotiate(offer)
                if trade:
                    return {"trade": trade}
                self.strategy.note("trade", "no deal")
            else:
                self.strategy.note("error", "that trade is not possible")
            return await self.decide(view, actions, False)
        if not 1 <= decision.option <= len(actions):
            raise ValueError(f"{decision.option} is not one of the options")
        return {"action": actions[decision.option - 1]}

    async def answer(self, offer: Offer, proposer: str) -> Offer | None:
        view = self.view
        if any(h < w for h, w in zip(view.hand, offer.want)):
            self.strategy.note("rule", "I do not have it: the model is not asked")
            return None
        question = (
            f"{describe_table(view)}\nYour plan: {self.plan or 'none yet'}\n"
            f"{proposer} gives you {describe(offer.give)} for your "
            f"{describe(offer.want)}. Do you accept, refuse, or ask for something else?"
        )
        answer = await self._ask(question, OfferAnswer)
        if answer.answer == "accept":
            return offer
        if answer.answer == "counter":
            give = cards(answer.ask_instead)
            return Offer.from_json({"give": list(give), "want": list(offer.want)})
        return None

    async def choose(self, offer: Offer, proposals: dict[str, Offer]) -> str | None:
        view = self.view
        possible = {
            color: proposal
            for color, proposal in proposals.items()
            if all(h >= g for h, g in zip(view.hand, proposal.give))
        }
        if not possible:
            return None
        if list(possible.values()) == [offer]:  # just what I asked for
            return next(iter(possible))
        lines = [
            f"{color}: you give {describe(p.give)}, you get {describe(p.want)}"
            for color, p in possible.items()
        ]
        question = "\n".join(
            [describe_table(view), "You asked for a trade. They propose:", *lines]
        )
        choice = await self._ask(question, ProposalChoice)
        return choice.player if choice.player in possible else None


def find_json(text: str | None) -> str:
    """The JSON object of an answer that may have something around it."""
    text = text or ""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start >= 0 else text


def describe_schema(schema: type[BaseModel]) -> str:
    lines = []
    for name, field in schema.model_fields.items():
        kind = str(field.annotation).replace("typing.", "")
        if isinstance(field.annotation, type):
            kind = field.annotation.__name__
        lines.append(
            f'  "{name}": {kind}'
            + (f" - {field.description}" if field.description else "")
        )
    return "\n\nAnswer only with a JSON object with these fields:\n" + "\n".join(lines)


def cards(names: list[str]) -> tuple[int, ...]:
    return tuple(names.count(r) for r in RESOURCES)


def make_offer(give: list[str], want: list[str]) -> Offer | None:
    return Offer.from_json({"give": list(cards(give)), "want": list(cards(want))})


def describe_table(view: GameView) -> str:
    """The game in a few lines."""
    hand = view.hand
    lines = [
        f"You are {view.color}. {view.vps_to_win} points win. Turn {view.turn}.",
        f"You have {view.points} points and these cards: {describe(hand) or 'none'}.",
    ]
    for goal, cost in COSTS.items():
        lack = lacking(hand, cost)
        lines.append(f"- For a {plain(goal)} you lack: {lack or 'nothing'}")
    for color, (points, held, road, knights) in view.rivals().items():
        lines.append(
            f"{color}: {points} points, {held} cards, road of {road}, {knights} knights"
        )
    return "\n".join(lines)


def describe_place(view: GameView, node: int) -> str:
    """Its production: the odds of each resource in 36 rolls."""
    yields = view.production(node)
    produced = [f"{r.lower()} {round(p * 36)}/36" for r, p in yields.items()]
    return ", ".join(produced) or "nothing"


def describe_action(view: GameView, action: list[Any]) -> str:
    _, kind, value = action
    text = plain(kind)
    if kind in ("BUILD_SETTLEMENT", "BUILD_CITY"):
        return f"{text} on node {value} (produces {describe_place(view, value)})"
    if kind == "BUILD_ROAD":
        ends = [
            f"node {n}, free, would produce {describe_place(view, n)}"
            for n in value
            if n in view.free_nodes
        ]
        return f"{text} {value[0]}-{value[1]}" + (
            f" (reaches {'; '.join(ends)})" if ends else ""
        )
    if kind == "MOVE_ROBBER":
        coordinate, victim = value
        tile = view.map.land_tiles[tuple(coordinate)]
        owners = [
            view.buildings[n][0] for n in tile.nodes.values() if n in view.buildings
        ]
        where = f"{(tile.resource or 'desert').lower()} {tile.number or ''}".strip()
        return f"{text} to {where} (built there: {', '.join(owners) or 'nobody'})" + (
            f" and rob {victim}" if victim else ""
        )
    if kind == "MARITIME_TRADE":
        paid = [r for r in value[:4] if r]
        return f"give {len(paid)} {paid[0].lower()} to the bank for {value[4].lower()}"
    if value is None:
        return text
    if isinstance(value, list):
        return f"{text}: {' + '.join(str(v).lower() for v in value)}"
    return f"{text}: {str(value).lower()}"
