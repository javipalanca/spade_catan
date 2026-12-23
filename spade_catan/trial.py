"""Tries an agent: a short game, in its own process. See ``workshop.Trial``."""

import asyncio
import json
import logging
import sys
import traceback
from pathlib import Path
from typing import Any

import spade
from agentspeak.runtime import LOGGER as ASL_LOGGER
from loguru import logger as platform
from spade_bdi.bdi import AslProgramError

from .board import BoardAgent
from .table import play_game, player_factory
from .workshop import Blocked, Guard, problem

TIME = 45  # seconds
ME = "RED"  # the first player
PATIENCE = 3  # goals of a BDI player without an answer: each takes seconds


class Errors(logging.Handler):
    """The errors of my agent, with their place in its files."""

    def __init__(self, folder: Path) -> None:
        super().__init__(logging.WARNING)
        self.folder = folder
        self.found: dict[tuple[Any, ...], dict[str, Any]] = {}
        self.not_decided = self.unanswered = 0
        self.task: asyncio.Task[Any] | None = None

    def emit(self, record: logging.LogRecord) -> None:
        place = record.__dict__.get("loc")  # a warning about the AgentSpeak program
        if place:
            self._keep(
                problem(record.getMessage(), "", place.lineno, place.startcol + 1)
            )
            return
        args = record.args if isinstance(record.args, tuple) else ()
        if len(args) != 2 or args[0] != ME or not isinstance(args[1], Exception):
            return
        if "could not" not in record.msg:
            return
        self.not_decided += "could not decide" in record.msg
        self.add(args[1])
        self.unanswered += "no plan answered" in str(args[1])
        if isinstance(args[1], Blocked) or self.unanswered >= PATIENCE:
            self.task.cancel()  # each time would take as long

    def add(self, error: BaseException) -> None:
        if isinstance(error, AslProgramError) and self.found:
            return  # its problems were logged
        for each in problems_of(error, self.folder):
            self._keep(each)

    def _keep(self, each: dict[str, Any]) -> None:
        key = each["message"], each["file"], each["line"]
        self.found.setdefault(key, {**each, "times": 0})["times"] += 1


def file_of(kind: str) -> str:
    before, _, after = kind.rpartition(":")
    return Path(after if before == "bdi" else before).name


def problems_of(error: BaseException, folder: Path) -> list[dict[str, Any]]:
    if isinstance(error, AslProgramError):
        return [
            problem(p["message"], "", p["line"], p["column"]) for p in error.problems
        ]
    if isinstance(error, ValueError) and error.__cause__:  # it could not be loaded
        error = error.__cause__
    message = f"{type(error).__name__}: {error}"
    if isinstance(error, Blocked):
        message = f"This blocks: {error}"
    if isinstance(error, SyntaxError) and error.filename:
        path = Path(error.filename)
        return [problem(error.msg, path.name, error.lineno, error.offset)]
    mine = [
        frame
        for frame in traceback.extract_tb(error.__traceback__)
        if folder in Path(frame.filename).parents
    ]
    if not mine:
        return [problem(message)]
    details = "".join(traceback.format_list(mine))
    details = details.replace(f"{folder}/", "").replace(f"{folder}\\", "")
    last = mine[-1]
    return [
        {**problem(message, Path(last.filename).name, last.lineno), "details": details}
    ]


async def main(kind: str, port: int, report: Path, folder: Path) -> None:
    errors, boards = Errors(folder), []
    logging.getLogger("spade_catan").addHandler(errors)
    ASL_LOGGER.handlers[:] = [errors]

    def board(*args: Any, **kwargs: Any) -> BoardAgent:
        boards.append(BoardAgent(*args, **kwargs))
        return boards[-1]

    result = None
    with Guard(folder).watch(asyncio.get_running_loop()):
        try:
            players = [player_factory(kind), player_factory("heuristic")]
            errors.task = asyncio.create_task(
                play_game(players, seed=7, vps_to_win=6, watchers=[board], port=port)
            )
            result = await asyncio.wait_for(errors.task, TIME)
        except asyncio.CancelledError:
            pass  # it blocks, and that is already told
        except TimeoutError:
            errors.add(RuntimeError(f"the game had not ended after {TIME} seconds"))
        except Exception as error:  # noqa: BLE001 - whatever is wrong in that agent
            errors.add(error)
    found = list(errors.found.values())
    game = None
    if result:
        mine = result.players[ME]
        for times, what in (
            (
                mine["illegal"] - errors.not_decided,
                "It returned something that is not in `actions`",
            ),
            (mine["timeouts"], "It did not answer in 5 seconds"),
            (mine["trades_illegal"], "It offered cards that it does not have"),
        ):
            if times > 0:
                found.append({**problem(what), "times": times})
        game = boards[0].snapshot()
        await boards[0].stop()
    for each in found:
        each["file"] = each["file"] or file_of(kind)
    text = json.dumps({"problems": found, "game": game})
    report.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    # what the agent prints is shown, but not the logs of the platform
    logging.basicConfig(handlers=[logging.NullHandler()])
    for name in ("spade", "spade_bdi", "spade_llm"):
        platform.disable(name)
    spade.run(
        main(
            sys.argv[1],
            int(sys.argv[2]),
            Path(sys.argv[3]),
            Path(sys.argv[4]).resolve(),
        )
    )
