"""Sits the agents down and plays a game."""

import asyncio
import importlib
import importlib.util
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any
from uuid import uuid4

import spade

from .bdi_player import BDIPlayer
from .board import BoardAgent
from .human import HumanPlayer
from .player import PlayerAgent
from .referee import GameResult, RefereeAgent
from .spectator import SpectatorAgent
from .strategies import HeuristicStrategy, RandomStrategy, ReactiveStrategy, Strategy

COLORS = ("RED", "BLUE", "ORANGE", "WHITE")
STRATEGIES: dict[str, type[Strategy]] = {
    "random": RandomStrategy,
    "reactive": ReactiveStrategy,
    "heuristic": HeuristicStrategy,
}
KINDS = (*STRATEGIES, "bdi", "llm", "human")
_folders: set[str] = set()  # those of the files that were loaded

#: Makes a player from its JID, its password and the JID of the referee.
PlayerFactory = Callable[..., PlayerAgent]


def player_factory(
    kind: str, model: str | None = None, base_url: str | None = None
) -> PlayerFactory:
    """What makes the players of a kind, for ``play_game()``.

    A kind is one of:

    - ``random``, ``reactive``, ``heuristic``, ``bdi``, ``llm`` or ``human``;
    - ``bdi:FILE.asl``, a BDI player with another program;
    - ``llm:MODEL``, for a model of LiteLLM;
    - ``FILE.py:CLASS`` or ``MODULE:CLASS``, your own ``Strategy`` or ``PlayerAgent``.
      This runs its code.

    Args:
        kind: one of those.
        model: the model of ``llm``, if the kind does not say it.
        base_url: the address of its API, if it is not the usual one.

    Raises:
        ValueError: there is no such player, or it cannot be loaded.
        RuntimeError: it is an ``llm`` and SPADE-LLM is not installed.
    """
    name, _, detail = kind.partition(":")
    if name in STRATEGIES and not detail:
        return _with_strategy(STRATEGIES[name])
    if name == "bdi":
        if not detail:
            return BDIPlayer
        if not Path(detail).is_file():
            raise ValueError(f"there is no file {detail}")
        return partial(BDIPlayer, asl=detail)
    if kind == "human":
        return HumanPlayer
    if name != "llm":
        place, _, cls = kind.rpartition(":")  # in Windows, C: has one too
        if name in KINDS or not place or not cls:
            raise ValueError(
                f"{kind!r} is not one of {', '.join(KINDS)}, nor FILE.py:CLASS"
            )
        return _own_player(place, cls)
    try:
        from spade_llm.providers import LLMProvider

        from .llm_player import LLMPlayer
    except ImportError as error:
        raise RuntimeError(
            'llm players need spade_llm: pip install "spade_catan[llm]"'
        ) from error
    model = detail or model
    if not model:
        raise ValueError("an llm player needs a model")
    return partial(LLMPlayer, provider=LLMProvider(model=model, base_url=base_url))


def _with_strategy(strategy: type[Strategy]) -> PlayerFactory:
    def make(jid: str, password: str, referee: str, **kwargs: Any) -> PlayerAgent:
        # each player has its own
        return PlayerAgent(jid, password, referee, strategy(), **kwargs)

    return make


def _own_player(place: str, name: str) -> PlayerFactory:
    """The class ``name`` of a file or a module. This runs its code."""
    try:
        cls = getattr(_load(place), name)
    except Exception as error:  # whatever is wrong in that code
        raise ValueError(
            f"cannot load {name} from {place}: {type(error).__name__}: {error}"
        ) from error
    if isinstance(cls, type) and issubclass(cls, PlayerAgent):
        return cls
    if isinstance(cls, type) and issubclass(cls, Strategy):
        if cls.__abstractmethods__:
            missing = ", ".join(sorted(cls.__abstractmethods__))
            raise ValueError(f"{name} does not define {missing}")
        return _with_strategy(cls)
    raise ValueError(f"{name}, in {place}, is not a Strategy nor a PlayerAgent")


