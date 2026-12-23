"""Sits the agents down and plays a game."""

import asyncio
from collections.abc import Callable, Sequence
from functools import partial
from typing import Any
from uuid import uuid4

import spade

from .bdi_player import BDIPlayer
from .board import BoardAgent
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
KINDS = (*STRATEGIES, "bdi", "llm")

#: Makes a player from its JID, its password and the JID of the referee.
PlayerFactory = Callable[..., PlayerAgent]


def player_factory(
    kind: str, model: str | None = None, base_url: str | None = None
) -> PlayerFactory:
    """``kind`` is one of ``KINDS``, or ``llm:MODEL`` for a model of LiteLLM."""
    name, _, own_model = kind.partition(":")
    if name in STRATEGIES:

        def make(jid: str, password: str, referee: str, **kwargs: Any) -> PlayerAgent:
            strategy = STRATEGIES[name]()  # each player has its own
            return PlayerAgent(jid, password, referee, strategy, **kwargs)

        return make
    if name == "bdi":
        return BDIPlayer
    if name != "llm":
        raise ValueError(f"{kind!r} is not one of {', '.join(KINDS)}")
    try:
        from spade_llm.providers import LLMProvider

        from .llm_player import LLMPlayer
    except ImportError as error:
        raise RuntimeError(
            'llm players need spade_llm: pip install "spade_catan[llm]"'
        ) from error
    model = own_model or model
    if not model:
        raise ValueError("an llm player needs a model")
    return partial(LLMPlayer, provider=LLMProvider(model=model, base_url=base_url))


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

    The first player is ``COLORS[0]``, and so on. ``watchers`` make the spectators, from
    the arguments of ``SpectatorAgent``; boards are told how the players reason
    and see their cards.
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
    await spade.start_agents(agents, barrier=True, timeout=30)
    await spade.wait_until_finished(referee)
    if referee.result is None:
        await asyncio.gather(*[a.stop() for a in agents if a.is_alive()])
        raise RuntimeError("the game did not finish: see the log of the referee")
    await spade.wait_until_finished(seated)
    for spectator in spectators:
        await spectator.finished.wait()
    for player in seated:
        referee.result.styles[player.color] = player.style
    return referee.result
