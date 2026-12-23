# Messages

This page is for those who write an agent from scratch: any XMPP client can play, in any language. You do not need it to
write a player with [`Strategy` or `PlayerAgent`](players.md). [How it works](../guides/how-it-works.md) has the same
conversations, drawn.

The body of every message is JSON. Two metadata tell what it is: `protocol` and
`performative` (as in FIPA). **Answer with the same `thread`, `protocol` and metadata**,
changing only the performative. In SPADE, `msg.make_reply()` does it.

## With the referee: `catan-game`

| `type` | Performative | From → to | Answer |
|---|---|---|---|
| `before` | `request` | referee → player | `agree`, with `{}` |
| `decide` | `request` | referee → player | `inform`, with an action or a trade |
| `confirm` | `request` | referee → player | `agree` or `refuse`, with `{}` |
| `step` | `inform` | referee → everybody | |
| `after` | `inform` | referee → everybody | |

**`before`**: the game is about to start. The referee repeats it every 2 seconds until you
answer, for 30 seconds.

```json
{"type": "before", "color": "RED", "players": {"RED": "red@localhost", "BLUE": "blue@localhost"},
 "map": {}, "state": {}}
```

`map` is the board, which will not change, and `state`
[what you know](game-view.md#the-state). Both are JSON of Catanatron.

**`decide`**: your move.

```json
{"type": "decide", "state": {}, "playable_actions": [["RED", "ROLL", null]], "can_trade": false}
```

Answer with one of `playable_actions`, exactly as it came, in time (5 seconds, if the
referee was not told otherwise):

```json
{"action": ["RED", "ROLL", null]}
```

or, if `can_trade`, with a trade that you have agreed on with another player:

```json
{"trade": {"with": "BLUE", "negotiation": "trade-1234",
           "offer": {"give": [1, 0, 0, 0, 0], "want": [0, 0, 0, 0, 1]}}}
```

After a trade, done or not, you are asked again. If you are late or your answer is not
legal, the referee chooses for you.

**`confirm`**: somebody says that you agreed to a trade. Answer `agree` only if it is so;
otherwise `refuse`, and nothing happens. The body has `with` (who says it), `offer` and
`negotiation`, the thread of your conversation.

### What the referee tells

**`step`**: something happened. `record` is `[action, result]`, without what must not be
known (which card was stolen or bought). Players also receive their `state`; spectators,
`turn`, `points`, `table` (buildings, roads, robber, and what each player shows) and, if
they are `hand_viewers`, `hands`.

**`after`**: the end, with `winning_color` (or `null`), `turns` and `points`. For spectators,
also the counters of each player, in `players`.

Spectators receive a `before` too, as an `inform` and without `color` or `state`. They do
not answer.

## With the other players: `catan-trade`

A FIPA Contract Net, that the referee does not see. The one whose turn it is starts it,
with a new `thread` for each negotiation, and it ends before it answers the `decide`.

```mermaid
sequenceDiagram
    participant A as Player on turn
    participant B as Others
    participant R as Referee
    A->>B: cfp
    B-->>A: propose (the same, or a counter-offer), or refuse
    A->>B: accept-proposal, or reject-proposal
    B-->>A: inform
    A->>R: the agreed trade
    R->>B: confirm?
    B-->>R: agree
    Note over R: the cards move
```

`cfp` and `propose` carry the offer, and the rest `{}`:

```json
{"offer": {"give": [1, 0, 0, 0, 0], "want": [0, 0, 0, 0, 1]}}
```

`give` and `want` are always seen from the player on turn. A `propose` with the same offer
accepts it; with another, it is a counter-offer. Who is not chosen receives a
`reject-proposal`.

Nobody can invent a deal, because the referee asks the other side. But a player may break
its word, and then nothing is traded.

## How I reasoned: `catan-mind`

Optional: an `inform` to the board, before you answer the referee. Rivals never see it.
Its `thread` is that of the `decide` that you are going to answer (none, if it is about the
offer of another).

```json
{"about": "decision", "style": "mine", "notes": [{"kind": "rule", "text": "I can roll"}]}
```

## A person that plays: `catan-human`

Between a [`HumanPlayer`](players.md#spade_catan.HumanPlayer) and its board. The player sends a `request`
with a question, in a new `thread`, and the board answers with an `inform` in the same one:

| `about` | The question also has | The answer |
|---|---|---|
| `move` | `actions`, `can_trade`, `hand` | `{"action": 0}`, its position in `actions`, or `{"offer": {"give": [...], "want": [...]}}` |
| `offer` | `offer`, `proposer`, `hand` | `{"answer": "accept"}`, `{"answer": "refuse"}` or `{"answer": "counter", "give": [...]}` |
| `proposals` | `offer`, `proposals` by color, `hand` | `{"choose": "BLUE"}`, or `null` for none |

`seconds` is the time to answer, or `null`. After a wrong answer the player asks again, with
the reason in `error`. A `cancel` tells that the question is over.

The page of the board does this [by HTTP](http.md#the-board).
