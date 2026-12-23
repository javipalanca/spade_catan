"""An agent with a web page to launch games, follow them and compare players."""

import asyncio
import logging
import random
import secrets
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
from importlib.resources import files
from typing import Any

from aiohttp import web
from spade.agent import Agent

from .board import BoardAgent, page, replay
from .compare import Standings, compare_players
from .config import LIMITS, GameConfig
from .stats import parse_game
from .table import PlayerFactory, play_game
from .web import guarded, read_json, refuse
from .workshop import TEMPLATES, Conflict, Trial, Workshop, WorkshopError, check, words
from .workshop import Guard as LoopGuard

logger = logging.getLogger("spade_catan.lobby")

MAX_GAMES = 1000  # of a comparison
MAX_FILE = 50_000_000  # bytes of a saved game
#: The editor: https://github.com/microsoft/monaco-editor
MONACO = {
    "monaco.js": "text/javascript",
    "monaco.css": "text/css",
    "worker.js": "text/javascript",
}


class Run:
    """Something launched from the page: a game, a comparison, a saved game or a trial."""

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
        self.players: list[PlayerFactory] = []
        self.trial: Trial | None = None
        self.problems: list[dict[str, Any]] = []

    @property
    def over(self) -> bool:
        return self.state not in ("queued", "running")

    def snapshot(self, since: int = 0) -> dict[str, Any]:
        """The game, as the page of the board wants it."""
        if self.saved:
            game = {**self.saved, "frames": self.saved["frames"][since:]}
        elif self.board:
            game = self.board.visible(since)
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

    The page cannot give the path of an agent, because loading one runs its code. With a
    ``workshop`` it can also write agents in that folder and play with them, but only if it
    was opened with the key of ``workshop_path``.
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
        workshop: Workshop | None = None,
        **kwargs: Any,
    ) -> None:
        """
        Args:
            jid: the address of this agent.
            password: of its XMPP account.
            kinds: name -> factory of the players that can be chosen.
            web_port: where to serve the page.
            at_once: how many games are played at the same time.
            keep: how many of those that ended are remembered.
            console: the options that every equivalent command needs.
            workshop: the folder whose agents can be written in the page.
            **kwargs: for ``spade.agent.Agent``.
        """
        super().__init__(jid, password, **kwargs)
        self.kinds = dict(kinds)
        self.web_port = web_port
        self.keep = keep
        self.console = console
        self.workshop = workshop
        self._guard: LoopGuard | None = None
        self.runs: dict[str, Run] = {}
        self._count = 0
        self._turns = asyncio.Semaphore(at_once)

    async def setup(self) -> None:
        get, post = self.web.add_get, self.web.add_post
        writes = self._with_key
        for add, path, handler in (
            (get, "/workshop", self._workshop_page),
            (get, "/workshop/monaco/{name}", self._monaco),
            (get, "/workshop/blocks.js", self._blocks),
            (get, "/workshop/files", writes(self._files)),
            (get, "/workshop/files/{name}", writes(self._read_file)),
            (post, "/workshop/files/{name}", writes(self._write_file)),
            (post, "/workshop/check/{name}", writes(self._check_file)),
            (post, "/workshop/tries", writes(self._launch_trial)),
            (get, "/workshop/tries/{id}", writes(self._trial)),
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
            (post, "/games/{id}/answer", self._answer),
            (get, "/games/{id}/replay.html", self._replay),
            (get, "/comparisons/{id}/games.csv", self._csv),
        ):
            add(path, guarded(handler), None, raw=True)
        await self.web.start(port=self.web_port)
        if self.workshop:
            self._guard = LoopGuard(self.workshop.folder)
            self._guard.start(asyncio.get_running_loop())

    async def stop(self, *args: Any, **kwargs: Any) -> None:
        if self._guard:
            self._guard.stop()
        await super().stop(*args, **kwargs)

    async def stop_runs(self) -> None:
        """Stops everything that was launched."""
        tasks = [run.task for run in self.runs.values() if run.task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # ----- the games -----
    def launch(self, config: GameConfig, games: int | None = None) -> Run:
        """Launches a game, or a comparison of ``games``, without waiting for it.

        Raises:
            ValueError: an agent of the workshop cannot be loaded.
        """
        mine = {kind for kind in config.players if kind not in self.kinds}
        kinds = {**self.kinds, **(self.workshop.load(mine) if self.workshop else {})}
        if config.seed is None:  # so that it can be repeated
            seed = random.randrange(1_000_000)
            config = GameConfig(**{**config.to_json(), "seed": seed})
        run = self._new("game" if games is None else "comparison", config, games or 1)
        run.players = [kinds[kind] for kind in config.players]
        run.task = asyncio.create_task(self._work(run))
        return run

    def _new(self, kind: str, config: GameConfig | None, games: int = 1) -> Run:
        ended = [r.id for r in self.runs.values() if r.over and r.kind != "trial"]
        for old in ended[: max(len(ended) + 1 - self.keep, 0)]:
            del self.runs[old]
        self._count += 1
        run = self.runs[str(self._count)] = Run(self._count, kind, config, games)
        return run

    async def _work(self, run: Run) -> None:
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
                        run.players, run.games, standings=run.standings, **options
                    )
                else:
                    await play_game(run.players, watchers=[board], **options)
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
                "kinds": self._names(request),
                "limits": {**LIMITS, "games": (1, MAX_GAMES)},
                "default": GameConfig().to_json(),
            }
        )

    async def _runs(self, request: web.Request) -> web.Response:
        return web.json_response(
            [
                run.to_json(self._line(run))
                for run in reversed(self.runs.values())
                if run.kind != "trial"
            ]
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
            config = GameConfig.from_json(data, self._names(request))
            if games is not None:
                config.check_for_many()
            return config, games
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
        try:
            run = self.launch(config, games)
        except (ValueError, OSError) as error:  # an agent of the workshop
            raise refuse(web.HTTPBadRequest, str(error)) from None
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
        if run.trial:
            run.trial.stop()
        if run.task and not run.over:
            run.task.cancel()
            await asyncio.wait([run.task])
            if not run.over:  # cancelled before it began
                run.state = "stopped"
        return web.json_response({"state": run.state})

    async def _board(self, request: web.Request) -> web.Response:
        self._run(request, "game", "saved", "trial")
        return web.Response(text=page(lobby="../../"), content_type="text/html")

    async def _game(self, request: web.Request) -> web.Response:
        run = self._run(request, "game", "saved", "trial")
        since = request.query.get("since", "0")
        if not since.isdecimal():
            raise refuse(web.HTTPBadRequest, "since must be a number")
        return web.json_response(run.snapshot(int(since)))

    async def _answer(self, request: web.Request) -> web.Response:
        board = self._run(request, "game").board
        if board is None:
            raise refuse(web.HTTPConflict, "the game has not started")
        return await board.take_answer(request)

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

    # ----- the workshop -----
    @property
    def workshop_path(self) -> str:
        """The address that opens the workshop, with its key."""
        return f"/workshop?key={self.workshop.key}" if self.workshop else "/workshop"

    @property
    def _cookie(self) -> str:  # those of localhost are shared by all its ports
        return f"spade_catan_{self.web_port}"

    def _may_write(self, request: web.Request) -> bool:
        given = request.cookies.get(self._cookie) or ""
        return bool(self.workshop) and secrets.compare_digest(
            given.encode(), self.workshop.key.encode()
        )

    def _names(self, request: web.Request) -> list[str]:
        """The players that this request may use."""
        mine = self.workshop.kinds() if self._may_write(request) else []
        return list(dict.fromkeys([*self.kinds, *mine]))

    def _with_key(self, handler: Callable[..., Awaitable[Any]]) -> Any:
        async def answer(request: web.Request) -> web.StreamResponse:
            if not self._may_write(request):
                raise refuse(
                    web.HTTPForbidden,
                    "open the workshop with the address that the terminal shows",
                )
            try:
                return await handler(request)
            except Conflict as error:
                raise refuse(web.HTTPConflict, str(error)) from None
            except (WorkshopError, OSError) as error:
                raise refuse(web.HTTPBadRequest, str(error)) from None

        return answer

    async def _workshop_page(self, request: web.Request) -> web.Response:
        key, right = request.query.get("key", ""), False
        if self.workshop:
            right = secrets.compare_digest(key.encode(), self.workshop.key.encode())
        ready = right or self._may_write(request)
        name = "workshop.html" if ready else "workshop-closed.html"
        text = files(__package__).joinpath(name).read_text(encoding="utf-8")
        answer = web.Response(text=text, content_type="text/html")
        answer.headers["Referrer-Policy"] = "no-referrer"
        if right:
            answer.set_cookie(self._cookie, key, httponly=True, samesite="Strict")
        return answer

    async def _monaco(self, request: web.Request) -> web.Response:
        name = request.match_info["name"]
        if name not in MONACO:
            raise refuse(web.HTTPNotFound, "there is no such file")
        return web.Response(
            body=files(__package__).joinpath("monaco", name).read_bytes(),
            content_type=MONACO[name],
            charset="utf-8",
            headers={"Cache-Control": "max-age=3600"},
        )

    async def _blocks(self, request: web.Request) -> web.Response:
        text = files(__package__).joinpath("blocks.js").read_text(encoding="utf-8")
        return web.Response(text=text, content_type="text/javascript")

    async def _files(self, request: web.Request) -> web.Response:
        return web.json_response(
            {
                "folder": str(self.workshop.folder),
                "files": self.workshop.files(),
                "templates": [
                    {"id": name, "title": title, "ends": source.rpartition(".")[2]}
                    for name, (title, source) in TEMPLATES.items()
                ],
                "words": words(),
            }
        )

    async def _read_file(self, request: web.Request) -> web.Response:
        return web.json_response(self.workshop.read(request.match_info["name"]))

    async def _write_file(self, request: web.Request) -> web.Response:
        """A new file, with a ``template``, or a ``text`` over a known ``version``."""
        name, data = request.match_info["name"], await read_json(request)
        if "template" in data:
            return web.json_response(
                self.workshop.create(name, str(data["template"])), status=201
            )
        text, known = data.get("text"), data.get("version")
        if not isinstance(text, str):
            raise WorkshopError("there is no text")
        return web.json_response(self.workshop.write(name, text, known))

    async def _check_file(self, request: web.Request) -> web.Response:
        text = (await read_json(request)).get("text")
        if not isinstance(text, str):
            raise WorkshopError("there is no text")
        return web.json_response({"problems": check(request.match_info["name"], text)})

    async def _launch_trial(self, request: web.Request) -> web.Response:
        kind = (await read_json(request)).get("player")
        if kind not in self.workshop.kinds():
            raise WorkshopError(f"{kind!r} is not a player of the workshop")
        for old in [run for run in self.runs.values() if run.kind == "trial"]:
            old.trial.stop()  # only the last one matters
            del self.runs[old.id]
        run = self._new("trial", None)
        run.trial = Trial(self.workshop, kind, self.xmpp_port)
        run.state = "running"
        run.task = asyncio.create_task(self._try(run))
        return web.json_response({"id": run.id}, status=201)

    async def _try(self, run: Run) -> None:
        try:
            report = await asyncio.to_thread(run.trial.run)
            run.problems, run.saved = report["problems"], report["game"]
            run.state = "finished"
        except asyncio.CancelledError:
            run.trial.stop()
            run.state = "stopped"
        except Exception as error:
            logger.warning("the trial %s failed", run.id, exc_info=True)
            run.state, run.error = "failed", f"{type(error).__name__}: {error}"

    async def _trial(self, request: web.Request) -> web.Response:
        run = self._run(request, "trial")
        game = run.saved or {}
        return web.json_response(
            {
                "state": run.state,
                "error": run.error,
                "problems": run.problems,
                "output": run.trial.output,
                "result": game.get("result"),
                "styles": game.get("styles"),
            }
        )


def download(text: str, name: str, kind: str) -> web.Response:
    return web.Response(
        text=text,
        content_type=kind,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
