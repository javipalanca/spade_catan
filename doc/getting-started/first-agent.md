# Your first agent

In this tutorial you will write a player, watch it play, see how it thinks and find out whether it is any good. You do
not need to know the rules of Catan, or anything about messages: a player is a Python class with one method.

!!! tip "Without leaving the browser"
    `spade-catan web --workshop` opens [a workshop](../guides/workshop.md) with an editor, where you can do all this too.

## 1. Sit at the table

Save this as `first.py`, in any folder:

```python title="first.py"
from spade_catan import Strategy


class First(Strategy):
    def choose_action(self, view, actions):
        return actions[0]
```

`choose_action` is called each time that the player has to do something. `actions` is the list of **every legal move**,
so there is no way to break the rules: return one of them.

Make it play, with the name of its file and its class:

```bash
spade-catan play --players first.py:First,heuristic,random --web
```

It plays, but it always takes the first option, whatever it is. Let us give it some judgement.

## 2. Prefer some moves

An action is a list with three things: who, what and where.

```python title="an_action.py"
["RED", "BUILD_ROAD", [8, 9]]
```

The second is the [kind of action](../reference/actions.md), and that is enough for a first criterion: build if you can,
and if not, end the turn.

```python title="my_player.py"
from spade_catan import Strategy


class Builder(Strategy):
    """Builds whatever it can, where there is more production."""

    WISHES = ("ROLL", "BUILD_CITY", "BUILD_SETTLEMENT", "BUILD_ROAD")

    def choose_action(self, view, actions):
        for kind in self.WISHES:
            options = [a for a in actions if a[1] == kind]
            if options:
                self.note("rule", f"I can {kind.lower()}")  # (1)!
                return max(options, key=lambda a: self.score(view, a))
        for action in actions:
            if action[1] == "END_TURN":
                return action
        return actions[0]  # forced: discard, move the robber...

    def score(self, view, action):
        _, kind, value = action
        if kind in ("BUILD_SETTLEMENT", "BUILD_CITY"):  # value is the node
            return sum(view.production(value).values())  # (2)!
        return 0
```

1.  Explains the decision. It is optional: the web page shows it, and the rivals never see it.
2.  `view` is [what the player knows](../reference/game-view.md). `view.production(node)` gives the probability of getting
    each resource from that place, in each roll.

```bash
spade-catan play --players my_player.py:Builder,heuristic,random --web
```

Look at **How they reasoned** when it plays: there are your notes.

!!! info "When you are asked"
    Many times in a turn: first to roll the dice, and then after each thing that you do, until you answer `END_TURN`.
    Also when it is not your turn, if you have to discard cards.

## 3. See its errors

If your code raises an exception, takes more than 5 seconds or answers something that is not legal, the game goes on:
the referee plays for you. The result counts it as `illegal` or `timeouts`, and the table of players as *failures*. To
see what happened:

```bash
spade-catan --verbose play --players my_player.py:Builder,random
```

## 4. Is it any good?

One game says little, because the dice decide a lot. Play many:

```bash
spade-catan compare --players my_player.py:Builder,heuristic,reactive,random --games 40
```

The table has the wins of each player with their margin of error. [Compare players](../guides/compare.md) explains how to
read it.

## 5. Improve it

`Builder` never trades, does not use its development cards and moves the robber anywhere. Some ideas:

- [Trade with the others](../guides/strategies.md#trade), and with the bank: `MARITIME_TRADE` is an action.
- When it has to move the robber, choose the best tile of the leader.
- Start from a player that already does all this, and
  [change only something](../guides/strategies.md#start-from-another-player).

## Which kind of agent do I need?

| You want | Write | Difficulty |
| --- | --- | --- |
| your own rules, in Python | [a `Strategy`](../guides/strategies.md) | :material-star: |
| to change something of a player that exists | [a subclass of it](../guides/strategies.md#start-from-another-player) | :material-star: |
| to use a language model | [nothing](../guides/language-models.md): only choose the model | :material-star: |
| beliefs, desires and intentions | [an AgentSpeak program](../guides/bdi.md) | :material-star::material-star: |
| to wait for a planner, a service, your own model... | [a `PlayerAgent`](../guides/asynchronous-agents.md) | :material-star::material-star: |
| another language, or a program that is not SPADE | [the messages](../reference/messages.md) | :material-star::material-star::material-star: |
