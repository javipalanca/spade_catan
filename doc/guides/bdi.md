# BDI agents

`bdi:FILE.asl` is a player with **beliefs, desires and intentions**, whose reasoning is a program in AgentSpeak. It runs
on [SPADE-BDI](https://spadeagents.eu/docs/spade_bdi/).

The work is shared: Python perceives the game and turns it into beliefs, the program decides *what* to do, and Python
finds *where*: the best place to build, or whom to rob.

## A first program

```asl title="settler.asl"
// Settlements first, then cities. It never trades.

+!decide : forced(A) <- .play(A).
+!decide : can(roll) <- .play(roll).
+!decide : can(build_settlement) <- .play(build_settlement).
+!decide : can(build_city) <- .play(build_city).
+!decide : missing(road, 0) & can(build_road) <- .play(build_road).
+!decide : rich & can(buy_development_card) <- .play(buy_development_card).
+!decide <- .play(end_turn).

+!answer(P) <- .refuse.
```

```bash
spade-catan play --players bdi:settler.asl,bdi,heuristic --web
```

Each line is a plan: `+!goal : context <- actions.` When the goal arrives, the first plan whose context is true runs.
[The AgentSpeak language](https://spadeagents.eu/docs/spade_bdi/guides/agentspeak/) explains the syntax.

!!! tip "Without writing AgentSpeak"
    [The workshop](workshop.md#bdi-agents-with-blocks) shows these programs as blocks, and you can change them there.

## Goals

Your program needs plans for two goals, and has to answer each of them with **one** action:

| Goal | When | Actions that answer it |
| --- | --- | --- |
| `!decide` | the referee asks for a move | `.play(A)`, `.negotiate(G)` |
| `!answer(P)` | the player `P` offers a trade | `.accept`, `.counter`, `.refuse` |

- `A` is a [kind of action](../reference/actions.md) in lower case, as `build_city`.
- `G` is something to build: `settlement`, `city`, `road` or `development_card`.
- After a `.negotiate(G)` without a deal, `!decide` arrives again, without `market(open)`.

!!! tip "Finish with a plan without context"
    As `+!decide <- .play(end_turn).` above. If no plan answers, the player fails that decision and the referee plays
    for it.

## Beliefs

They are updated before each goal:

| Belief | Meaning |
| --- | --- |
| `can(A)` | The action `A` is legal now. |
| `forced(A)` | And there is no other kind. |
| `missing(G, N)` | `N` cards are missing to build `G`. Only for what can be built. |
| `useful(A, G)` | `A`, a card or a trade with the bank, brings me closer to `G`. |
| `market(open)` | I may ask the other players. |
| `tradeable(G)` | I have a card to spare for one that `G` needs. |
| `robbed` | The robber is on my land. |
| `rich` | I have more than 7 cards. |
| `leader(P)` | `P` is about to win. |
| `gains(accept, G)` | Only in `!answer`: the trade brings me closer to `G` as it is. |
| `gains(counter, G)` | Only in `!answer`: it would, if they pay with what I need. |

There is one that is yours: `committed(G)`. If your program believes it, the page shows it as its intention, and Python
uses it to choose where to build. `.counter` needs it, to know what to ask for.

## Read its mind

The page shows the trace of the interpreter: the beliefs that changed, the intention, the plans that were selected, with
their line in the program, and the action. It is what the agent really did, not an explanation written afterwards.

## Commitment

The program of the `bdi` player *deliberates*, that is, chooses what it wants, and then *commits* to it: it does not
think again until it is done or impossible, or something else can be built at once. The `heuristic` player chooses again
in every decision. That is the whole difference between them, so comparing them tells what commitment is worth:

```bash
spade-catan compare --players bdi,heuristic --games 100
```

This is the program. Copy it and change its rules: it is a good start.

??? example "`bdi_player.asl`"
    ```asl
    --8<-- "spade_catan/bdi_player.asl"
    ```

## More beliefs or actions

Write a subclass of [`BDIPlayer`](../reference/players.md#spade_catan.BDIPlayer) in Python and launch it as any other,
with `FILE.py:CLASS`:

```python title="counter.py"
from pathlib import Path

from spade_catan import BDIPlayer

PROGRAM = Path(__file__).with_name("settler.asl")


class Counter(BDIPlayer):
    """Its program can also use turn(N)."""

    def __init__(self, jid, password, referee, **kwargs):
        super().__init__(jid, password, referee, asl=PROGRAM, **kwargs)

    async def decide(self, view, actions, can_trade):
        self.bdi.set_beliefs("turn", [view.turn])
        return await super().decide(view, actions, can_trade)
```

For new actions, override `add_custom_actions(actions)`:
[Custom actions](https://spadeagents.eu/docs/spade_bdi/guides/custom-actions/) shows how.
