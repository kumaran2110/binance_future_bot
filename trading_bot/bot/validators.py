"""
validators.py
-------------
All input validation lives here so the CLI and any future interface
(web, webhook, etc.) can reuse the same rules without duplicating logic.

Raises ValueError with a human-readable message on any bad input.
"""

from decimal import Decimal, InvalidOperation

# Binance Futures only supports these on USDT-M testnet
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET"}
VALID_SIDES = {"BUY", "SELL"}

# Rough sanity caps — not official limits, just "did you fat-finger this?"
MAX_QUANTITY = Decimal("1_000_000")
MAX_PRICE = Decimal("10_000_000")


def validate_symbol(symbol: str) -> str:
    """
    Symbol must be a non-empty uppercase alphanumeric string.
    We don't hit the exchange to verify it exists here — that's the API's job.
    """
    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("Symbol cannot be empty.")
    if not symbol.isalnum():
        raise ValueError(
            f"Symbol '{symbol}' looks off — it should be something like BTCUSDT or ETHUSDT."
        )
    return symbol


def validate_side(side: str) -> str:
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValueError(
            f"Side must be BUY or SELL, got '{side}'."
        )
    return side


def validate_order_type(order_type: str) -> str:
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Order type must be one of {sorted(VALID_ORDER_TYPES)}, got '{order_type}'."
        )
    return order_type


def validate_quantity(quantity: str) -> Decimal:
    try:
        qty = Decimal(str(quantity))
    except InvalidOperation:
        raise ValueError(f"Quantity '{quantity}' is not a valid number.")

    if qty <= 0:
        raise ValueError(f"Quantity must be greater than zero, got {qty}.")
    if qty > MAX_QUANTITY:
        raise ValueError(
            f"Quantity {qty} seems unreasonably large (max sanity cap: {MAX_QUANTITY}). "
            "Double-check your input."
        )
    return qty


def validate_price(price: str) -> Decimal:
    try:
        p = Decimal(str(price))
    except InvalidOperation:
        raise ValueError(f"Price '{price}' is not a valid number.")

    if p <= 0:
        raise ValueError(f"Price must be greater than zero, got {p}.")
    if p > MAX_PRICE:
        raise ValueError(
            f"Price {p} seems unreasonably large (max sanity cap: {MAX_PRICE})."
        )
    return p


def validate_order_params(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str,
    price: str | None = None,
    stop_price: str | None = None,
) -> dict:
    """
    Validate all order parameters at once and return a clean dict.
    This is the main entry point called by both CLI and any future interface.
    """
    result: dict = {}

    result["symbol"] = validate_symbol(symbol)
    result["side"] = validate_side(side)
    result["order_type"] = validate_order_type(order_type)
    result["quantity"] = validate_quantity(quantity)

    # LIMIT orders need a price
    if result["order_type"] == "LIMIT":
        if price is None:
            raise ValueError("A price is required for LIMIT orders.")
        result["price"] = validate_price(price)

    # STOP_MARKET orders need a stop price
    if result["order_type"] == "STOP_MARKET":
        if stop_price is None:
            raise ValueError("A stop price (--stop-price) is required for STOP_MARKET orders.")
        result["stop_price"] = validate_price(stop_price)

    # MARKET orders don't use price — warn if someone passes one by mistake
    if result["order_type"] == "MARKET" and price is not None:
        # Not fatal, just a heads-up
        result["_ignored_price_warning"] = (
            "Price was provided but will be ignored for MARKET orders."
        )

    return result
