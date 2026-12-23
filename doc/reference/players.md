# Players and strategies

::: spade_catan.Strategy
    options:
      show_root_heading: true

::: spade_catan.RandomStrategy
    options:
      show_root_heading: true
      members: false

::: spade_catan.ReactiveStrategy
    options:
      show_root_heading: true
      members: false

::: spade_catan.HeuristicStrategy
    options:
      show_root_heading: true
      members: [WORTH, ORDER]

::: spade_catan.Offer
    options:
      show_root_heading: true
      members: [to_json, from_json]

::: spade_catan.PlayerAgent
    options:
      show_root_heading: true
      members: [decide, answer, choose, negotiate, setup, style, color_of]

::: spade_catan.BDIPlayer
    options:
      show_root_heading: true
      members: [add_custom_actions, reason]

::: spade_catan.llm_player.LLMPlayer
    options:
      show_root_heading: true
      members: false

::: spade_catan.HumanPlayer
    options:
      show_root_heading: true
      members: [ask]
