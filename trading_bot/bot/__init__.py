"""
bot package
-----------
Exposes the public API so callers can do:
    from bot import BinanceClient, place_order
instead of hunting through submodules.
"""

from bot.client import BinanceAPIError, BinanceClient
from bot.logging_config import setup_logger
from bot.orders import OrderResult, place_order
from bot.validators import validate_order_params

__all__ = [
    "BinanceClient",
    "BinanceAPIError",
    "OrderResult",
    "place_order",
    "validate_order_params",
    "setup_logger",
]
