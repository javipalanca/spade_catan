# Launch from the web page

```bash
spade-catan web
```

Open <http://localhost:8000>. There you can do without the console what
[`play`, `compare` and `view`](../reference/cli.md) do.

![The page: the form at the left, and what was launched at the right](../assets/images/launcher.webp)

- **One game.** Seat from 2 to 4 players, choose the rules, and launch. It takes you to [the board](board.md), and *All
  games* brings you back. **Play yourself** gives you [one of the seats](play-yourself.md).
- **Compare players.** The same players in many games. The table fills up as they end, with the wins and
  [their 95% interval](compare.md#who-is-better).
- **Open a saved game.** What `--export` or *Save the game* [saved](saved-games.md).

Below the form is **the same command for the console**, ready to copy. Every game that you launch gets a seed, so its
command repeats the same board and dice.

What you launch goes on while the program is open, even if you close the page. For each one you can watch it, stop it,
take its options to the form again, or download it: a game as a web page that needs no program, a comparison as CSV.

## Your own agents

[The agent workshop](workshop.md) lets you write them in the page. Those that you already have can be given when you start
the program, and they appear in the list of players:

```bash
spade-catan web --agents my_player.py:Builder,bdi:settler.asl,llm:ollama/llama3.2
```

The code of `--agents` is read at the start. If you change it, start the program again.

??? question "Why not choose the file in the page?"
    Loading an agent runs its code. If the page could load any file, any other web open in your browser could try to ask
    for it too. The workshop can, but only in its folder and with a key.

## Good to know

- **Only for your computer.** The page listens on `localhost`, and rejects the requests that come from other webs. It
  has no users or passwords: do not publish it with a proxy.
- **Two games at a time.** The others wait for their turn; `--at-once` changes it. A game where you play takes one of
  the places while it waits for you, so stop it if you leave it.
- **Nothing is kept.** When you close the program its games are gone, and it remembers the last 20 that ended. Save those
  that matter to you.
- **Models cost money**, and a comparison asks them many times. Their keys stay in the environment of the program: the
  page never sees them.
- **All share one process.** An agent that blocks while it thinks freezes the others and the page: write
  [an asynchronous one](asynchronous-agents.md).

The [options](../reference/cli.md#web) of the command are in the reference, and so are [the addresses](../reference/http.md)
that the page uses, if you want to launch games from another program.
