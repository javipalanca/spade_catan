# Play yourself

```bash
spade-catan play --players human,bdi,heuristic --web
```

Open <http://localhost:8000>. You are RED, the first of the list. With [`spade-catan web`](web-page.md), press **Play
yourself** instead.

![Your turn: the places where you can build are marked on the board, and the panel has the rest](../assets/images/your-turn.webp)

## Your turn

The panel at the right lists what you can do. Where to build, and where the robber goes, are chosen **on the board**,
also when it is tilted. What you cannot do, or cannot pay, is disabled.

You are asked for one thing at a time. After building you can go on, until you press **End your turn**.

## Trade

- **To offer**, choose what you give and what you want, and press **Propose the trade**. If somebody accepts, or asks for
  something else, you choose whose deal you take, or none.
- **When they offer you something**, accept it, refuse it, or ask for something else for your cards. You are not asked
  about offers that you cannot pay.
- **With the bank**, choose what you give and then what you want.

## You see what a player sees

The cards of the others, their secret points and how they reason are hidden while you play: they do not even reach your
browser. When the game ends everything is shown, from the first step. Go back in the timeline to see what each of them
was thinking.

## Time

You have an hour for each decision and a minute for each offer. `--think SECONDS` changes the first, and the second is
then a third of it. If the time ends, the referee plays for you.

!!! note
    Only one person can play in each game, and not in a comparison.

For the others you are one more agent, a [`HumanPlayer`](../reference/players.md#spade_catan.HumanPlayer), that asks its
board [by messages](../reference/messages.md#a-person-that-plays-catan-human).
