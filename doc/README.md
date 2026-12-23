# Documentation of spade_catan

| If you want to... | Read |
|---|---|
| install it and see a game | [Getting started](getting-started.md) |
| write your own agent and make it play | [Create an agent](create-an-agent.md) |
| choose the players, the rules, the time to think, the server... | [Configure a game](configure-a-game.md) |
| look up a class, a method or the format of an action | [API reference](api.md) |
| write an agent from scratch, or in another language | [Messages](messages.md) |
| know how games could be launched from the web page | [Study: launching from the web](web-launcher.md) |

## The idea in a minute

[Catanatron](https://github.com/bcollazo/catanatron) knows the rules of Settlers of Catan.
Everything else is done by [SPADE](https://github.com/javipalanca/spade) agents that send
messages to each other:

```
                    decide? ->  <- action
   RefereeAgent  <------------------------->  PlayerAgent (2 to 4)
   (has the game)                              ^        |
        |                                      |        | offers, counter-offers
        | what happened                        +--------+ (without the referee)
        v                                          |
   BoardAgent (the web page)  <--------------------+
                                how I reasoned
```

- The **referee** is the only one with the game. It asks whose turn it is, checks the
  answer and tells everybody what happened.
- Each **player** sees its own cards and what is public, and decides.
- The **board** shows the game in a web page, with the reasoning of each player.

To write a player you usually write a **`Strategy`**: a Python class with one mandatory
method, that chooses one of the legal actions. No messages, no XMPP.
