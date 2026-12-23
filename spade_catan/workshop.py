"""The folder where agents are written from the web page, and how they are tried."""

import ast
import hashlib
import importlib
import inspect
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from functools import partial
from importlib.resources import files
from pathlib import Path
from types import FrameType
from typing import Any

import agentspeak
from agentspeak.lexer import TokenStream
from agentspeak.parser import parse

from .strategies import Strategy
from .table import PlayerFactory, player_factory
from .view import GameView

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}\.(py|asl)")
#: Name -> what it is, and its file. In them, the class is called ``Template``.
TEMPLATES = {
    "strategy": ("A strategy, in Python", "templates/strategy.py"),
    "trader": ("Python, with its own way to trade", "templates/trader.py"),
    "asynchronous": ("Python that waits for a service", "templates/asynchronous.py"),
    "bdi": ("BDI, with blocks or in AgentSpeak", "templates/simple.asl"),
    "bdi-full": ("BDI, the whole program of the bdi player", "bdi_player.asl"),
}
#: Whoever inherits from these is a player.
PLAYERS = {
    "Strategy",
    "RandomStrategy",
    "ReactiveStrategy",
    "HeuristicStrategy",
    "PlayerAgent",
    "BDIPlayer",
    "LLMPlayer",
}
BLOCKED_AFTER = 3.0  # seconds
MAX_OUTPUT = 20_000  # characters of what an agent prints
TRIAL_LIMIT = 60.0  # seconds, for one that does not even stop itself


class WorkshopError(ValueError):
    """What was asked cannot be done."""


class Conflict(WorkshopError):
    """The file is not as it was when it was opened."""


class Blocked(Exception):
    """Raised inside an agent that does not let the others go on."""

    def __str__(self) -> str:
        return (
            f"it was still here after {BLOCKED_AFTER:.0f} seconds, and nobody else could"
            " go on"
        )


