"""Command line: a whole game in a process, or one agent per process."""

import argparse
import logging
import os
import socket
import sys
from collections import Counter
from functools import partial
from pathlib import Path

import spade

from .board import BoardAgent, replay
from .compare import compare_players
from .config import PLAYERS, GameConfig
from .lobby import LobbyAgent
from .referee import GameResult, RefereeAgent
from .spectator import SpectatorAgent
from .stats import load_game, save_game, save_tables, summary
from .table import COLORS, KINDS, play_game, player_factory
from .workshop import Workshop


def show(result: GameResult) -> None:
    points = ", ".join(f"{c} {p}" for c, p in result.points.items())
    print(f"winner: {result.winner} in {result.turns} turns ({points})")
    print("  " + ", ".join(f"{k}: {n}" for k, n in sorted(result.stats.items())))


async def compare(args: argparse.Namespace) -> None:
    factories = [args.factory(spec) for spec in args.players]
    standings = await compare_players(
        factories,
        args.games,
        seed=args.config.seed or 0,
        progress=lambda i: print(f"\r{i}/{args.games} games", end="", file=sys.stderr),
        port=args.port,
        **args.config.game_options(),
    )
    print(file=sys.stderr)
    print(standings.table())
    if args.csv:
        args.csv.write_text(standings.csv(), encoding="utf-8")
        print(f"games saved in {args.csv}")


async def play(args: argparse.Namespace) -> None:
    wins: Counter = Counter()
    boards: list[BoardAgent] = []

    def make_board(*board_args, **kwargs) -> BoardAgent:
        boards.append(BoardAgent(*board_args, web_port=args.web, **kwargs))
        return boards[-1]

    if "human" in args.players:
        print(f"play in http://localhost:{args.web}", flush=True)
    watchers = [SpectatorAgent] if args.watch else []
    if args.web or args.replay or args.export:
        watchers.append(make_board)
    for i in range(args.games):
        seed = None if args.seed is None else args.seed + i
        result = await play_game(
            [args.factory(spec) for spec in args.players],
            seed=seed,
            watchers=watchers,
            port=args.port,
            **args.config.game_options(),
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


async def lobby(args: argparse.Namespace) -> None:
    kinds = dict.fromkeys(["human", *PLAYERS, *(["llm"] if args.llm_model else [])])
    kinds |= dict.fromkeys(args.agents)
    console = []
    if args.llm_model:
        console += ["--llm-model", args.llm_model]
    if args.llm_url:
        console += ["--llm-url", args.llm_url]
    agent = LobbyAgent(
        "lobby@localhost",
        "secret",
        {kind: args.factory(kind) for kind in kinds},
        web_port=args.web,
        at_once=args.at_once,
        console=tuple(console),
        workshop=args.workshop,
        port=args.port,
    )
    await agent.start()
    here = f"http://localhost:{args.web}"
    print(f"open {here} (Ctrl+C to quit)", flush=True)
    if args.workshop:
        print(f"write agents in {here}{agent.workshop_path}", flush=True)
        print("that address lets run code in this computer: do not share it")
    await spade.wait_until_finished(agent)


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
        spectators=tuple(args.board),
        hand_viewers=tuple(args.board),
        seed=args.seed,
        vps_to_win=args.vps,
        max_trades_per_turn=0 if args.no_trade else args.trades,
        decision_timeout=args.think or 5.0,
        port=args.port,
    )
    await agent.start()
    await spade.wait_until_finished(agent)
    if agent.result is None:
        raise SystemExit("the game did not finish")
    show(agent.result)


async def player(args: argparse.Namespace) -> None:
    make = args.factory(args.kind)
    agent = make(
        args.jid,
        args.password,
        args.referee,
        negotiation_timeout=args.think / 3 if args.think else 1.0,
        mind_readers=args.board,
        port=args.port,
    )
    await agent.start()
    await spade.wait_until_finished(agent)
    print(f"I was {agent.color}; the winner is {agent.winner}")


async def board(args: argparse.Namespace) -> None:
    agent = BoardAgent(
        args.jid, args.password, args.referee, web_port=args.web, port=args.port
    )
    await agent.start()
    print(f"board in http://localhost:{args.web} (Ctrl+C to quit)", flush=True)
    await agent.finished.wait()
    if agent.stats:
        print(summary(agent.stats), flush=True)
    if args.export:
        save_game(agent.snapshot(), args.export)
        print(f"game saved in {args.export}", flush=True)
    await spade.wait_until_finished(agent)


def player_kind(text: str) -> str:
    if text.partition(":")[0] != "llm":  # its model may come in another option
        try:
            player_factory(text)
        except ValueError as error:
            raise argparse.ArgumentTypeError(str(error)) from None
    return text


def kind_list(text: str) -> list[str]:
    return [player_kind(kind) for kind in text.split(",")]