def _load(place: str) -> Any:
    if not place.endswith(".py"):
        if "" not in sys.path and str(Path.cwd()) not in sys.path:
            sys.path.insert(0, str(Path.cwd()))  # as python -m does
        return importlib.import_module(place)
    path = Path(place).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    name = f"spade_catan_player_{abs(hash(path)):x}"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        with _neighbours(str(path.parent)):
            spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[name]
        raise
    return module


@contextmanager
def _neighbours(folder: str) -> Iterator[None]:
    """A file may import those of its folder, not their namesakes of another one."""
    if folder not in sys.path:
        sys.path.append(folder)
        _folders.add(folder)
    others = _folders - {folder}
    path = list(sys.path)
    hidden = {
        name: module
        for name, module in sys.modules.items()
        if str(Path(getattr(module, "__file__", None) or "").parent) in others
    }
    for name in hidden:
        del sys.modules[name]
    sys.path[:] = [place for place in path if place not in others]
    try:
        yield
    finally:
        sys.path += [place for place in path if place in others]
        for name, module in hidden.items():
            sys.modules.setdefault(name, module)


async def play_game(
    players: Sequence[PlayerFactory],
    seed: int | None = None,
    vps_to_win: int = 10,
    max_trades_per_turn: int = 3,
    decision_timeout: float = 5.0,
    negotiation_timeout: float = 1.0,
    watchers: Sequence[Callable[..., SpectatorAgent]] = (),
    port: int = 5222,
) -> GameResult:
    """Plays a game with all the agents in this process.

    It needs an XMPP server in ``port``: ``spade.run(main(), embedded_xmpp_server=True)``
    starts one. If it is cancelled, it stops all its agents.

    Args:
        players: from 2 to 4 factories, called as ``make(jid, password, referee,
            **kwargs)`` to get a ``PlayerAgent``: what ``player_factory()`` returns, a
            subclass, or a function of yours. The first is RED, and then BLUE, ORANGE
            and WHITE.
        seed: fixes the board and the dice.
        vps_to_win: the points that win.
        max_trades_per_turn: how many deals a player may bring in a turn.
        decision_timeout: the seconds for each decision.
        negotiation_timeout: the seconds that a player waits for the answers to its offer.
        watchers: factories of spectators, called in the same way. The boards see the
            cards and the reasoning of everybody, and go on until you stop them.
        port: of the XMPP server, in ``localhost``.
    """
    run = uuid4().hex[:8]  # new JIDs each game
    referee_jid = f"referee-{run}@localhost"
    spectators = [
        watcher(f"spectator{i}-{run}@localhost", "secret", referee_jid, port=port)
        for i, watcher in enumerate(watchers)
    ]
    boards = [str(s.jid) for s in spectators if isinstance(s, BoardAgent)]
    seats = {c: f"{c.lower()}-{run}@localhost" for c, _ in zip(COLORS, players)}
    seated = [
        make(
            jid,
            "secret",
            referee_jid,
            negotiation_timeout=negotiation_timeout,
            mind_readers=boards,
            port=port,
        )
        for jid, make in zip(seats.values(), players)
    ]
    referee = RefereeAgent(
        referee_jid,
        "secret",
        seats,
        spectators=tuple(str(s.jid) for s in spectators),
        hand_viewers=tuple(boards),
        seed=seed,
        vps_to_win=vps_to_win,
        max_trades_per_turn=max_trades_per_turn,
        decision_timeout=decision_timeout,
        port=port,
    )
    agents = [*seated, *spectators, referee]
    try:
        await spade.start_agents(agents, barrier=True, timeout=30)
        await spade.wait_until_finished(referee)
        if referee.result is None:
            raise RuntimeError("the game did not finish: see the log of the referee")
        await spade.wait_until_finished(seated)
        for spectator in spectators:
            await spectator.finished.wait()
    except BaseException:  # also if it is cancelled: nobody is left behind
        await asyncio.gather(
            *[a.stop() for a in agents if a.is_alive()], return_exceptions=True
        )
        raise
    for player in seated:
        referee.result.styles[player.color] = player.style
    return referee.result
