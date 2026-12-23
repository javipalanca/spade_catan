"""An agent with a web page to launch games, follow them and compare players."""

import asyncio
import json
import logging
import random
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
from importlib.resources import files
from typing import Any
from urllib.parse import urlsplit

from aiohttp import web
from spade.agent import Agent

from .board import BoardAgent, page, replay
from .compare import Standings, compare_players
from .config import LIMITS, GameConfig
from .stats import parse_game
from .table import PlayerFactory, play_game

logger = logging.getLogger("spade_catan.lobby")

MAX_GAMES = 1000  # of a comparison
MAX_FILE = 50_000_000  # bytes of a saved game
Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


class Run:
    """Something launched from the page: a game, a comparison, or a saved game."""

    def __init__(self, number: int, kind: str, config: GameConfig | None, games: int):
        self.id = str(number)
        self.kind = kind
        self.config = config
        self.games = games
        self.state = "queued"  # running, finished, stopped or failed
        self.error = ""
        self.started = datetime.now().astimezone().isoformat(timespec="seconds")
        self.board: BoardAgent | None = None
        self.saved: dict[str, Any] | None = None
        self.standings = Standings()
        self.task: asyncio.Task[None] | None = None

    @property
    def over(self) -> bool:
        return self.state not in ("queued", "running")

    def snapshot(self, since: int = 0) -> dict[str, Any]:
        """The game, as the page of the board wants it."""
        if self.saved:
            game = {**self.saved, "frames": self.saved["frames"][since:]}
        elif self.board:
            game = self.board.snapshot(since)
        else:
            game = dict.fromkeys(("layout", "result", "stats"))
            game |= {"frames": [], "styles": {}}
        if self.over and not game["result"]:
            game["stopped"] = self.error or "The game was stopped"
        return game

    def to_json(self, command: str = "") -> dict[str, Any]:
        game = self.snapshot(since=10**9)
        return {
            "id": self.id,
            "kind": self.kind,
            "state": self.state,
            "error": self.error,
            "started": self.started,
            "config": self.config.to_json() if self.config else None,
            "command": command,
            "result": game["result"],
            "styles": game["styles"],
            "games": self.games,
            "played": len(self.standings.results),
            "standings": self.standings.summary(),
        }


