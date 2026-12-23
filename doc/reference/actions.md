# Actions

An action is a list `[color, kind, value]`, as `["RED", "BUILD_ROAD", [8, 9]]`. You never have to build one: you choose it
from the list of the legal ones, and return the same element.

| Kind | Value | Example |
| --- | --- | --- |
| `ROLL` | | `None` |
| `END_TURN` | | `None` |
| `BUILD_SETTLEMENT` | the node | `0` |
| `BUILD_CITY` | the node | `22` |
| `BUILD_ROAD` | its two nodes | `[8, 9]` |
| `BUY_DEVELOPMENT_CARD` | | `None` |
| `PLAY_KNIGHT_CARD` | | `None` |
| `PLAY_YEAR_OF_PLENTY` | the resources to take: two, or one | `["WOOD", "ORE"]` |
| `PLAY_MONOPOLY` | the resource | `"WOOD"` |
| `PLAY_ROAD_BUILDING` | | `None` |
| `MARITIME_TRADE` | four that I pay (`None` if the port asks for fewer), and the one I get | `["WOOD", "WOOD", None, None, "WHEAT"]` |
| `MOVE_ROBBER` | the tile, and whom to rob (or `None`) | `[[0, 0, 0], "RED"]` |
| `DISCARD_RESOURCE` | one card; you are asked for each | `"WOOD"` |

A knight, or a 7, is followed by a `MOVE_ROBBER`. The trades between players are not here: they are
[negotiated](../guides/strategies.md#trade).

## Places

- A **node** is a corner of the tiles, where a settlement can be: a number from 0 to 53.
- An **edge** is a pair of neighbouring nodes, where a road can be.
- A **tile** is given by its three cube coordinates, as `[0, 0, 0]`, which is the center.

The board changes in each game, but the numbers of the nodes are always in the same places. Their neighbours are in
Catanatron:

```python title="neighbours.py"
from catanatron.models.board import STATIC_GRAPH

print(list(STATIC_GRAPH.neighbors(0)))
```

## Costs

`spade_catan.view.COSTS` has them, as five amounts:

| | Wood | Brick | Sheep | Wheat | Ore |
| --- | --- | --- | --- | --- | --- |
| `ROAD` | 1 | 1 | | | |
| `SETTLEMENT` | 1 | 1 | 1 | 1 | |
| `CITY` | | | | 2 | 3 |
| `DEVELOPMENT_CARD` | | | 1 | 1 | 1 |
