# The board

The web page of `--web` shows a game. The agents finish it in seconds, and the page plays it at your speed.

![The board, the players and how they reasoned](../assets/images/board.webp)

## The players

They sit in the order of play. Each one shows its points, with a bar to the victory; the cards of each resource; its
development cards; the knights it has played and the length of its road, in gold if it has the largest army or the
longest road. The points include the victory cards that the rivals do not see.

Put the mouse over a player to see only its pieces.

## How they reasoned

What the player of this step thought, and how the others answered its offers. Each kind of player explains itself in
its own way:

| Player | What you read |
| --- | --- |
| `bdi` | The trace of its interpreter: beliefs that appear (green) and disappear (red), its intention, the plans with their line, and the action. |
| `heuristic`, `reactive`, `random` | The goal, or the rule, that it applied. |
| `llm` | The reasons that the model gives, and its plan. |
| yours | What it says with [`note()`](../reference/players.md#spade_catan.Strategy.note). |

## Move through the game

| | |
| --- | --- |
| ++space++ | Play and pause. |
| ++left++ ++right++ | One step back or forward. |
| **Next trade** | Jumps to the next deal between players. |
| The timeline | The lines are the points of each player, and the green marks the trades. Click to go there. |
| The speed | *Very fast* has no animations. |

## Move the camera

As in a map:

| | |
| --- | --- |
| Hold the wheel (or the right button, or ++shift++) and move | Tilts and turns the board. |
| Turn the wheel | Zoom. In a narrow window, with ++ctrl++. |
| Drag | Moves the board. |
| Double click | Back to the normal view. |
| **3D**, or ++3++ | Tilts it without a mouse. |

![The same board, tilted](../assets/images/tilted.webp)

If the computer is slow, the page gives up details by itself. If your system asks for reduced motion, nothing moves.

## Statistics

When the game ends, **Statistics** opens its tables and charts:

![Statistics: the players, a chart turn by turn, the dice and the trades](../assets/images/statistics.webp)

- **The players**: where their points come from, and what they did.
- **Luck**: the cards that the dice gave to a player minus those expected with its buildings. A winner with negative luck
  played well.
- **Turn by turn**: the points, the cards received or the cards in hand of each player.
- **The dice**, and what they gave to each one.
- **The trades**: who, what, with whom and when.

**Save the game** and **Save the tables** [keep them in a file](saved-games.md).

## Share it

```bash
spade-catan play --replay game.html
```

That file has the page with the game inside. It needs no server and no connection: send it, or put it in a web.
<a href="../../demo.html" target="_blank">The demo of these docs</a> is one.

!!! info "The negotiations are only heard in the same process"
    Players trade by private messages. The board can overhear them if they are in its process, as in `play`. When
    [the agents are spread](distributed.md), it only shows the trades that were made.
