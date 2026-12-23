"""Settlers of Catan played by SPADE agents, on the Catanatron engine."""

from .bdi_player import BDIPlayer
from .board import BoardAgent
from .config import GameConfig
from .human import HumanPlayer
from .lobby import LobbyAgent
from .player import PlayerAgent
from .protocol import Offer
from .referee import GameResult, RefereeAgent
from .spectator import SpectatorAgent
from .stats import game_stats, load_game, save_game, save_tables
from .strategies import HeuristicStrategy, RandomStrategy, ReactiveStrategy, Strategy
from .table import play_game, player_factory
from .view import GameView

__version__ = "0.1.0"

__all__ = [
    "BDIPlayer",
    "BoardAgent",
    "GameConfig",
    "GameResult",
    "GameView",
    "HeuristicStrategy",
    "HumanPlayer",
    "LobbyAgent",
    "Offer",
    "PlayerAgent",
    "RandomStrategy",
    "ReactiveStrategy",
    "RefereeAgent",
    "SpectatorAgent",
    "Strategy",
    "game_stats",
    "load_game",
    "play_game",
    "player_factory",
    "save_game",
    "save_tables",
]
