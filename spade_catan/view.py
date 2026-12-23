"""What a player knows about the game."""

from typing import Any

from catanatron.models.decks import (
    CITY_COST_FREQDECK,
    DEVELOPMENT_CARD_COST_FREQDECK,
    ROAD_COST_FREQDECK,
    SETTLEMENT_COST_FREQDECK,
)
from catanatron.models.enums import RESOURCES
from catanatron.models.map import CatanMap

COSTS = {
    "CITY": tuple(CITY_COST_FREQDECK),
    "SETTLEMENT": tuple(SETTLEMENT_COST_FREQDECK),
    "ROAD": tuple(ROAD_COST_FREQDECK),
    "DEVELOPMENT_CARD": tuple(DEVELOPMENT_CARD_COST_FREQDECK),
}


class GameView:
    """What a player knows about the game: its cards, and what is public.

    It is new in each decision, and changing it changes nothing in the game.

    Attributes:
        color: mine.
        map: the ``CatanMap`` of Catanatron, with the tiles and the ports. It does not
            change during the game.
        state: everything, as the referee sends it: the JSON of Catanatron, without the
            secrets of the others.
    """

    def __init__(self, state: dict[str, Any], color: str, catan_map: CatanMap) -> None:
        self.state = state
        self.color = color
        self.map = catan_map

    def _get(self, key: str, color: str | None = None) -> Any:
        seat = self.state["colors"].index(color or self.color)
        return self.state["player_state"][f"P{seat}_{key}"]

    @property
    def hand(self) -> tuple[int, ...]:
        """My cards: wood, brick, sheep, wheat and ore."""
        return tuple(self._get(f"{r}_IN_HAND") for r in RESOURCES)

    @property
    def opponents(self) -> list[str]:
        """The colors of the others."""
        return [c for c in self.state["colors"] if c != self.color]

    def public_points(self, color: str) -> int:
        """The points of a player that everybody sees."""
        return self._get("VICTORY_POINTS", color)

    @property
    def points(self) -> int:
        """Mine, with the victory point cards that nobody else sees."""
        return self._get("ACTUAL_VICTORY_POINTS")

    def rivals(self) -> dict[str, tuple[int, int, int, int]]:
        """color -> points, cards in hand, length of its road, knights played"""
        keys = (
            "VICTORY_POINTS",
            "NUM_RESOURCES_IN_HAND",
            "LONGEST_ROAD_LENGTH",
            "PLAYED_KNIGHT",
        )
        return {c: tuple(self._get(k, c) for k in keys) for c in self.opponents}

    @property
    def vps_to_win(self) -> int:
        """The points that win this game."""
        return self.state["game"]["vps_to_win"]

    @property
    def turn(self) -> int:
        """How many turns have ended."""
        return self.state["num_turns"]

    @property
    def has_rolled(self) -> bool:
        """Whether I have rolled the dice in this turn."""
        return self._get("HAS_ROLLED")

    @property
    def development_cards_left(self) -> int:
        """Those that nobody has bought."""
        return sum(self.state["development_listdeck"].values())

    def available(self, piece: str) -> int:
        """My pieces that are not on the board yet.

        Args:
            piece: ``"ROADS"``, ``"SETTLEMENTS"`` or ``"CITIES"``.
        """
        return self._get(f"{piece}_AVAILABLE")

    @property
    def buildings(self) -> dict[int, tuple[str, str]]:
        """node -> (color, "SETTLEMENT" or "CITY")"""
        return {n: (c, kind) for n, c, kind in self.state["board"]["buildings"]}

    @property
    def free_nodes(self) -> set[int]:
        """Where the distance rule allows a settlement, whoever builds it."""
        return set(self.state["board"]["board_buildable_ids"])

    @property
    def settlement_spots(self) -> set[int]:
        """Free nodes that one of my roads already reaches."""
        reached = {
            node
            for edge, color in self.state["board"]["roads"]
            if color == self.color
            for node in edge
        }
        return reached & self.free_nodes

    def production(self, node: int) -> dict[str, float]:
        """resource -> probability of getting it each roll"""
        return self.map.node_production.get(node, {})
