# Asynchronous agents

If deciding needs to **wait** for something (a planner, a web service, your own model), write a subclass of
`PlayerAgent`. Its methods are asynchronous, so the other agents go on in the meantime.

```python title="thinker.py"
import asyncio

from spade_catan import HeuristicStrategy, PlayerAgent


class Thinker(PlayerAgent):
    def __init__(self, jid, password, referee, **kwargs):
        super().__init__(jid, password, referee, HeuristicStrategy(), **kwargs)

    async def decide(self, view, actions, can_trade):
        await asyncio.sleep(0.001)  # ask your planner, your service...
        self.strategy.note("reasoning", "I thought about it")
        return await super().decide(view, actions, can_trade)
```

```bash
spade-catan play --players thinker.py:Thinker,heuristic --think 30 --web
```

- `__init__` takes the JID, the password, the JID of the referee and `**kwargs`, and passes them on.
- It has a strategy, that decides what you do not override, and keeps the notes.
- The page and the comparisons call it as its class, or as its `style`.

## What to override

| Method | You return |
| --- | --- |
| `async decide(view, actions, can_trade)` | `{"action": action}`, with one of `actions`, or `{"trade": trade}` |
| `async answer(offer, proposer)` | the same as [`answer_offer`](strategies.md#trade). The game is in `self.view` |
| `async choose(offer, proposals)` | the same as `choose_proposal` |

To trade, call `await self.negotiate(offer)` in `decide`. It asks the others, and returns the agreed trade or `None`:

```python title="haggler.py"
from spade_catan import Offer
from thinker import Thinker


class Haggler(Thinker):
    """Offers a wood for an ore, whenever it can."""

    async def decide(self, view, actions, can_trade):
        if can_trade and view.hand[0] > 0:
            trade = await self.negotiate(Offer((1, 0, 0, 0, 0), (0, 0, 0, 0, 1)))
            if trade:
                return {"trade": trade}
        return await super().decide(view, actions, False)
```

## Time

You have **5 seconds** for each decision, negotiation included. When they end, `decide` is cancelled and the referee
plays for you. `--think SECONDS` changes it for everybody, and the offers wait for a third of that time.

!!! warning "`async` is not enough"
    A long calculation, or a library that is not asynchronous, blocks the others even inside `async def`. Run it in a
    thread: `await asyncio.to_thread(function, argument)`.

## It is a SPADE agent

So it can have more behaviours, use presence, publish its own web page... Add them in `setup()`, and call
`await super().setup()`. The [guides of SPADE](https://spadeagents.eu/docs/spade/guides/behaviours/) show what is
possible.
