# Troubleshooting

## Installing

**`pip` seems to be stuck.** It is resolving the dependencies, and may take several minutes.
[uv](getting-started/installation.md) does it in seconds.

**`spade-catan: command not found`.** The environment where you installed it is not active. With uv, write
`uv run spade-catan`.

**It cannot clone Catanatron.** The engine is downloaded with `git` from GitHub: check that you have `git`, and that your
network reaches github.com.

## Starting

**`the port 5222 is in use`.** Another `spade-catan`, or an XMPP server, is running. Close it, or use other ports.
`--port` goes *before* the command, and also uses the port 47 above it:

```bash
spade-catan --port 6222 play --web 8001
```

**`the port 8000 is in use`.** It is the port of the page: choose another, as `--web 8001`.

**`cannot load ... from ...`.** The path, relative to the folder where you are, or the name of the class is wrong, or your
file has an error: the message ends with it.

**`... is not a Strategy nor a PlayerAgent`.** Your class has to inherit from one of them.

## Playing

**My agent does nothing, or has *failures*.** The referee is playing for it. See why:

```bash
spade-catan --verbose play --players my_player.py:Builder,random
```

- `illegal`: it raised an exception, or returned something that is not in `actions`. Return the element of the list, not
  a copy that you have built.
- `timeouts`: it took more than 5 seconds. Give everybody more with `--think 30`.

**Everything freezes while my agent thinks.** It blocks the event loop that they all share. Write
[an asynchronous agent](guides/asynchronous-agents.md#time).

**My agent never trades.** By default a `Strategy` does not: [write the methods](guides/strategies.md#trade). Trades also
need cards on both sides, and `--trades` limits how many there can be in a turn.

**I changed my agent and it plays as before.** `spade-catan web` reads the code when it starts: start it again.

**The same `--seed` gives another game.** It fixes the board and the dice, but `random` and `llm` do not follow it.

## The page

**The page is empty, or says *Waiting for the game*.** The game has not started. If the agents are
[in several processes](guides/distributed.md), the board has to be running before the referee.

**The sea does not move.** Without WebGL the page draws simple waves, and in slow computers it stops them. If your system
asks for reduced motion, that is why.

**I do not see the negotiations.** They are only heard when the players are
[in the process of the board](guides/board.md#share-it).

## Something else?

[Open an issue](https://github.com/javipalanca/spade_catan/issues) with the command that you wrote, what it answered with
`--verbose`, and your version of Python.
