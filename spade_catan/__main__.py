"""Command line: a whole game in a process, or one agent per process."""

import argparse
import logging
import os
import sys
from collections import Counter
from functools import partial
from pathlib import Path

import spade

from .board import BoardAgent, replay
from .compare import compare_players
from .referee import GameResult, RefereeAgent
from .spectator import SpectatorAgent
from .stats import load_game, save_game, save_tables, summary
from .table import COLORS, KINDS, play_game, player_factory


def show(result: GameResult) -> None:
    points = ", ".join(f"{c} {p}" for c, p in result.points.items())
    print(f"winner: {result.winner} in {result.turns} turns ({points})")
    print("  " + ", ".join(f"{k}: {n}" for k, n in sorted(result.stats.items())))


async def compare(args: argparse.Namespace) -> None:
    factories = [args.factory(spec) for spec in args.players]
    standings = await compare_players(
        factories,
        args.games,
        seed=args.seed or 0,
        progress=lambda i: print(f"\r{i}/{args.games} games", end="", file=sys.stderr),
        vps_to_win=args.vps,
        port=args.port,
        **timeouts(args),
    )
    print(file=sys.stderr)
    print(standings.table())
    if args.csv:
        args.csv.write_text(standings.csv(), encoding="utf-8")
        print(f"games saved in {args.csv}")


def timeouts(args: argparse.Namespace) -> dict[str, float]:
    """Models think slowly: everybody waits longer if one plays."""
    slow = any(spec.startswith("llm") for spec in args.players)
    return {
        "decision_timeout": args.think or (120.0 if slow else 5.0),
        "negotiation_timeout": args.think / 3 if args.think else 40.0 if slow else 1.0,
    }


async def play(args: argparse.Namespace) -> None:
    wins: Counter = Counter()
    boards: list[BoardAgent] = []

    def make_board(*board_args, **kwargs) -> BoardAgent:
        boards.append(BoardAgent(*board_args, web_port=args.web, **kwargs))
        return boards[-1]

    watchers = [SpectatorAgent] if args.watch else []
    if args.web or args.replay or args.export:
        watchers.append(make_board)
    for i in range(args.games):
        seed = None if args.seed is None else args.seed + i
        result = await play_game(
            [args.factory(spec) for spec in args.players],
            seed=seed,
            vps_to_win=args.vps,
            max_trades_per_turn=0 if args.no_trade else 3,
            watchers=watchers,
            port=args.port,
            **timeouts(args),
        )
        show(result)
        wins[result.winner] += 1
    if args.games > 1:
        print("wins: " + ", ".join(f"{c} {n}" for c, n in wins.most_common()))
    for board in boards:
        if board.stats:
            print(summary(board.stats))
        if args.replay:
            args.replay.write_text(board.replay(), encoding="utf-8")
            print(f"replay saved in {args.replay}")
        if args.export:
            save_game(board.snapshot(), args.export)
            print(f"game saved in {args.export}")
        if args.web:
            print(f"board in http://localhost:{args.web} (Ctrl+C to quit)", flush=True)
            await spade.wait_until_finished(board)
        else:
            await board.stop()


def view(args: argparse.Namespace) -> None:
    try:
        game = load_game(args.file)
    except (OSError, ValueError) as error:
        raise SystemExit(f"spade-catan: {error}") from None
    print(summary(game["stats"]))
    if args.replay:
        args.replay.write_text(replay(game), encoding="utf-8")
        print(f"replay saved in {args.replay}")
    if args.csv:
        for path in save_tables(game["stats"], args.csv):
            print(f"table saved in {path}")


async def referee(args: argparse.Namespace) -> None:
    agent = RefereeAgent(
        args.jid,
        args.password,
        dict(zip(COLORS, args.players)),
        seed=args.seed,
        vps_to_win=args.vps,
        port=args.port,
    )
    await agent.start()
    await spade.wait_until_finished(agent)
    if agent.result is None:
        raise SystemExit("the game did not finish")
    show(agent.result)


async def player(args: argparse.Namespace) -> None:
    make = args.factory(args.kind)
    agent = make(args.jid, args.password, args.referee, port=args.port)
    await agent.start()
    await spade.wait_until_finished(agent)
    print(f"I was {agent.color}; the winner is {agent.winner}")


def player_kind(text: str) -> str:
    if text.partition(":")[0] not in KINDS:
        raise argparse.ArgumentTypeError(f"{text!r} is not one of {', '.join(KINDS)}")
    return text


