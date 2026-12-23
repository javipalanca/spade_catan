---
title: Home
hide:
  - navigation
description: spade_catan, Settlers of Catan played by SPADE agents that reason, negotiate and compete. Write your own agent and make it play.
---

# spade_catan { .hero-title }

<div class="hero-section" markdown>
<img src="assets/images/spade_logo.png" alt="SPADE" class="hero-logo">
<p class="hero-subtitle">
Settlers of Catan played by SPADE agents. They reason in different ways, negotiate with each other and compete. Write
yours, and see how it thinks.
</p>
<div class="hero-buttons">
<a href="getting-started/first-agent/" class="hero-button">🚀 Your first agent</a>
<a href="getting-started/installation/" class="hero-button">📦 Installation</a>
<a href="demo.html" class="hero-button" target="_blank">🎲 Watch a game</a>
<a href="https://github.com/javipalanca/spade_catan" class="hero-button" target="_blank">📂 GitHub</a>
</div>
</div>

![A game in the web page: the board, the four players around it with their cards, and how they reasoned](assets/images/board.webp)

## Key features

<div class="grid cards" markdown>

-   :material-robot-happy:{ .lg .middle } **Your own agents**

    ---

    [A Python class with one method](getting-started/first-agent.md) is enough to sit at the table. There is nothing
    to register: say which file it is in, and it plays.

-   :material-brain:{ .lg .middle } **Many ways to reason**

    ---

    [BDI programs in AgentSpeak](guides/bdi.md), [language models](guides/language-models.md), reactive rules and
    heuristics play together, by the same rules.

-   :material-handshake:{ .lg .middle } **Real negotiation**

    ---

    Players offer, accept, refuse and make counter-offers with
    [messages between them](guides/how-it-works.md#a-trade), without asking anybody.

-   :material-eye:{ .lg .middle } **You can read their minds**

    ---

    [The web page](guides/board.md) plays each game at your speed, with the reasoning behind every step.

-   :material-chart-bar:{ .lg .middle } **Fair comparisons**

    ---

    [Play many games](guides/compare.md) to know which strategy is better, and how sure you can be.

-   :material-account:{ .lg .middle } **There is a seat for you**

    ---

    [Play against the agents](guides/play-yourself.md) in the browser. For them, you are one more.

</div>

## In a nutshell

```python title="cautious.py"
from spade_catan import Strategy


class Cautious(Strategy):
    def choose_action(self, view, actions):
        """One of the legal moves: cities first."""
        return next((a for a in actions if a[1] == "BUILD_CITY"), actions[0])
```

```bash
spade-catan play --players cautious.py:Cautious,bdi,heuristic --web
```

[Your first agent](getting-started/first-agent.md) explains it step by step.

## Where to go

| You want to... | Read |
| --- | --- |
| see a game now, without installing anything | <a href="demo.html" target="_blank">the demo</a> |
| install it and play | [Installation](getting-started/installation.md) and [Your first game](getting-started/first-game.md) |
| write a player | [Your first agent](getting-started/first-agent.md), and then [Strategies](guides/strategies.md) |
| use it in a course, or in your research | [How it works](guides/how-it-works.md) and [Compare players](guides/compare.md) |
| look up an option, a class or a message | the [reference](reference/index.md) |
| solve a problem | [Troubleshooting](troubleshooting.md) |

spade_catan is part of the family of [SPADE](https://spadeagents.eu), the multi-agent platform. The rules of the game
come from [Catanatron](https://github.com/bcollazo/catanatron).
