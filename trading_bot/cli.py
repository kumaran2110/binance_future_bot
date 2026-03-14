#!/usr/bin/env python3
"""
cli.py
------
Command-line interface for the Binance Futures Testnet trading bot.

Usage examples are in README.md.
Run with:  python cli.py --help
"""

import argparse
import os
import sys
from decimal import Decimal

from dotenv import load_dotenv

# Load .env before importing anything that reads env vars
load_dotenv()

from bot import (
    BinanceAPIError,
    BinanceClient,
    OrderResult,
    place_order,
    setup_logger,
    validate_order_params,
)

logger = setup_logger("bot.cli")

# ANSI colours — skipped if stdout isn't a terminal
GREEN = "\033[92m" if sys.stdout.isatty() else ""
RED = "\033[91m" if sys.stdout.isatty() else ""
YELLOW = "\033[93m" if sys.stdout.isatty() else ""
CYAN = "\033[96m" if sys.stdout.isatty() else ""
BOLD = "\033[1m" if sys.stdout.isatty() else ""
RESET = "\033[0m" if sys.stdout.isatty() else ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description=(
            f"{BOLD}Binance Futures Testnet Trading Bot{RESET}\n"
            "Places MARKET, LIMIT, and STOP_MARKET orders on USDT-M testnet."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  # Market buy 0.01 BTC
  python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

  # Limit sell 0.01 BTC at $65,000
  python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000

  # Stop-market sell (stop-loss) triggered at $58,000
  python cli.py --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.01 --stop-price 58000

  # Check your USDT balance first
  python cli.py --check-balance
        """,
    )

    parser.add_argument(
        "--symbol",
        type=str,
        help="Trading pair, e.g. BTCUSDT, ETHUSDT",
    )
    parser.add_argument(
        "--side",
        type=str,
        choices=["BUY", "SELL"],
        help="Order direction",
    )
    parser.add_argument(
        "--type",
        dest="order_type",
        type=str,
        choices=["MARKET", "LIMIT", "STOP_MARKET"],
        help="Order type",
    )
    parser.add_argument(
        "--quantity",
        type=str,
        help="Amount of base asset to buy/sell",
    )
    parser.add_argument(
        "--price",
        type=str,
        default=None,
        help="Limit price (required for LIMIT orders)",
    )
    parser.add_argument(
        "--stop-price",
        type=str,
        default=None,
        dest="stop_price",
        help="Stop trigger price (required for STOP_MARKET orders)",
    )
    parser.add_argument(
        "--check-balance",
        action="store_true",
        help="Print USDT balance and exit without placing an order",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate inputs and print what would be sent, but don't actually place the order",
    )

    return parser


def print_banner():
    print(f"\n{BOLD}{CYAN}{'─' * 52}{RESET}")
    print(f"{BOLD}{CYAN}  Binance Futures Testnet Bot{RESET}")
    print(f"{CYAN}{'─' * 52}{RESET}\n")


def print_order_summary(params: dict, dry_run: bool = False):
    tag = f"{YELLOW}[DRY RUN]{RESET} " if dry_run else ""
    print(f"{tag}{BOLD}Order Request Summary{RESET}")
    print(f"  Symbol     : {params['symbol']}")
    print(f"  Side       : {params['side']}")
    print(f"  Type       : {params['order_type']}")
    print(f"  Quantity   : {params['quantity']}")
    if "price" in params:
        print(f"  Price      : {params['price']}")
    if "stop_price" in params:
        print(f"  Stop Price : {params['stop_price']}")


def print_order_result(result: OrderResult):
    status_colour = GREEN if result.is_filled() else YELLOW
    print(f"\n{BOLD}Order Response{RESET}")
    print(str(result))
    print(
        f"\n{status_colour}{BOLD}✓ Order placed successfully "
        f"(status: {result.status}){RESET}"
    )


def print_failure(message: str):
    print(f"\n{RED}{BOLD}✗ {message}{RESET}")


def get_client() -> BinanceClient:
    """Read credentials from environment and build the client."""
    api_key = os.getenv("BINANCE_API_KEY", "").strip()
    api_secret = os.getenv("BINANCE_API_SECRET", "").strip()

    if not api_key or not api_secret:
        print_failure(
            "BINANCE_API_KEY and BINANCE_API_SECRET must be set.\n"
            "  Create a .env file based on .env.example, or export them directly."
        )
        sys.exit(1)

    return BinanceClient(api_key=api_key, api_secret=api_secret)


def handle_check_balance(client: BinanceClient):
    """Print USDT (and a few other) balances from the testnet account."""
    print(f"\n{BOLD}Account Balances (non-zero){RESET}")
    try:
        account = client.get_account()
        assets = [a for a in account.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
        if not assets:
            print("  No non-zero balances found.")
        for asset in assets:
            print(
                f"  {asset['asset']:10s}  wallet: {float(asset['walletBalance']):.4f}"
                f"  available: {float(asset['availableBalance']):.4f}"
            )
    except BinanceAPIError as exc:
        print_failure(f"Could not fetch account info: {exc}")
        logger.error("Balance check failed: %s", exc)
        sys.exit(1)


def main():
    print_banner()
    parser = build_parser()
    args = parser.parse_args()

    # --- Balance check mode ---
    if args.check_balance:
        client = get_client()
        handle_check_balance(client)
        sys.exit(0)

    # --- Require order params when not doing a balance check ---
    missing = [f"--{f}" for f in ("symbol", "side", "order_type", "quantity") if not getattr(args, f, None)]
    if missing:
        parser.print_help()
        print(f"\n{RED}Missing required arguments: {', '.join(missing)}{RESET}")
        sys.exit(1)

    # --- Validate ---
    logger.info(
        "CLI invoked | symbol=%s side=%s type=%s qty=%s",
        args.symbol,
        args.side,
        args.order_type,
        args.quantity,
    )

    try:
        params = validate_order_params(
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
        )
    except ValueError as exc:
        print_failure(f"Validation error: {exc}")
        logger.warning("Input validation failed: %s", exc)
        sys.exit(1)

    print_order_summary(params, dry_run=args.dry_run)

    # Warn about ignored price
    if "_ignored_price_warning" in params:
        print(f"\n{YELLOW}Note: {params['_ignored_price_warning']}{RESET}")

    if args.dry_run:
        print(f"\n{YELLOW}{BOLD}Dry run complete — no order was placed.{RESET}")
        logger.info("Dry run — order not placed.")
        sys.exit(0)

    # --- Confirm before placing ---
    try:
        confirm = input(f"\n{BOLD}Place this order? [y/N]: {RESET}").strip().lower()
    except (EOFError, KeyboardInterrupt):
        # Non-interactive mode (e.g. piped input) — proceed without prompt
        confirm = "y"

    if confirm not in ("y", "yes"):
        print("Cancelled.")
        logger.info("Order cancelled by user at confirmation prompt.")
        sys.exit(0)

    # --- Place order ---
    client = get_client()

    import requests as req  # local import to avoid polluting top-level namespace

    try:
        result = place_order(
            client=client,
            symbol=params["symbol"],
            side=params["side"],
            order_type=params["order_type"],
            quantity=params["quantity"],
            price=params.get("price"),
            stop_price=params.get("stop_price"),
        )
        print_order_result(result)

    except BinanceAPIError as exc:
        print_failure(f"Exchange rejected the order: {exc.message} (code {exc.code})")
        logger.error("Order failed with API error %d: %s", exc.code, exc.message)
        sys.exit(1)

    except req.exceptions.ConnectionError:
        print_failure("Could not reach Binance testnet. Check your internet connection.")
        logger.error("Connection error placing order.")
        sys.exit(1)

    except req.exceptions.Timeout:
        print_failure("Request timed out. The testnet may be slow — try again in a moment.")
        logger.error("Timeout placing order.")
        sys.exit(1)

    except Exception as exc:
        print_failure(f"Unexpected error: {exc}")
        logger.exception("Unhandled exception in main:")
        sys.exit(1)

    print()


if __name__ == "__main__":
    main()