def player_list(text: str) -> list[str]:
    kinds = [player_kind(kind) for kind in text.split(",")]
    if not 2 <= len(kinds) <= 4:
        raise argparse.ArgumentTypeError("a game needs from 2 to 4 players")
    return kinds


def main() -> None:
    parser = argparse.ArgumentParser(prog="spade-catan", description=__doc__)
    parser.add_argument("--port", type=int, default=5222, help="XMPP port")
    parser.add_argument("--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)

    cmd = commands.add_parser("play", help="everything here, with its own XMPP server")
    cmd.add_argument(
        "--players",
        type=player_list,
        default=["bdi", "heuristic", "reactive", "random"],
        help=f"from 2 to 4, separated by commas, of {', '.join(KINDS)} (or llm:MODEL)",
    )
    cmd.add_argument("--games", type=int, default=1)
    cmd.add_argument("--no-trade", action="store_true", help="forbid player trades")
    cmd.add_argument("--watch", action="store_true", help="tell what happens")
    cmd.add_argument(
        "--web",
        type=int,
        nargs="?",
        const=8000,
        metavar="PORT",
        help="show the board in the browser (port 8000 by default)",
    )
    cmd.add_argument(
        "--replay", type=Path, metavar="FILE", help="save the board as a web page"
    )
    cmd.add_argument(
        "--export",
        type=Path,
        metavar="FILE",
        help="save the game and its statistics as JSON (see view)",
    )
    cmd.set_defaults(run=play)

    old = commands.add_parser("view", help="a game saved with --export or in the page")
    old.add_argument("file", type=Path)
    old.add_argument("--replay", type=Path, metavar="FILE", help="as in play")
    old.add_argument(
        "--csv", type=Path, metavar="FOLDER", help="save its tables, one per file"
    )
    old.set_defaults(run=view)

    ref = commands.add_parser("referee", help="only the referee (needs a server)")
    ref.add_argument("jid")
    ref.add_argument("password")
    ref.add_argument("players", nargs="+", metavar="player_jid")
    ref.set_defaults(run=referee)

    many = commands.add_parser("compare", help="many games, to compare players")
    many.add_argument(
        "--players",
        type=player_list,
        default=["bdi", "heuristic", "reactive", "random"],
        help="as in play",
    )
    many.add_argument("--games", type=int, default=40)
    many.add_argument("--csv", type=Path, metavar="FILE", help="save each game")
    many.set_defaults(run=compare)

    for sub in (cmd, many):
        sub.add_argument(
            "--think", type=float, metavar="SECONDS", help="time for each decision"
        )
    for sub in (cmd, ref, many):
        sub.add_argument("--seed", type=int)
        sub.add_argument("--vps", type=int, default=10, help="points to win")

    one = commands.add_parser("player", help="only one player (needs a server)")
    one.add_argument("jid")
    one.add_argument("password")
    one.add_argument("referee", metavar="referee_jid")
    one.add_argument("--kind", type=player_kind, default="heuristic")
    one.set_defaults(run=player)

    for sub in (cmd, many, one):
        sub.add_argument(
            "--llm-model",
            default=os.environ.get("SPADE_LLM_MODEL"),
            help="LiteLLM name of the model of the llm players, e.g. ollama/llama3.2 "
            "(default: SPADE_LLM_MODEL)",
        )
        sub.add_argument(
            "--llm-url",
            default=os.environ.get("SPADE_LLM_BASE_URL"),
            help="address of its API (default: SPADE_LLM_BASE_URL)",
        )

    args = parser.parse_args()
    if args.command == "view":
        return view(args)
    shows = any(vars(args).get(option) for option in ("web", "replay", "export"))
    if shows and args.games > 1:
        parser.error("--web, --replay and --export are for one game, not --games")
    if "llm_model" in args:
        kinds = args.players if "players" in args else [args.kind]
        if "llm" in kinds and not args.llm_model:
            parser.error("which model? Use --llm-model, SPADE_LLM_MODEL or llm:MODEL")
        args.factory = partial(
            player_factory, model=args.llm_model, base_url=args.llm_url
        )
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("spade_catan").setLevel(
        logging.DEBUG if args.verbose else logging.WARNING
    )
    if args.command in ("play", "compare"):
        options = {"client_port": args.port, "server_port": args.port + 47}
        spade.run(args.run(args), True, xmpp_server_options=options)
    else:
        spade.run(args.run(args))


if __name__ == "__main__":
    main()
