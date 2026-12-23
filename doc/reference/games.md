# Games

::: spade_catan.play_game
    options:
      show_root_heading: true

::: spade_catan.player_factory
    options:
      show_root_heading: true

::: spade_catan.GameResult
    options:
      show_root_heading: true
      members: false

::: spade_catan.GameConfig
    options:
      show_root_heading: true
      members: [game_options, command, to_json, from_json, check_for_many]

## Comparisons

::: spade_catan.compare.compare_players
    options:
      show_root_heading: true
      heading_level: 3

::: spade_catan.compare.Standings
    options:
      show_root_heading: true
      heading_level: 3

## Saved games

[The format](../guides/saved-games.md#the-format) is in the guide.

::: spade_catan.save_game
    options:
      show_root_heading: true
      heading_level: 3

::: spade_catan.load_game
    options:
      show_root_heading: true
      heading_level: 3

::: spade_catan.save_tables
    options:
      show_root_heading: true
      heading_level: 3

::: spade_catan.game_stats
    options:
      show_root_heading: true
      heading_level: 3

::: spade_catan.board.replay
    options:
      show_root_heading: true
      heading_level: 3
