# The agent workshop

Write your agents in the browser, with the editor of VS Code, and make them play without leaving the page:

```bash
spade-catan web --workshop my_agents
```

`my_agents` is the folder for your files. It is created if it does not exist. In the terminal you get two addresses:
open the second one, which has a key:

```text
open http://localhost:8000 (Ctrl+C to quit)
write agents in http://localhost:8000/workshop?key=...
that address lets run code in this computer: do not share it
```

![The workshop: the files at the left, the editor, and at the right what happened in the trial](../assets/images/workshop.webp)

## Write

Press **New agent** and choose what to start from. All of them already play:

| Template | For |
| --- | --- |
| A strategy, in Python | [Your own rules](strategies.md) |
| Python, with its own way to trade | [Offers and answers](strategies.md#trade), over the `heuristic` player |
| Python that waits for a service | [An asynchronous agent](asynchronous-agents.md) |
| BDI, with blocks or in AgentSpeak | [A short program](bdi.md) |
| BDI, the whole program of the bdi player | Changing the rules of the `bdi` player |

The editor underlines the mistakes of syntax while you write. After `view.` and `self.` it suggests what you can use, and
puts its explanation beside.

| Keys | |
| --- | --- |
| ++ctrl+enter++ | Saves and tries the agent. |
| ++ctrl+s++ | Saves it. |
| ++ctrl+space++ | Suggests. |

## BDI agents with blocks

The files of AgentSpeak can be seen as **Blocks** or as **Code**. With the blocks you can write a BDI agent without knowing
the language: each rule says *if* something is true, *do* something.

![The rules of a BDI agent as blocks: the conditions in blue, the actions in green](../assets/images/blocks.webp)

- **The order matters.** The first rule that applies is used. Move them with the arrows, or drag them by the dots.
- **Add conditions and actions** from the lists at the end of each line. The lists have what the player
  [can believe and do](bdi.md#beliefs), in words.
- **+ not**, which appears when you point at a condition, asks for the opposite.
- **That (G), do that (A)** are variables: where the same letter appears again in the rule, it is the same thing. *If my
  only option is to do that (A), do that (A)*.
- **Goals of your own** split the reasoning: *do: see “pursue”* runs the rules of that goal.
- It warns of the rules that are never reached, and of the goals that could fail because no rule applies.

Both views are the same file, and you can change from one to the other at any time. A block changes only its rule: the
comments stay where they are, and what has no block, as a complex formula, is shown in AgentSpeak. ++ctrl+z++ undoes.

To begin with something bigger, open the whole program of the `bdi` player and change, in *What I know*, what each thing is
worth.

## Try

**Try it** plays a short game against `heuristic`, in a separate process, and tells what went wrong: each error with its
line, how many times it happened, and what your agent printed. Click on an error to go to its line.

These are found too:

- an endless loop, with the line where it is;
- moves that are not legal, answers that come late, and offers that it cannot pay;
- a BDI goal that no plan answers.

**See that game** opens it on [the board](board.md), with the notes of your agent.

## Play

- **Play a whole game** seats it with `bdi` and `heuristic`, and opens the board in another tab.
- **Compare it** plays 30 games with them, and shows [who wins more](compare.md#who-is-better).
- **More options** takes it to [the page of the games](web-page.md), where your agents are in the list of players.

Each launch uses the files as they are at that moment. What is already playing does not change.

## They are normal files

So you can keep them in Git, launch them from the console, as `my_agents/my_agent.py:MyAgent`, and open them with any
other editor. If one changes outside, the page loads it again. If you had changes of your own, it asks you which to keep.

To rename or delete a file, do it in the folder.

## Security

The workshop **runs what is written in it, with your permissions**. That is why it is closed unless you ask for it with
`--workshop`, and:

- it needs the key of the address, which is another each time that the program starts;
- it only answers to this computer, and rejects what other webs ask;
- it only reads and writes `.py` and `.asl` files of its folder.

The separate process is not a jail: it keeps an error away from the page, not from your files. Do not paste code that
you do not trust.

!!! note "When an agent blocks"
    In whole games all the agents share a process with the page. If one of the workshop does not return in 3 seconds, it
    is interrupted, and the referee plays for it. Calls that never return to Python, as a long `time.sleep()`, cannot
    be interrupted: [make them asynchronous](asynchronous-agents.md#time).