class Workshop:
    """A folder with agents, Python and AgentSpeak files, that a page can change.

    Whoever has the ``key`` can run code in this computer.
    """

    def __init__(self, folder: str | Path) -> None:
        """
        Args:
            folder: where the agents are. It is created if it does not exist.

        Raises:
            ValueError: it cannot be used.
        """
        self.folder = Path(folder)
        if "," in str(folder):
            raise ValueError("the folder of the workshop cannot have a comma")
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise ValueError(f"cannot use {folder}: {error}") from error
        self.key = secrets.token_urlsafe(24)
        self._copies = tempfile.TemporaryDirectory(prefix="spade_catan_")

    # ----- the files -----
    def path(self, name: str) -> Path:
        if not NAME.fullmatch(name):
            raise WorkshopError(
                "a name has letters, digits and _, and ends in .py or .asl"
            )
        return self.folder / name

    def read(self, name: str) -> dict[str, str]:
        """The ``text`` of a file and its ``version``."""
        try:
            data = self.path(name).read_bytes()
            return {"text": data.decode(), "version": version(data)}
        except FileNotFoundError:
            raise WorkshopError(f"there is no file {name}") from None
        except UnicodeDecodeError:
            raise WorkshopError(f"{name} is not in UTF-8") from None

    def write(self, name: str, text: str, known: str | None) -> dict[str, str]:
        """Saves a file, if it is still in the ``known`` version (None: it is new)."""
        path, data = self.path(name), text.encode()
        now = version(path.read_bytes()) if path.exists() else None
        if now != known and now != version(data):
            raise Conflict(
                f"there is already a file {name}"
                if known is None
                else f"{name} has changed outside this page"
            )
        # to another file first: an error does not leave it half written
        half = path.with_name(f".{name}.{secrets.token_hex(4)}")
        try:
            half.write_bytes(data)
            if path.exists():
                half.chmod(path.stat().st_mode)
            os.replace(half, path)
        finally:
            half.unlink(missing_ok=True)
        return {"version": version(data)}

    def create(self, name: str, template: str) -> dict[str, str]:
        """A new file, from one of the ``TEMPLATES``."""
        path = self.path(name)
        if template not in TEMPLATES:
            raise WorkshopError(f"there is no template {template!r}")
        source = TEMPLATES[template][1]
        if Path(source).suffix != path.suffix:
            raise WorkshopError(f"that template is for {Path(source).suffix} files")
        text = files(__package__).joinpath(source).read_text(encoding="utf-8")
        words = [word[0].upper() + word[1:] for word in path.stem.split("_") if word]
        cls = "".join(words) or "Mine"
        if not cls.isidentifier() or cls in PLAYERS:
            cls = f"My{cls}"
        return self.write(name, text.replace("Template", cls), None)

    # ----- the players -----
    def files(self) -> list[dict[str, Any]]:
        """The files, and the players of each one, found without running them."""
        paths = [p for p in self.folder.iterdir() if NAME.fullmatch(p.name)]
        paths = sorted((p for p in paths if p.is_file()), key=lambda p: p.name.lower())
        classes = {p.name: _classes(p) for p in paths if p.suffix == ".py"}
        known = set(PLAYERS)
        while found := {
            name
            for each in classes.values()
            for name, bases in each.items()
            if name not in known and bases & known
        }:
            known |= found
        place = self.folder.as_posix()
        return [
            {
                "name": path.name,
                "players": [f"bdi:{place}/{path.name}"]
                if path.suffix == ".asl"
                else [
                    f"{place}/{path.name}:{name}"
                    for name in classes[path.name]
                    if name in known
                ],
            }
            for path in paths
        ]

    def kinds(self) -> list[str]:
        """Every player of the folder, as in ``--players``."""
        return [kind for file in self.files() for kind in file["players"]]

    def load(self, kinds: Collection[str]) -> dict[str, PlayerFactory]:
        """Their factories, with the files as they are now. This runs their code."""
        folder = self.folder.resolve()
        for name, module in list(sys.modules.items()):
            place = getattr(module, "__file__", None)
            if place and folder in Path(place).resolve().parents:
                del sys.modules[name]  # those that are playing keep theirs
        importlib.invalidate_caches()
        before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            return {kind: self._factory(kind) for kind in kinds}
        except SystemExit:
            raise ValueError("that file ends the program when it is loaded") from None
        finally:
            sys.dont_write_bytecode = before

    def _factory(self, kind: str) -> PlayerFactory:
        if not kind.startswith("bdi:"):
            return player_factory(kind)
        # a comparison opens the program many times: always this one
        source = Path(kind.partition(":")[2])
        copy = Path(tempfile.mkdtemp(dir=self._copies.name)) / source.name
        copy.write_bytes(source.read_bytes())
        return partial(player_factory("bdi"), asl=copy)

    def close(self) -> None:
        self._copies.cleanup()


def version(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _classes(path: Path) -> dict[str, set[str]]:
    """The classes of a file, with their bases."""
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError, OSError, RecursionError):
        return {}
    return {
        node.name: {
            base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")
            for base in node.bases
        }
        for node in tree.body
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_")
    }


# ----- what is wrong -----
def problem(
    message: str, file: str = "", line: int | None = None, column: int | None = None
) -> dict[str, Any]:
    return {"message": message, "file": file, "line": line, "column": column}


def check(name: str, text: str) -> list[dict[str, Any]]:
    """The mistakes of syntax of a file, that is not run."""
    return _check_asl(name, text) if name.endswith(".asl") else _check_py(name, text)


def _check_py(name: str, text: str) -> list[dict[str, Any]]:
    try:
        ast.parse(text)
    except SyntaxError as error:
        return [problem(error.msg, name, error.lineno, error.offset)]
    except (ValueError, RecursionError) as error:
        return [problem(str(error), name)]
    return []


