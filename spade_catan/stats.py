"""What happened in a game, in tables; and the file that keeps it."""

import csv
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from catanatron.models.enums import RESOURCES

FORMAT = "spade-catan-game"
VERSION = 1

#: A table: one dict per row, all with the same keys.
Table = list[dict[str, Any]]


def chance(total: int) -> float:
    """Of rolling that with two dice."""
    return (6 - abs(7 - total)) / 36


def game_stats(game: dict[str, Any]) -> dict[str, Table]:
    """The tables of a finished game, from the ``snapshot()`` of a ``BoardAgent``.

    Each table is a list of rows, and each row a dict:

    - ``players``: one row per player, with everything it did.
    - ``timeline``: how each player was at the end of each turn.
    - ``production``: the cards of each resource that the dice gave to each player.
    - ``dice``: how many times each total came out, and how many were expected.
    - ``trades``: the trades between players.
    """
    frames, result, styles = game["frames"], game["result"], game["styles"]
    colors = list(frames[0]["players"])
    count: dict[str, Counter] = {c: Counter() for c in colors}
    received = {c: Counter() for c in colors}
    rolls: Counter = Counter()
    timeline: Table = []
    trades: Table = []
    feeds = _feeds(game["layout"])

    for i, frame in enumerate(frames):
        before = frames[i - 1] if i else None
        color, kind, value = frame["action"]
        mine = count[color]
        for said in frame["talk"]:
            if said["text"].startswith("offers"):
                count[said["color"]]["offers"] += 1
        if kind == "ROLL":
            total = sum(value)
            rolls[total] += 1
            for c in colors:
                count[c]["expected"] += _expected(before, c, feeds)
                if total != 7:
                    got = frame["players"][c]["cards"] - before["players"][c]["cards"]
                    count[c]["received"] += got
                    if frame["hands"]:
                        now, then = (
                            f["hands"][c]["resources"] for f in (frame, before)
                        )
                        for resource, a, b in zip(RESOURCES, now, then):
                            received[c][resource] += a - b
        elif kind == "CONFIRM_TRADE":
            partner = value[10]
            mine["trades"] += 1
            count[partner]["trades"] += 1
            trades.append(
                {
                    "turn": frame["turn"],
                    "player": color,
                    "gives": _cards(value[:5]),
                    "partner": partner,
                    "gets": _cards(value[5:10]),
                }
            )
        elif kind == "MOVE_ROBBER" and value[1]:
            mine["robberies"] += 1
            count[value[1]]["robbed"] += 1
        elif kind == "MARITIME_TRADE":
            mine["bank_trades"] += 1
        elif kind == "DISCARD_RESOURCE":
            mine["discarded"] += 1
        elif kind == "BUY_DEVELOPMENT_CARD":
            mine["development_cards"] += 1
        # END_TURN belongs to the turn that it ends
        last = i == len(frames) - 1
        if last or frames[i + 1]["turn"] != frame["turn"]:
            timeline += [
                {
                    "turn": frame["turn"],
                    "player": c,
                    "points": result["points"][c] if last else frame["points"][c],
                    "cards": frame["players"][c]["cards"],
                    "received": count[c]["received"],
                    "expected": round(count[c]["expected"], 2),
                    **_built(frame, c),
                }
                for c in colors
            ]

    players = []
    for c in colors:
        seat, built, n = frames[-1]["players"][c], _built(frames[-1], c), count[c]
        points = {
            "points": result["points"][c],
            "settlements": built["settlements"],
            "cities": built["cities"],
            "longest_road": 2 * bool(seat["has_road"]),
            "largest_army": 2 * bool(seat["has_army"]),
        }
        points["victory_cards"] = points["points"] - (
            points["settlements"]
            + 2 * points["cities"]
            + points["longest_road"]
            + points["largest_army"]
        )
        referee = result.get("players", {}).get(c, {})
        decisions = referee.get("decisions", 0)
        players.append(
            {
                "player": c,
                "kind": styles.get(c, ""),
                "won": int(result["winning_color"] == c),
                **points,
                "roads": built["roads"],
                "received": n["received"],
                "expected": round(n["expected"], 1),
                "luck": round(n["received"] - n["expected"], 1),
                **{
                    key: n[key]
                    for key in (
                        "offers",
                        "trades",
                        "bank_trades",
                        "robberies",
                        "robbed",
                        "discarded",
                        "development_cards",
                    )
                },
                "knights": seat["knights"],
                "decisions": decisions,
                "failures": referee.get("illegal", 0) + referee.get("timeouts", 0),
                "ms_per_decision": round(
                    1000 * referee.get("seconds", 0) / max(decisions, 1), 1
                ),
            }
        )
    players.sort(key=lambda row: (-row["won"], -row["points"]))
    thrown = sum(rolls.values())
    return {
        "players": players,
        "timeline": timeline,
        "production": [
            {"player": c, "resource": r, "cards": received[c][r]}
            for c in colors
            for r in RESOURCES
            if frames[-1]["hands"]
        ],
        "dice": [
            {
                "total": total,
                "rolls": rolls[total],
                "expected": round(thrown * chance(total), 1),
            }
            for total in range(2, 13)
        ],
        "trades": trades,
    }


