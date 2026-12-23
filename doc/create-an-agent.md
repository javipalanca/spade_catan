# Create an agent

There are four ways, from less to more control. Choose the first that is enough:

| You want | Write |
|---|---|
| a player with its own rules | [a `Strategy`](#1-a-strategy) |
| to change something of a player that exists | [a subclass of it](#2-a-variant-of-another-player) |
| to reason with beliefs, desires and intentions | [an AgentSpeak program](#3-a-bdi-agent) |
| to wait for something: a model, a planner, a service... | [a `PlayerAgent`](#4-an-agent-that-waits) |

All of them are launched from the console in the same way, **without installing or
registering anything**: where a kind of player goes, write `FILE.py:CLASS`.

> A file given this way is run, like any Python program. Do not launch agents from
> people you do not trust.

## 1. A Strategy

Save this as `my_player.py`, anywhere:

```python
# my_player.py
from spade_catan import Strategy


class Builder(Strategy):
    """Builds whatever it can, where there is more production."""

    WISHES = ("ROLL", "BUILD_CITY", "BUILD_SETTLEMENT", "BUILD_ROAD")

    def choose_action(self, view, actions):
        for kind in self.WISHES:
            options = [a for a in actions if a[1] == kind]
            if options:
                self.note("rule", f"I can {kind.lower()}")
                return max(options, key=lambda a: self.score(view, a))
        for action in actions:
            if action[1] == "END_TURN":
                return action
        return actions[0]  # forced: discard, move the robber...

    def score(self, view, action):
        _, kind, value = action
        if kind in ("BUILD_SETTLEMENT", "BUILD_CITY"):  # value is the node
            return sum(view.production(value).values())
        return 0
```

And make it play:

```bash
spade-catan play --players my_player.py:Builder,heuristic,random --web
```

That is all. What happens there:

- `choose_action` is called each time the referee asks you for a move. `actions` has every
  legal move, so you never need to know the rules: **return one of them**.
- An action is a list `[color, kind, value]`, as `["RED", "BUILD_ROAD", [8, 9]]`.
  [This table](api.md#actions) has all the kinds and what `value` is in each.
- `view` is what you know: your hand, the board and what is public of the others. See
  [`GameView`](api.md#gameview).
- `self.note(kind, text)` explains your decision. It is optional: the web page shows it in
  *How they reasoned*, and your rivals never see it.
- You are often asked several times in a turn: after building something you are asked
  again, until you answer `END_TURN`.
- You may be asked when it is not your turn, to discard cards.

If you raise an exception, take too long, or answer something illegal, the referee plays
for you (it ends the turn, or rolls, or picks something legal) and the game goes on. Those
are the *failures* of the statistics. To see the error of your code:

```bash
spade-catan --verbose play --players my_player.py:Builder,random
```

### Trading

By default a strategy neither proposes nor accepts trades. There are three methods to
do it, and each of them is optional:

```python
# my_trader.py
from my_player import Builder

from catanatron.models.enums import RESOURCES  # WOOD, BRICK, SHEEP, WHEAT, ORE
from spade_catan import Offer


class Trader(Builder):
    """Gives what it has most of for what it lacks."""

    def __init__(self):
        super().__init__()
        self.last_turn = -1

    def propose_trade(self, view):
        """My turn: what do I ask the others for?"""
        if view.turn == self.last_turn:
            return None  # once per turn is enough
        self.last_turn = view.turn
        hand = view.hand
        most, least = hand.index(max(hand)), hand.index(min(hand))
        if hand[most] < 3 or hand[least] > 0:
            return None
        self.note("trade", f"too much {RESOURCES[most]}, no {RESOURCES[least]}")
        return Offer(give=self.one(most), want=self.one(least))

    def answer_offer(self, view, offer, proposer):
        """Another player offers: I would receive offer.give and pay offer.want."""
        after = [h - w + g for h, w, g in zip(view.hand, offer.want, offer.give)]
        if min(after) < 0:
            return None  # I cannot pay it
        if view.public_points(proposer) >= view.vps_to_win - 2:
            return None  # it is about to win
        return offer if after.count(0) < view.hand.count(0) else None

    def choose_proposal(self, view, proposals):
        """Who said yes: {color: offer}. Whose do I take?"""
        return min(proposals, key=view.public_points)

    @staticmethod
    def one(resource):
        return tuple(int(i == resource) for i in range(5))
```

```bash
spade-catan play --players my_trader.py:Trader,heuristic,bdi --web
```

An `Offer` is two tuples of five amounts, in the order of `RESOURCES`. It is **always seen
from the player whose turn it is**: `give` is what that player gives, and `want` what it
receives. So when you answer, `offer.give` comes to you and `offer.want` leaves your hand.

In `answer_offer`:

| You return | It means |
|---|---|
| the same `offer` | I accept |
| another `Offer` | a counter-offer: this is what I would accept (also seen from the proposer) |
| `None` | no |

In `choose_proposal` check the counter-offers before you take them: `proposals[color]` may
not be what you asked for. `Trader` does not look, and the referee refuses the trade if it
cannot pay.

The agreed trade goes to the referee, that asks the other side before moving any card.

### Things to know

- **Memory**: there is one object per player and game, so you can keep what you want in
  `self`. If you write `__init__`, call `super().__init__()`, and give it no mandatory
  arguments.
- **The name**: the page and the comparisons call your player as its class. To choose
  another, write `style = "my name"` in the class.
- **Do not block**: `choose_action` runs in the event loop that all the agents of the
  process share. Something slow freezes everybody; use [an agent that waits](#4-an-agent-that-waits).
- **Your file can import others** in its folder, as `my_trader.py` does. If your player is
  in an installed package, or in the current folder, `package.module:Class` works too.

## 2. A variant of another player

`HeuristicStrategy`, `ReactiveStrategy` and `RandomStrategy` can be extended. This one
would rather have cities:

```python
# city_lover.py
from spade_catan import HeuristicStrategy


class CityLover(HeuristicStrategy):
    # how many missing cards each thing is worth
    WORTH = {"CITY": 4, "SETTLEMENT": 2.5, "ROAD": 1, "DEVELOPMENT_CARD": 0}
```

Is it better than the original? Do not guess:

```bash
spade-catan compare --players city_lover.py:CityLover,heuristic --games 40
```

If the 95% intervals overlap widely, you need more games to say that one is better.

## 3. A BDI agent

`bdi:FILE.asl` is a BDI agent with your own [AgentSpeak](https://github.com/javipalanca/spade_bdi)
program. Python perceives the game and turns it into beliefs; the program decides *what* to
do, and Python finds *where* (the best node, whom to rob).

```asl
// settler.asl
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

Your program must have plans for two goals, and answer each with one action:

| Goal | When | Actions that answer it |
|---|---|---|
| `!decide` | the referee asks for a move | `.play(A)`, `.negotiate(G)` |
| `!answer(P)` | the player `P` offers a trade | `.accept`, `.counter`, `.refuse` |

`A` is a kind of action [of this table](api.md#actions) in lower case, as `build_city`. `G`
is one of `settlement`, `city`, `road` and `development_card`. After a `.negotiate(G)`
without a deal, `!decide` is asked again, without `market(open)`.

These are the beliefs, updated before each goal:

| Belief | Meaning |
|---|---|
| `can(A)` | the action `A` is legal now |
| `forced(A)` | and there is no other kind |
| `missing(G, N)` | `N` cards are missing to build `G` (only what can be built) |
| `useful(A, G)` | `A` (a card, or a trade with the bank) brings me closer to `G` |
| `market(open)` | I may ask the other players |
| `tradeable(G)` | I have a card to spare for one that `G` needs |
| `robbed` | the robber is on my land |
| `rich` | I have more than 7 cards |
| `leader(P)` | `P` is about to win |
| `gains(accept, G)`, `gains(counter, G)` | only in `!answer`: the trade brings me closer to `G` as it is, or if they pay with what I need |

If your program believes `committed(G)`, the page shows it as its intention, and Python
uses it to choose where to build and which counter-offer to make: `.counter` needs it. The
[program of the `bdi` player](../spade_catan/bdi_player.asl) does it, and is a good start:
copy it and change its rules.

The page shows the trace of the interpreter: beliefs, plans (with their line) and actions.

For other beliefs or actions, write a subclass of `BDIPlayer` in Python and launch it with
`FILE.py:CLASS`.

## 4. An agent that waits

If deciding needs to wait (a language model, a planner, a web service), write a subclass
of `PlayerAgent`. Its methods are asynchronous, so the others go on:

```python
# thinker.py
import asyncio

from spade_catan import HeuristicStrategy, PlayerAgent


class Thinker(PlayerAgent):
    def __init__(self, jid, password, referee, **kwargs):
        super().__init__(jid, password, referee, HeuristicStrategy(), **kwargs)

    async def decide(self, view, actions, can_trade):
        await asyncio.sleep(0.001)  # ask your model, your planner...
        self.strategy.note("reasoning", "I thought about it")
        return await super().decide(view, actions, can_trade)
```

```bash
spade-catan play --players thinker.py:Thinker,heuristic --think 30 --web
```

- `__init__` must take the JID, the password, the JID of the referee and `**kwargs`, and
  pass them on.
- `decide` returns `{"action": action}`, with one of `actions`, or `{"trade": trade}`. For
  the second, call `await self.negotiate(offer)`: it asks the others and gives the agreed
  trade, or `None`. Do it only if `can_trade`.
- The page and the comparisons call it as its class, or as its `style`.
- `answer(offer, proposer)` and `choose(offer, proposals)` are the asynchronous versions of
  `answer_offer` and `choose_proposal`.
- You have **5 seconds** for each decision, negotiation included. `--think SECONDS` changes
  it. When the time is over, `decide` is cancelled.
- It is a SPADE agent: add behaviours in `setup()` (call `await super().setup()`), use
  its presence, or whatever you need.

For a language model you may not need any code:
[`llm` players](configure-a-game.md#language-models) exist already.

## Test it

A strategy is a class: a whole game is an easy test.

```python
# try_it.py
import spade

from my_player import Builder
from spade_catan import PlayerAgent, play_game, player_factory


def builder(jid, password, referee, **kwargs):
    return PlayerAgent(jid, password, referee, Builder(), **kwargs)


async def main():
    result = await play_game([builder, player_factory("heuristic")], seed=1)
    print(result.winner, result.points)
    assert not result.players["RED"]["illegal"]  # Builder is the first: RED


if __name__ == "__main__":
    spade.run(main(), embedded_xmpp_server=True)
```
