# Strategies

A `Strategy` is how a player thinks, in plain Python: no messages and no `async`. This guide follows
[your first agent](../getting-started/first-agent.md), and uses its `my_player.py`.

| Method | When it is called | You return |
| --- | --- | --- |
| `choose_action(view, actions)` | each time that the referee asks you | one of `actions` |
| `propose_trade(view)` | in your turn, before `choose_action`, if you may trade | an `Offer`, or `None` |
| `answer_offer(view, offer, proposer)` | another player offers you a trade | the offer, another one, or `None` |
| `choose_proposal(view, proposals)` | they answered your offer | a color, or `None` |

Only the first is mandatory. The [reference](../reference/players.md) has the details of each.

## Look at the game

`view` is a [`GameView`](../reference/game-view.md): your cards, and what is public.

```python title="looking.py"
from catanatron.models.enums import RESOURCES  # WOOD, BRICK, SHEEP, WHEAT, ORE

from spade_catan import Strategy
from spade_catan.view import COSTS


class Looking(Strategy):
    def choose_action(self, view, actions):
        wood = view.hand[RESOURCES.index("WOOD")]
        missing = [max(c - h, 0) for c, h in zip(COSTS["CITY"], view.hand)]
        leader = max(view.opponents, key=view.public_points)
        self.note("goal", f"{wood} wood, {sum(missing)} cards for a city")
        return self.rob(leader, actions) or actions[0]

    def rob(self, victim, actions):
        """The robber goes where it bothers the leader."""
        for action in actions:
            _, kind, value = action
            if kind == "MOVE_ROBBER" and value[1] == victim:
                return action
        return None
```

Amounts of cards are always five numbers, in the order of `RESOURCES`: wood, brick, sheep, wheat and ore.

## Trade

```python title="my_trader.py"
from catanatron.models.enums import RESOURCES
from my_player import Builder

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

!!! warning "An offer is always seen from the player whose turn it is"
    `give` is what *that* player gives, and `want` what it receives. So when you answer the offer of another,
    `offer.give` comes to you and `offer.want` leaves your hand.

In `answer_offer`:

| You return | It means |
| --- | --- |
| the same `offer` | I accept. |
| another `Offer` | A counter-offer: this is what I would accept. It is also seen from the proposer. |
| `None` | No. |

In `choose_proposal`, look at the counter-offers before you take them: `proposals[color]` may not be what you asked for.
`Trader` does not look, and if it cannot pay, the referee refuses the trade.

What happens next is in [a trade](how-it-works.md#a-trade).

## Start from another player

`HeuristicStrategy`, `ReactiveStrategy` and `RandomStrategy` can be extended. This one would rather have cities:

```python title="city_lover.py"
from spade_catan import HeuristicStrategy


class CityLover(HeuristicStrategy):
    # how many missing cards each thing is worth
    WORTH = {"CITY": 4, "SETTLEMENT": 2.5, "ROAD": 1, "DEVELOPMENT_CARD": 0}
```

Is it better than the original? Do not guess, [compare them](compare.md):

```bash
spade-catan compare --players city_lover.py:CityLover,heuristic --games 40
```

## Test it

A whole game is an easy test, and a strategy can also be tested alone:

```python title="try_it.py"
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

## Good to know

- **Memory.** There is one object per player and game, so you can keep what you want in `self`. If you write `__init__`,
  call `super().__init__()`, and give it no mandatory arguments.
- **The name.** The page and the comparisons call your player as its class. To choose another name, write
  `style = "my name"` in the class.
- **Your file can import others** of its folder, as `my_trader.py` does. If your player is in an installed package, or
  in the current folder, `package.module:Class` works too.
- **Do not block.** All the agents of the process share an event loop, so something slow freezes everybody. For that
  there are [asynchronous agents](asynchronous-agents.md).

!!! danger "An agent is a program"
    Playing with the file of somebody runs its code in your computer, with your permissions. Do not launch agents of
    people that you do not trust.
