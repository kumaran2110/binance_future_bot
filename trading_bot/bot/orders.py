"""
orders.py
---------
Translates validated user intent into Binance API payloads,
places the order, and returns a clean summary dict.

The separation between client.py (HTTP layer) and this file (business logic)
means we can unit-test order-building without touching the network.
"""

from decimal import Decimal
from typing import Any

from bot.client import BinanceAPIError, BinanceClient
from bot.logging_config import setup_logger

logger = setup_logger("bot.orders")


class OrderResult:
    """
    Wraps the raw Binance response into something easier to print and test.
    We pull out the fields we care about and leave the rest in `.raw`.
    """

    def __init__(self, raw: dict):
        self.raw = raw
        self.order_id: int = raw.get("orderId", 0)
        self.symbol: str = raw.get("symbol", "")
        self.side: str = raw.get("side", "")
        self.order_type: str = raw.get("type", "")
        self.status: str = raw.get("status", "")
        self.orig_qty: str = raw.get("origQty", "0")
        self.executed_qty: str = raw.get("executedQty", "0")
        self.avg_price: str = raw.get("avgPrice", "0")
        self.price: str = raw.get("price", "0")
        self.stop_price: str = raw.get("stopPrice", "0")
        self.client_order_id: str = raw.get("clientOrderId", "")
        self.time_in_force: str = raw.get("timeInForce", "")

    def is_filled(self) -> bool:
        return self.status == "FILLED"

    def is_open(self) -> bool:
        return self.status in ("NEW", "PARTIALLY_FILLED")

    def display_price(self) -> str:
        """Return avg fill price if filled, limit price otherwise."""
        if self.avg_price and self.avg_price != "0":
            return self.avg_price
        if self.price and self.price != "0":
            return self.price
        return "market"

    def __str__(self) -> str:
        lines = [
            f"  Order ID     : {self.order_id}",
            f"  Symbol       : {self.symbol}",
            f"  Side         : {self.side}",
            f"  Type         : {self.order_type}",
            f"  Status       : {self.status}",
            f"  Quantity     : {self.orig_qty} (executed: {self.executed_qty})",
            f"  Price        : {self.display_price()}",
        ]
        if self.stop_price and self.stop_price != "0":
            lines.append(f"  Stop Price   : {self.stop_price}")
        if self.time_in_force:
            lines.append(f"  Time in Force: {self.time_in_force}")
        return "\n".join(lines)


# ------------------------------------------------------------------
# Order builders
# ------------------------------------------------------------------

def _format_decimal(value: Decimal) -> str:
    """
    Strip trailing zeros so 0.001000 becomes 0.001.
    Binance is fussy about precision — we let the exchange info
    handle actual tick/lot enforcement, but clean formatting helps.
    """
    return f"{value:.8f}".rstrip("0").rstrip(".")


def _build_market_order(symbol: str, side: str, quantity: Decimal) -> dict:
    return {
        "symbol": symbol,
        "side": side,
        "type": "MARKET",
        "quantity": _format_decimal(quantity),
    }


def _build_limit_order(
    symbol: str, side: str, quantity: Decimal, price: Decimal
) -> dict:
    return {
        "symbol": symbol,
        "side": side,
        "type": "LIMIT",
        "quantity": _format_decimal(quantity),
        "price": _format_decimal(price),
        "timeInForce": "GTC",  # Good Till Cancel — most common default
    }


def _build_stop_market_order(
    symbol: str, side: str, quantity: Decimal, stop_price: Decimal
) -> dict:
    """
    STOP_MARKET triggers a market order when price hits stop_price.
    Useful as a stop-loss on an existing position.
    """
    return {
        "symbol": symbol,
        "side": side,
        "type": "STOP_MARKET",
        "quantity": _format_decimal(quantity),
        "stopPrice": _format_decimal(stop_price),
    }


# ------------------------------------------------------------------
# Main entry point
# ------------------------------------------------------------------

def place_order(
    client: BinanceClient,
    symbol: str,
    side: str,
    order_type: str,
    quantity: Decimal,
    price: Decimal | None = None,
    stop_price: Decimal | None = None,
) -> OrderResult:
    """
    Build the payload, fire the order, and return an OrderResult.

    Raises:
        BinanceAPIError  – exchange rejected the order
        requests.RequestException – network issue
        ValueError – programmer error (missing required param)
    """

    # --- Build payload ---
    if order_type == "MARKET":
        payload = _build_market_order(symbol, side, quantity)
    elif order_type == "LIMIT":
        if price is None:
            raise ValueError("price is required for LIMIT orders")
        payload = _build_limit_order(symbol, side, quantity, price)
    elif order_type == "STOP_MARKET":
        if stop_price is None:
            raise ValueError("stop_price is required for STOP_MARKET orders")
        payload = _build_stop_market_order(symbol, side, quantity, stop_price)
    else:
        raise ValueError(f"Unhandled order type: {order_type}")

    # Log what we're about to send (summary only — client.py logs full payload at DEBUG)
    logger.info(
        "Placing %s %s order | symbol=%s qty=%s%s",
        side,
        order_type,
        symbol,
        _format_decimal(quantity),
        f" price={_format_decimal(price)}" if price else "",
    )

    try:
        raw = client.place_order(**payload)
    except BinanceAPIError as exc:
        logger.error("Order rejected by exchange: %s", exc)
        raise
    except Exception as exc:
        logger.error("Unexpected error placing order: %s", exc)
        raise

    result = OrderResult(raw)
    logger.info(
        "Order placed successfully | orderId=%s status=%s executedQty=%s",
        result.order_id,
        result.status,
        result.executed_qty,
    )
    return result
