# GameView

::: spade_catan.GameView
    options:
      show_root_heading: true

## The state

`view.state` has everything, for what the members above do not give. These are the most useful keys:

| Key | |
| --- | --- |
| `state["board"]` | `buildings`, `roads`, `robber_coordinate`, `road_lengths`... |
| `state["resource_freqdeck"]` | What is left in the bank. |
| `state["current_prompt"]` | What the game is waiting for. |
| `state["colors"]` | The order of play. |
| `state["player_state"]` | With keys as `P0_KNIGHT_IN_HAND`, where 0 is the position of the color in `state["colors"]`. |
