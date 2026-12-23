"""Many games between the same players, to see who plays better."""

import csv
import io
import math
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from .referee import GameResult
from .table import COLORS, PlayerFactory, play_game


def wilson(wins: int, games: int, z: float = 1.96) -> tuple[float, float]:
    """The 95% confidence interval of a proportion."""
    if not games:
        return 0.0, 1.0
    p, z2 = wins / games, z * z
    centre = p + z2 / (2 * games)
    margin = z * math.sqrt(p * (1 - p) / games + z2 / (4 * games * games))
    total = 1 + z2 / games
    return max(0.0, (centre - margin) / total), min(1.0, (centre + margin) / total)


@dataclass
class Standings:
    """The results by style: two players of the same style count together.

    Attributes:
        results: one ``GameResult`` per game.
    """

    results: list[GameResult] = field(default_factory=list)

    def rows(self) -> list[dict[str, Any]]:
        """One per player and game."""
        return [
            {
                "game": number,
                "style": style,
                "color": color,
                "won": int(result.winner == color),
                "points": result.points[color],
                "turns": result.turns,
                **{
                    key: result.players[color][key]
                    for key in ("decisions", "trades", "illegal", "timeouts")
                },
                "seconds": round(result.players[color]["seconds"], 3),
            }
            for number, result in enumerate(self.results, 1)
            for color, style in result.styles.items()
        ]

    def csv(self) -> str:
        """``rows()``, as the text of a CSV file."""
        rows = self.rows()
        text = io.StringIO()
        writer = csv.DictWriter(text, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return text.getvalue()

    def summary(self) -> list[dict[str, Any]]:
        """One per kind of player, the best first."""
        totals: dict[str, Counter] = {}
        for row in self.rows():
            total = totals.setdefault(row["style"], Counter())
            total["seats"] += 1
            for key, value in row.items():
                if isinstance(value, (int, float)):
                    total[key] += value
        kinds = []
        for style, t in totals.items():
            n = t["seats"]
            low, high = wilson(t["won"], n)
            kinds.append(
                {
                    "style": style,
                    "wins": t["won"] / n,
                    "low": low,
                    "high": high,
                    "points": t["points"] / n,
                    "trades": t["trades"] / n,
                    "failures": (t["illegal"] + t["timeouts"]) / n,
                    "ms_per_decision": 1000 * t["seconds"] / max(t["decisions"], 1),
                }
            )
        return sorted(kinds, key=lambda kind: -kind["wins"])

    def table(self) -> str:
        """``summary()``, for a terminal."""
        kinds = self.summary()
        width = max(len("player"), *(len(kind["style"]) for kind in kinds))
        lines = [
            f"{'player':<{width}}  wins   (95% interval)  points  trades  failures"
            + "  ms/decision"
        ]
        lines += [
            f"{k['style']:<{width}}  {k['wins']:>4.0%}   ({k['low']:>4.0%} – "
            f"{k['high']:>4.0%})  {k['points']:>6.1f}  {k['trades']:>6.1f}"
            f"  {k['failures']:>8.1f}  {k['ms_per_decision']:>11.1f}"
            for k in kinds
        ]
        unfinished = sum(result.winner is None for result in self.results)
        seats = len(self.results[0].styles)
        lines.append(
            f"{len(self.results)} games of {seats} players "
            f"({1 / seats:.0%} of wins would be luck)"
            + (f", {unfinished} without a winner" if unfinished else "")
        )
        return "\n".join(lines)


async def compare_players(
    players: Sequence[PlayerFactory],
    games: int,
    seed: int = 0,
    progress: Callable[[int], None] = lambda number: None,
    standings: Standings | None = None,
    **options: Any,
) -> Standings:
    """Plays ``games`` games, with the options of ``play_game``.

    Players change color in each game, and the engine draws who starts.

    Args:
        players: the factories, as in ``play_game``.
        games: how many.
        seed: of the first game. The next ones use the following numbers.
        progress: is called with the number of each game that ends.
        standings: where to add each result, as soon as its game ends.
        **options: for ``play_game``.
    """
    if games < 1:
        raise ValueError("at least one game")
    standings = Standings() if standings is None else standings
    for i in range(games):
        shift = i % len(players)
        table = [*players[shift:], *players[:shift]]
        assert len(table) <= len(COLORS)
        standings.results.append(await play_game(table, seed=seed + i, **options))
        progress(i + 1)
    return standings
