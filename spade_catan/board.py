"""An agent that shows the game in the browser."""

import asyncio
import json
import math
from collections import deque
from importlib.resources import files
from typing import Any

from aiohttp import web
from catanatron.models.map import PORT_DIRECTION_TO_NODEREFS, LandTile, Port
from catanatron.serialization import map_from_json
from spade.message import Message
from spade.template import BaseTemplate

from .player import bare
from .protocol import (
    GAME,
    HUMAN,
    MIND,
    TRADE,
    Offer,
    body_of,
    describe,
    make_message,
    performative_of,
    template,
)
from .spectator import SpectatorAgent, narrate
from .stats import game_stats
from .web import guarded, read_json, refuse

#: Where each corner is, in degrees (the hexagons stand on a vertex, y goes down).
CORNERS = {
    "NORTH": -90,
    "NORTHEAST": -30,
    "SOUTHEAST": 30,
    "SOUTH": 90,
    "SOUTHWEST": 150,
    "NORTHWEST": -150,
}


class BoardAgent(SpectatorAgent):
    """Keeps every step of the game, for a page that plays them at any speed.

    It lives on after the game, until somebody stops it. When the players are in its
    process it also shows their negotiations, which nobody else can see. Players tell it
    how they reason if it is one of their ``mind_readers``, and the referee what cards
    they have if it is one of its ``hand_viewers``.

    If one of the players is a person, it plays in this page. Until the game ends the
    page hides then what that person must not see.

    Attributes:
        frames: every step of the game so far.
        result: how it ended, or None.
        stats: the tables of ``game_stats()``, when it is over.
        human: the JID of the person that plays in this page, if any.
    """

    def __init__(self, *args: Any, web_port: int | None = None, **kwargs: Any) -> None:
        """
        Args:
            *args: as in ``SpectatorAgent``.
            web_port: where to serve the page. None: nowhere.
            **kwargs: as in ``SpectatorAgent``.
        """
        super().__init__(*args, **kwargs)
        self.web_port = web_port
        self.layout: dict[str, Any] | None = None
        self.frames: list[dict[str, Any]] = []
        self.result: dict[str, Any] | None = None
        self.stats: dict[str, Any] | None = None  # when it is over
        self._colors: dict[str, str] = {}  # jid -> color
        self._talk: list[dict[str, str]] = []  # since the last step
        self._talks: deque[list[dict[str, str]]] = deque()  # one per step sent
        self._thoughts: list[dict[str, Any]] = []  # since the last step
        self._styles: dict[str, str] = {}  # color -> kind of player
        self.human: str | None = None  # the JID of the person that plays here
        self.question: dict[str, Any] | None = None  # what the person has to decide
        self._deadline: float | None = None  # of the question
        self._asked: dict[str, Offer] = {}  # negotiation -> the first offer

    async def setup(self) -> None:
        await super().setup()
        self.container.add_message_hook(self)
        if self.web_port:
            self.web.add_get("/", self._page, None, raw=True)
            self.web.add_get("/game", self._game, None, raw=True)
            self.web.add_post("/answer", guarded(self.take_answer), None, raw=True)
            await self.web.start(port=self.web_port)

    async def stop(self, *args: Any, **kwargs: Any) -> None:
        self.container.remove_message_hook(self)  # if the game did not end
        await super().stop(*args, **kwargs)

    def what_i_hear(self) -> BaseTemplate:
        # In one mailbox: a thought must be read before the step that it explains.
        return super().what_i_hear() | template(MIND) | template(HUMAN)

    def on_other(self, msg: Message) -> None:
        if msg.get_metadata("protocol") == MIND:
            thought = {"jid": bare(msg.sender), "decision": msg.thread or None}
            self._thoughts.append({**body_of(msg), **thought})
            if self._thoughts[-1].get("style") == "human":
                self.human = bare(msg.sender)  # it says hello before the first step
        elif bare(msg.sender) == self.human:
            self._on_question(msg)

    def _on_question(self, msg: Message) -> None:
        if performative_of(msg) == "request":
            self.question = {**body_of(msg), "id": msg.thread}
            left = self.question.get("seconds")
            now = asyncio.get_running_loop().time()
            self._deadline = None if left is None else now + left
        elif self.question and self.question["id"] == msg.thread:
            self.question = None

    # ----- the game -----
    def on_before(self, body: dict[str, Any]) -> None:
        self._colors = {jid: color for color, jid in body["players"].items()}
        self.layout = {**layout(body["map"]), "vps_to_win": body["vps_to_win"]}

    def _thoughts_until(self, decision: str) -> list[dict[str, Any]]:
        """What the players thought for this step, who decided it first."""
        last = next(
            (i for i, t in enumerate(self._thoughts) if t["decision"] == decision), -1
        )
        taken, self._thoughts = self._thoughts[: last + 1], self._thoughts[last + 1 :]
        result = []
        for thought in taken[-1:] + taken[:-1]:
            color = self._colors.get(thought["jid"])
            if color is None:
                continue
            self._styles[color] = thought["style"]
            if thought["notes"]:
                result.append(
                    {
                        "color": color,
                        "about": thought["about"],
                        "style": thought["style"],
                        "notes": thought["notes"],
                    }
                )
        return result

    def on_step(self, body: dict[str, Any]) -> None:
        hands = body.get("hands")  # if the referee lets it see them
        points = {c: h["points"] for c, h in hands.items()} if hands else body["points"]
        self.frames.append(
            {
                "turn": body["turn"],
                "points": points,
                "hands": hands,
                "action": body["record"][0],
                "text": narrate(body["record"]),
                "thoughts": self._thoughts_until(body["decision"]),
                "talk": self._talks.popleft() if self._talks else [],
                **body["table"],
            }
        )

    def on_after(self, body: dict[str, Any]) -> None:
        self.result = body
        self.question = None
        if self.frames:
            self.stats = game_stats(self.snapshot())
        self.container.remove_message_hook(self)

    # ----- the negotiations (a message hook of the container) -----
    def on_send(self, msg: Message, sender: Any) -> None:
        protocol = msg.get_metadata("protocol")
        if protocol == TRADE:
            self._overhear(
                msg, bare(sender.jid if hasattr(sender, "jid") else sender.agent.jid)
            )
        elif (
            protocol == GAME
            and bare(msg.to) == bare(self.jid)
            and body_of(msg).get("type") == "step"
        ):
            # Cut here, when it is sent: it will be read later.
            self._talks.append(self._talk)
            self._talk = []

    def on_receive(self, msg: Message, behaviour: Any) -> None:
        pass

    def _overhear(self, msg: Message, sender: str) -> None:
        color, to = self._colors.get(sender), self._colors.get(bare(msg.to))
        if color is None or to is None:
            return
        kind = performative_of(msg)
        offer = Offer.from_json(body_of(msg).get("offer"))
        if kind == "cfp" and offer:
            if msg.thread in self._asked:
                return  # the same question to another player
            self._asked[msg.thread] = offer
            text = f"offers {offer}"
        elif kind == "propose" and offer:
            if offer == self._asked.get(msg.thread):
                text = "accepts"
            else:
                text = f"would do it for {describe(offer.give)}"
        elif kind == "refuse":
            text = "refuses"
        elif kind == "accept-proposal":
            text = f"closes the deal with {to}"
        else:
            return
        self._talk.append({"color": color, "text": text})

    # ----- the page -----
    def visible(self, since: int = 0) -> dict[str, Any]:
        """The ``snapshot()``, without what a person that is playing must not see."""
        game = self.snapshot(since)
        color = self._colors.get(self.human)
        if color is None:
            return game
        game["human"] = color
        if self.result:
            return game
        if self.question:
            left = self.question.get("seconds")
            if left is not None:
                left = max(self._deadline - asyncio.get_running_loop().time(), 0)
            game["question"] = {**self.question, "seconds": left}
        game["frames"] = [hide(frame, color) for frame in game["frames"]]
        return game

    async def take_answer(self, request: web.Request) -> web.Response:
        """What the person chose: ``{"id": of the question, ...}``."""
        answer = await read_json(request)
        over = not self.question or answer.get("id") != self.question["id"]
        if over or not self.is_alive():
            raise refuse(web.HTTPConflict, "that question is over")
        question, self.question = self.question, None
        await self.send(
            make_message(self.human, HUMAN, "inform", question["id"], answer)
        )
        return web.json_response({})

    def snapshot(self, since: int = 0) -> dict[str, Any]:
        return {
            "layout": self.layout,
            "frames": self.frames[since:],
            "result": self.result,
            "styles": self._styles,
            "stats": self.stats,
        }

    def replay(self) -> str:
        """The page with the whole game inside: it needs no server."""
        return replay(self.snapshot())

    async def _page(self, request: web.Request) -> web.Response:
        return web.Response(text=page(), content_type="text/html")

    async def _game(self, request: web.Request) -> web.Response:
        try:
            since = max(int(request.query.get("since", 0)), 0)
        except ValueError:
            raise web.HTTPBadRequest(text="since must be a number") from None
        return web.json_response(self.visible(since))