class LobbyAgent(Agent):
    """Launches what is asked in its page, only with the given ``kinds`` of player.

    The page cannot give the path of an agent: loading one runs its code, and any web
    open in the same browser could ask for it.
    """

    def __init__(
        self,
        jid: str,
        password: str,
        kinds: Mapping[str, PlayerFactory],
        web_port: int = 8000,
        at_once: int = 2,
        keep: int = 20,
        console: tuple[str, ...] = (),
        **kwargs: Any,
    ) -> None:
        """``keep`` is how many ended runs are remembered, and ``console`` the options
        that every equivalent command needs."""
        super().__init__(jid, password, **kwargs)
        self.kinds = dict(kinds)
        self.web_port = web_port
        self.keep = keep
        self.console = console
        self.runs: dict[str, Run] = {}
        self._count = 0
        self._turns = asyncio.Semaphore(at_once)

    async def setup(self) -> None:
        get, post = self.web.add_get, self.web.add_post
        for add, path, handler in (
            (get, "/", self._page),
            (get, "/options", self._options),
            (get, "/runs", self._runs),
            (post, "/command", self._command),
            (post, "/games", self._launch),
            (post, "/comparisons", self._launch),
            (post, "/saved", self._open),
            (post, "/runs/{id}/stop", self._stop_run),
            (get, "/games/{id}/", self._board),
            (get, "/games/{id}/game", self._game),
            (get, "/games/{id}/replay.html", self._replay),
            (get, "/comparisons/{id}/games.csv", self._csv),
        ):
            add(path, guarded(handler), None, raw=True)
        await self.web.start(port=self.web_port)

    async def stop_runs(self) -> None:
        tasks = [run.task for run in self.runs.values() if run.task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # ----- the games -----
    def launch(self, config: GameConfig, games: int | None = None) -> Run:
        """One game, or a comparison of ``games``."""
        if config.seed is None:  # so that it can be repeated
            seed = random.randrange(1_000_000)
            config = GameConfig(**{**config.to_json(), "seed": seed})
        run = self._new("game" if games is None else "comparison", config, games or 1)
        run.task = asyncio.create_task(self._work(run))
        return run

    def _new(self, kind: str, config: GameConfig | None, games: int = 1) -> Run:
        ended = [run.id for run in self.runs.values() if run.over]
        for old in ended[: max(len(ended) + 1 - self.keep, 0)]:
            del self.runs[old]
        self._count += 1
        run = self.runs[str(self._count)] = Run(self._count, kind, config, games)
        return run

    async def _work(self, run: Run) -> None:
        players = [self.kinds[kind] for kind in run.config.players]
        options = {
            "seed": run.config.seed,
            "port": self.xmpp_port,
            **run.config.game_options(),
        }

        def board(*args: Any, **kwargs: Any) -> BoardAgent:
            run.board = BoardAgent(*args, **kwargs)
            return run.board

        try:
            async with self._turns:
                run.state = "running"
                if run.kind == "comparison":
                    await compare_players(
                        players, run.games, standings=run.standings, **options
                    )
                else:
                    await play_game(players, watchers=[board], **options)
                    await run.board.stop()
                run.state = "finished"
        except asyncio.CancelledError:
            run.state = "stopped"
        except Exception as error:
            logger.warning("%s %s failed", run.kind, run.id, exc_info=True)
            run.state, run.error = "failed", f"{type(error).__name__}: {error}"

    # ----- the page -----
    async def _page(self, request: web.Request) -> web.Response:
        text = files(__package__).joinpath("lobby.html").read_text(encoding="utf-8")
        return web.Response(text=text, content_type="text/html")

    async def _options(self, request: web.Request) -> web.Response:
        return web.json_response(
            {
                "kinds": list(self.kinds),
                "limits": {**LIMITS, "games": (1, MAX_GAMES)},
                "default": GameConfig().to_json(),
            }
        )

    async def _runs(self, request: web.Request) -> web.Response:
        return web.json_response(
            [run.to_json(self._line(run)) for run in reversed(self.runs.values())]
        )

    def _line(self, run: Run) -> str:
        if not run.config:
            return ""
        return self._command_of(
            run.config, run.games if run.kind == "comparison" else None
        )

    def _command_of(self, config: GameConfig, games: int | None) -> str:
        end = ("--web",) if games is None else ("--games", str(games))
        name = "play" if games is None else "compare"
        return config.command(name, *self.console, *end)

    async def _asked(self, request: web.Request) -> tuple[GameConfig, int | None]:
        try:
            data = await request.json()
            games = data.pop("games", None) if isinstance(data, dict) else None
            if games is not None and (
                type(games) is not int or not 1 <= games <= MAX_GAMES
            ):
                raise ValueError(f"games must be from 1 to {MAX_GAMES}")
            return GameConfig.from_json(data, self.kinds), games
        except ValueError as error:
            raise refuse(web.HTTPBadRequest, str(error)) from None

    async def _command(self, request: web.Request) -> web.Response:
        return web.json_response(
            {"command": self._command_of(*await self._asked(request))}
        )

    async def _launch(self, request: web.Request) -> web.Response:
        config, games = await self._asked(request)
        if (request.path == "/comparisons") != (games is not None):
            raise refuse(web.HTTPBadRequest, "only comparisons have games")
        run = self.launch(config, games)
        return web.json_response({"id": run.id}, status=201)

    async def _open(self, request: web.Request) -> web.Response:
        text = bytearray()
        async for chunk in request.content.iter_any():
            text += chunk
            if len(text) > MAX_FILE:
                raise refuse(web.HTTPBadRequest, "that file is too big")
        try:
            game = parse_game(text.decode())
        except ValueError as error:
            raise refuse(web.HTTPBadRequest, str(error)) from None
        run = self._new("saved", None)
        run.saved, run.state = game, "finished"
        return web.json_response({"id": run.id}, status=201)

    def _run(self, request: web.Request, *kinds: str) -> Run:
        run = self.runs.get(request.match_info["id"])
        if run is None or (kinds and run.kind not in kinds):
            raise refuse(web.HTTPNotFound, "there is no such game: it was forgotten")
        return run

    async def _stop_run(self, request: web.Request) -> web.Response:
        run = self._run(request)
        if run.task and not run.over:
            run.task.cancel()
            await asyncio.wait([run.task])
            if not run.over:  # cancelled before it began
                run.state = "stopped"
        return web.json_response({"state": run.state})

    async def _board(self, request: web.Request) -> web.Response:
        self._run(request, "game", "saved")
        return web.Response(text=page(lobby="../../"), content_type="text/html")

    async def _game(self, request: web.Request) -> web.Response:
        run = self._run(request, "game", "saved")
        since = request.query.get("since", "0")
        if not since.isdecimal():
            raise refuse(web.HTTPBadRequest, "since must be a number")
        return web.json_response(run.snapshot(int(since)))

    async def _replay(self, request: web.Request) -> web.Response:
        run = self._run(request, "game", "saved")
        if not run.snapshot()["result"]:
            raise refuse(web.HTTPNotFound, "the game is not over")
        return download(replay(run.snapshot()), f"catan-{run.id}.html", "text/html")

    async def _csv(self, request: web.Request) -> web.Response:
        run = self._run(request, "comparison")
        if not run.standings.results:
            raise refuse(web.HTTPNotFound, "no game has ended yet")
        return download(run.standings.csv(), f"comparison-{run.id}.csv", "text/csv")


def download(text: str, name: str, kind: str) -> web.Response:
    return web.Response(
        text=text,
        content_type=kind,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def refuse(status: type[web.HTTPException], reason: str) -> web.HTTPException:
    return status(text=json.dumps({"error": reason}), content_type="application/json")


def guarded(handler: Handler) -> Handler:
    """Only for the page itself: not for other webs open in the same browser."""

    async def answer(request: web.Request) -> web.StreamResponse:
        try:
            name = urlsplit(f"//{request.host}").hostname
        except ValueError:
            name = None
        if name not in ("localhost", "127.0.0.1", "::1"):
            raise refuse(web.HTTPForbidden, "this page is only for this computer")
        if request.method == "POST":
            # browsers do not let other webs send JSON without asking first
            if request.content_type != "application/json":
                raise refuse(web.HTTPUnsupportedMediaType, "only JSON")
            origin = request.headers.get("Origin")
            if origin and urlsplit(origin).netloc != request.host:
                raise refuse(web.HTTPForbidden, "another web cannot launch games")
        return await handler(request)

    return answer
