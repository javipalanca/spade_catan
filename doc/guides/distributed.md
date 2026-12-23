# One agent per process

`play` runs every agent in one process, but they are independent: they can run in several processes, or in several
machines, and talk through an XMPP server.

## In your computer

SPADE brings a server for tests. Each line goes in its own terminal, in this order:

```bash
spade run --memory
spade-catan board screen@localhost pw ref@localhost --web 8000
spade-catan player red@localhost pw ref@localhost --kind bdi --board screen@localhost
spade-catan player blue@localhost pw ref@localhost --kind my_player.py:Builder --board screen@localhost
spade-catan referee ref@localhost pw red@localhost blue@localhost --board screen@localhost
```

The arguments of `player` and `board` are their JID, which is their address, their password and the JID of the referee.
Those of `referee` are its JID, its password and the JIDs of the players.

- **The referee waits 30 seconds** for the players. The board has to be running before the referee starts.
- **`--board JID` is optional.** In `referee`, it lets that board see the cards of everybody; in `player`, how it
  reasons. If you do not want your rivals to run a board that reads your mind, do not write it.
- **The negotiations are not shown**, because they are private messages between processes. The trades that were made
  are.

## In several machines

Use an XMPP server that all of them reach, as [Prosody or ejabberd](https://spadeagents.eu/docs/spade/getting-started/xmpp-server/),
with an account for each agent, and its domain in the JIDs:

```bash
spade-catan player red@example.com a-password ref@example.com --kind my_player.py:Builder
```

This is a way to organise a tournament: everybody runs their own agent, and nobody has to give their code to anybody.

!!! warning "Passwords in the command line"
    Other users of the same machine can see them. Use accounts that are only for this.

## Time

Here nobody else knows who plays, so the time is not adjusted by itself. Give the same `--think` to all the players and
to the referee: `--think 120` if there is an `llm`, `--think 600` if there is a `human`. The second one also needs
`--board`, and plays in the page of that board.

An agent can also be written from scratch, in any language with an XMPP library:
[the messages](../reference/messages.md) are the contract.
