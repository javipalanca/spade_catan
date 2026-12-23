"""The tables of a game, and the file that keeps it."""

import asyncio
import csv
import json

import pytest

from spade_catan import (
    BoardAgent,
    load_game,
    play_game,
    player_factory,
    save_game,
    save_tables,
)
from spade_catan.board import replay
from spade_catan.stats import game_stats

KINDS = ["bdi", "heuristic", "reactive", "random"]


@pytest.fixture
async def played(xmpp):
    boards = []

    def make_board(*args, **kwargs):
        boards.append(BoardAgent(*args, **kwargs))
        return boards[-1]

    players = [player_factory(kind) for kind in KINDS]
    game = play_game(players, seed=3, vps_to_win=8, watchers=[make_board], port=xmpp)
    result = await asyncio.wait_for(game, 40)
    await boards[0].stop()
    return result, boards[0].snapshot()


async def test_tables_agree_with_the_game(played):
    result, game = played
    stats, frames = game["stats"], game["frames"]
    players = {row["player"]: row for row in stats["players"]}
    assert stats["players"][0]["player"] == result.winner
    assert sum(row["won"] for row in players.values()) == 1
    for color, row in players.items():
        assert row["points"] == result.points[color]
        assert row["kind"] == result.styles[color]
        assert row["decisions"] == result.players[color]["decisions"]
        # what is left after the pieces are victory cards, and the hand has them
        held = frames[-1]["hands"][color]["development"].get("VICTORY_POINT", 0)
        assert row["victory_cards"] == held
        given = [r["cards"] for r in stats["production"] if r["player"] == color]
        assert min(given) >= 0 and sum(given) == row["received"]
        last = [r for r in stats["timeline"] if r["player"] == color][-1]
        assert (last["points"], last["received"]) == (row["points"], row["received"])
    rolls = [sum(f["action"][2]) for f in frames if f["action"][1] == "ROLL"]
    assert {r["total"]: r["rolls"] for r in stats["dice"]} == {
        total: rolls.count(total) for total in range(2, 13)
    }
    assert len(stats["trades"]) == result.stats["trades"]
    assert sum(row["trades"] for row in players.values()) == 2 * len(stats["trades"])
    turns = [r["turn"] for r in stats["timeline"]]
    assert turns == sorted(turns) and len(turns) == 4 * len(set(turns))


async def test_without_hands(played):
    _, game = played
    hidden = {**game, "frames": [{**f, "hands": None} for f in game["frames"]]}
    stats = game_stats(hidden)
    assert stats["production"] == []
    assert stats["dice"] == game["stats"]["dice"]
    assert stats["players"] == game["stats"]["players"]


async def test_the_file_is_reusable(played, tmp_path):
    _, game = played
    save_game(game, tmp_path / "game.json")
    again = load_game(tmp_path / "game.json")
    assert again["stats"] == game["stats"]
    # it has all that is needed to calculate them, and to play it again
    assert game_stats(again) == game["stats"]
    assert "spade-catan-game" in replay(again)
    for path in save_tables(again["stats"], tmp_path / "tables"):
        with path.open(newline="") as file:
            rows = list(csv.DictReader(file))
        assert rows == [
            {k: str(v) for k, v in row.items()} for row in game["stats"][path.stem]
        ]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        '{"format": "other"}',
        json.dumps({"format": "spade-catan-game", "version": 99}),
    ],
)
def test_other_files_are_refused(tmp_path, text):
    path = tmp_path / "other.json"
    path.write_text(text)
    with pytest.raises(ValueError, match="other.json"):
        load_game(path)


def test_an_unfinished_game_is_not_saved(tmp_path):
    with pytest.raises(ValueError, match="not over"):
        save_game({"result": None}, tmp_path / "game.json")
