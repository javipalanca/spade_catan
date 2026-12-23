# Agents

The players are in [their own page](players.md).

::: spade_catan.RefereeAgent
    options:
      show_root_heading: true
      members: false

::: spade_catan.SpectatorAgent
    options:
      show_root_heading: true
      members: [on_before, on_step, on_after, on_other, what_i_hear]

::: spade_catan.BoardAgent
    options:
      show_root_heading: true
      members: [snapshot, visible, replay]

::: spade_catan.LobbyAgent
    options:
      show_root_heading: true
      members: [launch, stop_runs]