def _check_asl(name: str, text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            place = record.__dict__.get("loc")
            line, column = getattr(place, "lineno", None), getattr(place, "startcol", 0)
            found.append(problem(record.getMessage(), name, line, column + 1))

    logger = logging.Logger("spade_catan.asl")  # noqa: LOG001 - only for this
    logger.addHandler(Keep(logging.ERROR))
    log = agentspeak.Log(logger, 3)
    try:
        # with its own path, so that nothing else can be included
        parse(name, TokenStream(agentspeak.StringSource(name, text), log), log)
        log.throw()
    except agentspeak.AggregatedError:
        pass
    except Exception as error:  # noqa: BLE001 - whatever is wrong in that text
        found.append(problem(str(error) or type(error).__name__, name))
    return found


def words() -> dict[str, list[dict[str, str]]]:
    """What the editor suggests after ``view.`` and ``self.``."""
    return {"view": list(_members(GameView)), "self": list(_members(Strategy))}


def _members(cls: type) -> Iterator[dict[str, str]]:
    for name, member in vars(cls).items():
        if name.startswith("_"):
            continue
        is_method = inspect.isfunction(member)
        if is_method or isinstance(member, property):
            yield {
                "name": name,
                "detail": f"{name}{inspect.signature(member)}" if is_method else name,
                "doc": inspect.getdoc(member) or "",
                "kind": "method" if is_method else "property",
            }


# ----- those that block -----
class Guard:
    """Takes out of an agent of ``folder`` whoever stops the loop of this thread.

    An endless loop would freeze the page and every game. It cannot help with a call that
    never returns to Python, as a long ``time.sleep()``.
    """

    def __init__(self, folder: Path) -> None:
        self.folder = str(folder.resolve())
        self._last = time.monotonic()
        self._over = threading.Event()
        self._thread = threading.get_ident()

    @contextmanager
    def watch(self, loop: Any) -> Iterator[None]:
        self.start(loop)
        try:
            yield
        finally:
            self.stop()

    def start(self, loop: Any) -> None:
        """In the thread of ``loop``."""

        def beat() -> None:
            self._last = time.monotonic()
            if not self._over.is_set():
                loop.call_later(BLOCKED_AFTER / 6, beat)

        beat()
        threading.Thread(target=self._look, daemon=True).start()

    def stop(self) -> None:
        self._over.set()

    def _look(self) -> None:
        # the only way to interrupt another thread, in every system
        from ctypes import c_ulong, py_object, pythonapi

        while not self._over.wait(BLOCKED_AFTER / 6):
            if time.monotonic() - self._last < BLOCKED_AFTER:
                continue
            if self._inside(sys._current_frames().get(self._thread)):
                pythonapi.PyThreadState_SetAsyncExc(
                    c_ulong(self._thread), py_object(Blocked)
                )
                self._last = time.monotonic()

    def _inside(self, frame: FrameType | None) -> bool:
        while frame:
            if frame.f_code.co_filename.startswith(self.folder + os.sep):
                return True
            frame = frame.f_back
        return False


# ----- to try one -----
class Trial:
    """A short game in another process: whatever it does, this one goes on."""

    def __init__(self, workshop: Workshop, kind: str, port: int) -> None:
        self.folder = Path(tempfile.mkdtemp(dir=workshop._copies.name))
        self.report = self.folder / "report.json"
        words = [kind, str(port), str(self.report), str(workshop.folder)]
        # -P: a file of the folder cannot replace a module of Python. -B: always the
        # code as it is now
        self.command = [sys.executable, "-P", "-B", "-m", f"{__package__}.trial"]
        self.command += words
        self.output = ""
        self.process: subprocess.Popen[bytes] | None = None
        self._stopped = False

    def run(self) -> dict[str, Any]:
        """Waits for it to end. For another thread."""
        self.process = subprocess.Popen(
            self.command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
        )
        if self._stopped:
            self.process.kill()
        late = threading.Event()

        def kill() -> None:
            late.set()
            self.process.kill()

        timer = threading.Timer(TRIAL_LIMIT, kill)
        timer.start()
        try:
            kept = bytearray()
            while chunk := self.process.stdout.read1(65536):
                if len(kept) < MAX_OUTPUT:
                    kept += chunk
            self.process.wait()
        finally:
            timer.cancel()
            self.process.stdout.close()
        self.output = kept[:MAX_OUTPUT].decode(errors="replace").replace("\r\n", "\n")
        try:
            return json.loads(self.report.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            why = (
                f"it did not end in {TRIAL_LIMIT:.0f} seconds: does it block?"
                if late.is_set()
                else "it closed Python: see what it wrote"
            )
            return {"problems": [problem(why)], "game": None}

    def stop(self) -> None:
        self._stopped = True
        if self.process and self.process.poll() is None:
            self.process.kill()