def _cards(freqs: list[int]) -> str:
    return " + ".join(f"{n} {r.lower()}" for r, n in zip(RESOURCES, freqs) if n)


def _built(frame: dict[str, Any], color: str) -> dict[str, int]:
    kinds = Counter(kind for _, owner, kind in frame["buildings"] if owner == color)
    roads = {tuple(sorted(edge)) for edge, owner in frame["roads"] if owner == color}
    return {
        "settlements": kinds["SETTLEMENT"],
        "cities": kinds["CITY"],
        "roads": len(roads),
    }


def _feeds(layout: dict[str, Any]) -> dict[int, list[tuple[tuple[int, ...], float]]]:
    """node -> the tiles it touches, with the chance of each in a roll."""
    return {
        int(node): [
            (tuple(tile["coordinate"]), chance(tile["number"]))
            for tile in layout["tiles"]
            if tile["number"]
            and math.isclose(math.hypot(x - tile["x"], y - tile["y"]), 1, abs_tol=0.01)
        ]
        for node, (x, y) in layout["nodes"].items()
    }


def _expected(frame: dict[str, Any], color: str, feeds: dict[int, Any]) -> float:
    """The cards that a roll gives to a player, on average."""
    return sum(
        (2 if kind == "CITY" else 1) * odds
        for node, owner, kind in frame["buildings"]
        if owner == color
        for coordinate, odds in feeds[node]
        if coordinate != tuple(frame["robber"])
    )


# ----- the file -----
def save_game(game: dict[str, Any], path: str | Path) -> None:
    """Saves a finished game and its tables as JSON.

    Args:
        game: the ``snapshot()`` of a ``BoardAgent``, once the game is over.
        path: the file.
    """
    if not game["result"]:
        raise ValueError("the game is not over")
    document = {"format": FORMAT, "version": VERSION, **game}
    Path(path).write_text(json.dumps(document), encoding="utf-8")


def load_game(path: str | Path) -> dict[str, Any]:
    """Reads what ``save_game()`` or the page saved.

    Returns:
        The game, as ``snapshot()`` gives it. Its tables are in ``["stats"]``.

    Raises:
        ValueError: it is not a game of spade_catan.
    """
    return parse_game(Path(path).read_text(encoding="utf-8"), str(path))


def parse_game(text: str, name: str = "the file") -> dict[str, Any]:
    """As ``load_game()``, for the text of the file called ``name``."""
    try:
        game = json.loads(text)
    except ValueError as error:
        raise ValueError(f"{name} is not a game: {error}") from None
    if not isinstance(game, dict) or game.get("format") != FORMAT:
        raise ValueError(f"{name} is not a game of spade_catan")
    if not isinstance(game.get("version"), int) or game["version"] > VERSION:
        raise ValueError(f"{name} was saved by a newer version of spade_catan")
    if missing := {"layout", "frames", "result", "styles", "stats"} - set(game):
        raise ValueError(f"{name} is not complete: no {', '.join(sorted(missing))}")
    return game


def save_tables(stats: dict[str, Table], folder: str | Path) -> list[Path]:
    """Saves one CSV file for each table that has rows.

    Args:
        stats: the tables, of ``game_stats()`` or ``load_game(...)["stats"]``.
        folder: where. It is created if it does not exist.

    Returns:
        The files.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    for name, rows in stats.items():
        if not rows:
            continue
        saved.append(folder / f"{name}.csv")
        with saved[-1].open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return saved


def summary(stats: dict[str, Table]) -> str:
    """The table of players, for a terminal."""
    keys = ("player", "kind", "points", "settlements", "cities", "roads", "received")
    keys += ("luck", "trades", "bank_trades", "robberies", "ms_per_decision")
    lines = [[k.replace("_", " ") for k in keys]]
    lines += [[str(row[k]) for k in keys] for row in stats["players"]]
    widths = [max(map(len, column)) for column in zip(*lines)]
    return "\n".join(
        "  ".join(
            text.ljust(w) if i < 2 else text.rjust(w)
            for i, (text, w) in enumerate(zip(line, widths))
        )
        for line in lines
    )
