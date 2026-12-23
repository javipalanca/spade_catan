"""What can be chosen of a game: the same from the console and from the web page."""

import shlex
from collections.abc import Collection
from dataclasses import asdict, dataclass, fields
from typing import Any

PLAYERS = ("bdi", "heuristic", "reactive", "random")
#: The least and the most of each number. ``think`` is in seconds.
LIMITS = {
    "vps": (3, 20),
    "trades": (0, 20),
    "seed": (0, 2**31 - 1),
    "think": (0.1, 3600),
}


@dataclass(frozen=True)
class GameConfig:
    """What can be chosen of a game: the same from the console and from the web page.

    Raises ``ValueError``, with an explanation, if something is not possible.

    Attributes:
        players: from 2 to 4 kinds, as in ``--players``.
        vps: points to win, from 3 to 20.
        seed: fixes the board and the dice.
        trades: how many deals a player may close in a turn. 0 forbids them.
        think: seconds for each decision. None: what these players need.
    """

    players: tuple[str, ...] = PLAYERS
    vps: int = 10
    seed: int | None = None
    trades: int = 3
    think: float | None = None  # None: what these players need

    def __post_init__(self) -> None:
        if not isinstance(self.players, (list, tuple)) or not all(
            isinstance(kind, str) for kind in self.players
        ):
            raise ValueError("players must be a list of kinds")
        object.__setattr__(self, "players", tuple(self.players))
        if not 2 <= len(self.players) <= 4:
            raise ValueError("a game needs from 2 to 4 players")
        if self.players.count("human") > 1:
            raise ValueError("only one human can play")
        for name, (least, most) in LIMITS.items():
            value = getattr(self, name)
            if value is None and name in ("seed", "think"):
                continue
            number = (int, float) if name == "think" else int
            if isinstance(value, bool) or not isinstance(value, number):
                raise ValueError(f"{name} must be a number")  # noqa: TRY004
            if not least <= value <= most:
                raise ValueError(f"{name} must be from {least} to {most}")

    @classmethod
    def from_json(cls, data: Any, kinds: Collection[str]) -> "GameConfig":
        """From a request, that may only use these ``kinds`` of player."""
        if not isinstance(data, dict):
            raise ValueError("a configuration is an object")  # noqa: TRY004
        unknown = set(data) - {field.name for field in fields(cls)}
        if unknown:
            raise ValueError(f"unknown options: {', '.join(sorted(unknown))}")
        config = cls(**data)
        for kind in config.players:
            if kind not in kinds:
                raise ValueError(f"{kind!r} is not one of the players of this page")
        return config

    def check_for_many(self) -> None:
        """Raises ``ValueError`` if it cannot be a comparison."""
        if "human" in self.players:
            raise ValueError("a human cannot play a comparison: it would never end")

    def to_json(self) -> dict[str, Any]:
        """A dict, as ``from_json()`` takes it."""
        return {**asdict(self), "players": list(self.players)}

    def game_options(self) -> dict[str, Any]:
        """The arguments of ``play_game``, but for the players and the seed."""
        # models and people think slowly: everybody waits longer if one plays
        kinds = {kind.partition(":")[0] for kind in self.players}
        decision, negotiation = 5.0, 1.0
        if "llm" in kinds:
            decision, negotiation = 120.0, 40.0
        if "human" in kinds:
            decision, negotiation = 3600.0, 60.0
        if self.think:
            decision, negotiation = self.think, self.think / 3
        return {
            "vps_to_win": self.vps,
            "max_trades_per_turn": self.trades,
            "decision_timeout": decision,
            "negotiation_timeout": negotiation,
        }

    def command(self, *words: str) -> str:
        """The same in the console: ``words`` are the command and other options."""
        name, *others = words or ("play",)
        line = ["spade-catan", name, "--players", ",".join(self.players)]
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name != "players" and value != field.default:
                line += [f"--{field.name}", str(value)]
        return shlex.join([*line, *others])