def hide(frame: dict[str, Any], color: str) -> dict[str, Any]:
    """A step as ``color`` sees it: only its cards, and nobody's reasoning."""
    hands = frame["hands"] or {}
    secret = {
        c: hand["development"].get("VICTORY_POINT", 0)
        for c, hand in hands.items()
        if c != color
    }
    return {
        **frame,
        "hands": {c: hand for c, hand in hands.items() if c == color},
        "points": {c: n - secret.get(c, 0) for c, n in frame["points"].items()},
        "thoughts": [],
    }


def replay(game: dict[str, Any]) -> str:
    """The page that plays a ``snapshot()``, or what ``load_game()`` gives."""
    # "</script>" inside the data would end the script
    data = json.dumps(game).replace("</", "<\\/")
    return page().replace("/*GAME*/ null", data)


def page(lobby: str = "") -> str:
    """``lobby`` is the address to go back to, if there is one."""
    text = files(__package__).joinpath("board.html").read_text(encoding="utf-8")
    return text.replace('/*LOBBY*/ ""', json.dumps(lobby))


def layout(map_json: dict[str, Any]) -> dict[str, Any]:
    """Where everything goes, for hexagons of side 1."""
    nodes: dict[int, list[float]] = {}
    tiles, ports = [], []
    for (x, y, z), tile in map_from_json(map_json).tiles.items():
        cx, cy = math.sqrt(3) * (x + z / 2), 1.5 * z
        for ref, node in tile.nodes.items():
            angle = math.radians(CORNERS[ref.value])
            nodes[node] = [
                round(cx + math.cos(angle), 4),
                round(cy + math.sin(angle), 4),
            ]
        place = {"x": round(cx, 4), "y": round(cy, 4)}
        if isinstance(tile, LandTile):
            tiles.append(
                {
                    **place,
                    "coordinate": [x, y, z],
                    "resource": tile.resource,
                    "number": tile.number,
                }
            )
        elif isinstance(tile, Port):
            refs = PORT_DIRECTION_TO_NODEREFS[tile.direction]
            ports.append(
                {
                    **place,
                    "resource": tile.resource,
                    "nodes": [tile.nodes[ref] for ref in refs],
                }
            )
    return {"nodes": nodes, "tiles": tiles, "ports": ports}