def player_list(text: str) -> list[str]:
    kinds = kind_list(text)
    if not 2 <= len(kinds) <= 4:
        raise argparse.ArgumentTypeError("a game needs from 2 to 4 players")
    return kinds


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="spade-catan", description=__doc__)
    parser.add_argument("--port", type=int, default=5222, help="XMPP port")
    parser.add_argument("--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)

    cmd = commands.add_parser("play", help="everything here, with its own XMPP server")
    cmd.add_argument(
        "--players",
        type=player_list,
        default=list(PLAYERS),
        help=f"from 2 to 4, separated by commas, of {', '.join(KINDS)}, bdi:FILE.asl, "
        "llm:MODEL, or your own FILE.py:CLASS",
    )
    cmd.add_argument("--games", type=int, default=1)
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

    web = commands.add_parser("web", help="launch and compare games from a web page")
    web.add_argument("--web", type=int, default=8000, metavar="PORT")
    web.add_argument(
        "--agents",
        type=kind_list,
        default=[],
        metavar="LIST",
        help="your own players, to choose them in the page: FILE.py:CLASS, "
        "bdi:FILE.asl or llm:MODEL, separated by commas",
    )
    web.add_argument(
        "--at-once",
        type=int,
        default=2,
        metavar="N",
        help="games that are played at the same time: the others wait",
    )
    web.add_argument(
        "--workshop",
        nargs="?",
        const="my_agents",
        metavar="FOLDER",
        help="write agents in the page, kept in this folder (default my_agents)",
    )
    web.set_defaults(run=lobby)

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
    ref.add_argument(
        "--board",
        action="append",
        default=[],
        metavar="JID",
        help="a board, which will see the cards of everybody",
    )
    ref.set_defaults(run=referee)

    page = commands.add_parser("board", help="only the board (needs a server)")
    page.add_argument("jid")
    page.add_argument("password")
    page.add_argument("referee", metavar="referee_jid")
    page.add_argument("--web", type=int, default=8000, metavar="PORT")
    page.add_argument("--export", type=Path, metavar="FILE", help="as in play")
    page.set_defaults(run=board)

    many = commands.add_parser("compare", help="many games, to compare players")
    many.add_argument(
        "--players",
        type=player_list,
        default=list(PLAYERS),
        help="as in play",
    )
    many.add_argument("--games", type=int, default=40)
    many.add_argument("--csv", type=Path, metavar="FILE", help="save each game")
    many.set_defaults(run=compare)

    for sub in (cmd, ref, many):
        sub.add_argument(
            "--trades",
            type=int,
            default=3,
            metavar="N",
            help="deals that a player may bring to the referee in a turn",
        )
        sub.add_argument("--no-trade", action="store_true", help="the same as 0")
        sub.add_argument("--seed", type=int)
        sub.add_argument("--vps", type=int, default=10, help="points to win")

    one = commands.add_parser("player", help="only one player (needs a server)")
    one.add_argument("jid")
    one.add_argument("password")
    one.add_argument("referee", metavar="referee_jid")
    one.add_argument(
        "--kind", type=player_kind, default="heuristic", help="as each of --players"
    )
    one.add_argument(
        "--board",
        action="append",
        default=[],
        metavar="JID",
        help="a board, which will be told how it reasons",
    )
    one.set_defaults(run=player)

    for sub in (cmd, ref, many, one):
        sub.add_argument(
            "--think", type=float, metavar="SECONDS", help="time for each decision"
        )

    for sub in (cmd, web, many, one):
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

    return parser


def in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main() -> None:
    parser = make_parser()
    args = parser.parse_args()
    if args.command == "view":
        return view(args)
    shows = any(vars(args).get(option) for option in ("web", "replay", "export"))
    if args.command == "play" and shows and args.games > 1:
        parser.error("--web, --replay and --export are for one game, not --games")
    if args.command == "web" and args.at_once < 1:
        parser.error("--at-once must be 1 or more")
    if args.command == "web" and args.workshop:
        try:
            args.workshop = Workshop(args.workshop)
        except ValueError as error:
            parser.error(str(error))
    if args.command in ("play", "compare", "referee"):
        kinds = args.players if args.command != "referee" else PLAYERS
        trades = 0 if args.no_trade else args.trades
        try:
            args.config = GameConfig(kinds, args.vps, args.seed, trades, args.think)
        except ValueError as error:
            parser.error(str(error))
        if args.command == "compare":
            try:
                args.config.check_for_many()
            except ValueError as error:
                parser.error(str(error))
        if args.command == "play" and "human" in kinds and not args.web:
            parser.error("a human plays in the page: add --web")
    if args.command == "player" and args.kind == "human" and not args.board:
        parser.error("a human plays in a board: say which with --board")
    if "llm_model" in args:
        kinds = next(
            vars(args)[name] for name in ("players", "agents", "kind") if name in args
        )
        kinds = [kinds] if isinstance(kinds, str) else kinds
        if "llm" in kinds and not args.llm_model:
            parser.error("which model? Use --llm-model, SPADE_LLM_MODEL or llm:MODEL")
        args.factory = partial(
            player_factory, model=args.llm_model, base_url=args.llm_url
        )
    embedded = args.command in ("play", "compare", "web")
    needed = {"--port": [args.port, args.port + 47]} if embedded else {}
    if vars(args).get("web"):
        needed["--web"] = [args.web]
    for option, ports in needed.items():
        for port in filter(in_use, ports):
            parser.error(f"the port {port} is in use: choose another with {option}")
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("spade_catan").setLevel(
        logging.DEBUG if args.verbose else logging.WARNING
    )
    if embedded:
        options = {"client_port": args.port, "server_port": args.port + 47}
        spade.run(args.run(args), True, xmpp_server_options=options)
    else:
        spade.run(args.run(args))


if __name__ == "__main__":
    main()
