# Your first game

```bash
spade-catan play --web
```

Open <http://localhost:8000>. Four agents play a game of Catan: `bdi`, `heuristic`, `reactive` and `random`. Each of them
[reasons in its own way](../guides/how-it-works.md#the-players).

![The board, with a player at each corner and the reasoning at the right](../assets/images/board.webp)

The agents finish the game in a few seconds, and the page plays it at the speed that you choose. What you see:

- **Around the board**, the players: their points, their cards and what they say when they trade. The one that is
  playing stands out.
- **How they reasoned**, at the right: why the player of this step did it.
- **What they did and said**, below: the moves and the negotiations.
- **The timeline**, at the bottom, with the points of each player. Click on it to go to any moment.

When the game ends, **Statistics** shows who was lucky with the dice, who traded with whom and more.
[The web page](../guides/board.md) explains everything it can do.

Press ++ctrl+c++ in the terminal to quit.

??? question "I do not know the rules of Catan"
    You do not need them to write an agent: it receives the list of its legal moves. In short: buildings produce
    resources when the dice show the number of a tile next to them; resources pay for more roads, settlements and
    cities; a settlement is worth 1 point, a city 2, and the first player with 10 points wins. With a 7 nobody
    produces, and who rolled it moves the robber. The
    [official rules](https://www.catan.com/understand-catan/game-rules) have the details.

## Choose who plays

`--players` takes from 2 to 4 [kinds of player](../reference/cli.md#players), separated by commas. They can be repeated:

```bash
spade-catan play --players bdi,bdi,heuristic --web
```

One of them can be [you](../guides/play-yourself.md):

```bash
spade-catan play --players human,bdi,heuristic --web
```

## Without the page

```bash
spade-catan play --watch                          # tells the game in the terminal
spade-catan play --replay game.html               # saves the page, with the game inside
spade-catan play --export game.json               # saves the game and its statistics
spade-catan compare --games 40                    # plays 40 games: who is better?
```

## Without the console

[`spade-catan web`](../guides/web-page.md) opens a page where you choose the players, launch games and compare
strategies:

```bash
spade-catan web
```

Next: [your first agent](first-agent.md).
