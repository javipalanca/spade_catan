# How it works

Catanatron knows the rules. Everything else is done by SPADE agents that send messages to each other.

```mermaid
flowchart LR
    R["<b>Referee</b><br/>has the game"]
    P1["<b>Player</b><br/>RED"]
    P2["<b>Player</b><br/>BLUE"]
    B["<b>Board</b><br/>web page"]
    R <-- "decide? / action" --> P1
    R <-- "decide? / action" --> P2
    P1 <-- "offers" --> P2
    R -- "what happened" --> B
    P1 -. "how I reasoned" .-> B
    P2 -. "how I reasoned" .-> B
```

## The agents

**The referee** is the only one with the game. It asks whose turn it is, checks the answer, and tells everybody what
happened. If a player does not answer in time, or answers something illegal, it plays for that player.

**The players**, from 2 to 4, decide. Each one receives its own cards and what is public, so it cannot cheat: the cards
of the others never reach it.

**The board** is a spectator with a web page. It sees the cards of everybody and how each player reasoned, and it does
not share them. There can be other spectators, that only see what is public.

They are real SPADE agents: they can be in one process, as `play` does, or
[each one in its own machine](distributed.md).

## A decision

```mermaid
sequenceDiagram
    participant R as Referee
    participant P as Player on turn
    participant B as Board
    R->>P: decide: your state and your legal actions
    Note over P: thinks (5 seconds at most)
    P-->>B: how I reasoned
    P->>R: action
    Note over R: checks it and moves the game
    R->>P: step: what happened
    R->>B: step: what happened, and the cards
```

A turn has several decisions: rolling the dice, each thing that is built or bought, and ending the turn.

## A trade

The one whose turn it is can offer a trade. It is a *Contract Net*, a classical protocol of multi-agent systems: ask
everybody, receive proposals, choose one.

```mermaid
sequenceDiagram
    participant A as RED (on turn)
    participant B as BLUE
    participant C as WHITE
    participant R as Referee
    A->>B: 1 wood for 1 ore?
    A->>C: 1 wood for 1 ore?
    B-->>A: I accept
    C-->>A: for 2 wood
    A->>B: deal
    A->>C: no, thanks
    A->>R: BLUE and I agreed on this
    R->>B: is it true?
    B-->>R: yes
    Note over R: moves the cards
```

The referee takes no part in the negotiation. But it asks the other side before moving any card, so nobody can invent a
deal. A player can break its word: then nothing is traded.

## The players

All of these can sit at the same table:

| Kind | How it decides |
| --- | --- |
| `random` | Any legal action. |
| `reactive` | The first of its condition-action rules that applies. It has no goals and no memory. |
| `heuristic` | In *each* decision chooses what to build, and does what brings it closer. |
| `bdi` | Has beliefs, desires and intentions, in [AgentSpeak](bdi.md). It *commits* to what it wants to build until it is done or impossible, or something else can be built at once. |
| `llm` | Asks [a language model](language-models.md). |
| `human` | Asks [you](play-yourself.md). |
| yours | However you want. |

`bdi`, `heuristic` and `reactive` share the code that compares *places*: where to build and whom to rob. So the
difference between them is how they decide *what* to do.

## What it is good for

- **Teaching.** The same problem solved with rules, goals, commitments or a language model, with a trace of how each one
  reasons.
- **Research.** A competitive game with incomplete information, chance and negotiation between rivals. Every game can be
  [saved](saved-games.md) and [compared](compare.md).
- **Learning SPADE.** Behaviours, templates, FIPA protocols, web pages and plugins in a program that is small enough to
  be read.

## Limits

- Only the player on turn offers trades, as in the rules.
- The players that come with it do not remember who broke its word, or who helped the leader.
- `--seed` fixes the board and the dice, but not what `random` and `llm` choose.
- A game ends without a winner after 1000 turns.
