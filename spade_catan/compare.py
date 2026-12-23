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
    """The results by style: two players of the same style count together."""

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
        rows = self.rows()
        text = io.StringIO()
        writer = csv.DictWriter(text, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return text.getvalue()

    def table(self) -> str:
        totals: dict[str, Counter] = {}
        for row in self.rows():
            total = totals.setdefault(row["style"], Counter())
            total["seats"] += 1
            for key, value in row.items():
                if isinstance(value, (int, float)):
                    total[key] += value
        width = max(len("player"), *(len(style) for style in totals))
        lines = [
            f"{'player':<{width}}  wins   (95% interval)  points  trades  failures"
            + "  ms/decision"
        ]
        for style, t in sorted(
            totals.items(), key=lambda i: -i[1]["won"] / i[1]["seats"]
        ):
            n = t["seats"]
            low, high = wilson(t["won"], n)
            lines.append(
                f"{style:<{width}}  {t['won'] / n:>4.0%}   ({low:>4.0%} – {high:>4.0%})"
                f"  {t['points'] / n:>6.1f}  {t['trades'] / n:>6.1f}"
                f"  {(t['illegal'] + t['timeouts']) / n:>8.1f}"
                f"  {1000 * t['seconds'] / max(t['decisions'], 1):>11.1f}"
            )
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
    **options: Any,
) -> Standings:
    """Plays ``games`` games, with the options of ``play_game``.

    Players change color in each game, and the engine draws who starts.
    """
    if games < 1:
        raise ValueError("at least one game")
    standings = Standings()
    for i in range(games):
        shift = i % len(players)
        table = [*players[shift:], *players[:shift]]
        assert len(table) <= len(COLORS)
        standings.results.append(await play_game(table, seed=seed + i, **options))
        progress(i + 1)
    return standings
