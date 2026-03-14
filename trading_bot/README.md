# Binance Futures Testnet Trading Bot

A clean Python CLI for placing orders on the Binance USDT-M Futures testnet.

Built around two principles: **don't surprise the user** (validate early, fail clearly) and **don't surprise the maintainer** (keep HTTP, business logic, and CLI in separate layers).

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py          # clean public API for the package
│   ├── client.py            # HTTP layer — signing, requests, response parsing
│   ├── orders.py            # order-building logic and OrderResult wrapper
│   ├── validators.py        # input validation (reusable by any interface)
│   └── logging_config.py    # rotating file + console handlers
├── cli.py                   # argparse CLI entry point
├── logs/
│   └── trading_bot.log      # created at runtime
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Setup

### 1. Get Testnet Credentials

1. Go to [https://testnet.binancefuture.com](https://testnet.binancefuture.com)
2. Log in with your GitHub account
3. Click **API Key** → generate a key pair
4. Copy the key and secret — you won't see the secret again

### 2. Clone & Install

```bash
git clone https://github.com/your-username/trading-bot.git
cd trading-bot

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 3. Configure Credentials

```bash
cp .env.example .env
# Edit .env and paste your API key + secret
```

`.env` is in `.gitignore` — it will never be committed.

---

## Running the Bot

### Check your balance first

```bash
python cli.py --check-balance
```

```
────────────────────────────────────────────────────────
  Binance Futures Testnet Bot
────────────────────────────────────────────────────────

Account Balances (non-zero)
  USDT        wallet: 10000.0000  available: 9851.2340
```

---

### Place a MARKET order

```bash
# Buy 0.01 BTC at market price
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
```

```
Order Request Summary
  Symbol     : BTCUSDT
  Side       : BUY
  Type       : MARKET
  Quantity   : 0.01

Place this order? [y/N]: y

Order Response
  Order ID     : 4854327891
  Symbol       : BTCUSDT
  Side         : BUY
  Type         : MARKET
  Status       : FILLED
  Quantity     : 0.01 (executed: 0.01)
  Price        : 83241.60

✓ Order placed successfully (status: FILLED)
```

---

### Place a LIMIT order

```bash
# Sell 0.01 BTC when price reaches $87,000
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 87000
```

```
Order Response
  Order ID     : 4854329204
  ...
  Status       : NEW        ← sitting in the order book, waiting
  Price        : 87000
  Time in Force: GTC
```

---

### Place a STOP_MARKET order (bonus order type)

```bash
# Trigger a market sell if price drops to $78,000 (stop-loss)
python cli.py --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.01 --stop-price 78000
```

---

### Dry run (validate without placing)

```bash
python cli.py --symbol BTCUSDT --side BUY --type LIMIT --quantity 0.01 --price 65000 --dry-run
```

Prints the order summary and exits — nothing hits the exchange. Useful for double-checking params.

---

### Full argument reference

```
usage: trading_bot [-h] [--symbol SYMBOL] [--side {BUY,SELL}]
                   [--type {MARKET,LIMIT,STOP_MARKET}] [--quantity QUANTITY]
                   [--price PRICE] [--stop-price STOP_PRICE]
                   [--check-balance] [--dry-run]

options:
  --symbol         Trading pair, e.g. BTCUSDT, ETHUSDT
  --side           BUY or SELL
  --type           MARKET, LIMIT, or STOP_MARKET
  --quantity       Amount of base asset
  --price          Limit price (required for LIMIT)
  --stop-price     Stop trigger price (required for STOP_MARKET)
  --check-balance  Print account balances and exit
  --dry-run        Validate and print what would be sent, but don't place
```

---

## Logging

Every run appends to `logs/trading_bot.log`.

- **Console**: INFO and above — just enough to follow what's happening
- **File**: DEBUG and above — full request/response details for debugging

The signature is redacted in logs (`***`) so the file is safe to share.

Log rotation kicks in at 5 MB, keeping 3 backups.

Sample log entries are included in `logs/trading_bot.log`.

---

## Error Handling

| Scenario | What happens |
|---|---|
| Missing credentials | Clear message + exit before any network call |
| Invalid input (bad symbol, negative qty, etc.) | Validation error with specific hint |
| LIMIT order with no price | Validation error |
| Exchange rejects order (bad symbol, insufficient margin) | Binance error code + message printed |
| Network timeout / connection refused | User-friendly message + logged |
| Keyboard interrupt at confirmation | Order cancelled cleanly |

---

## Assumptions

- **Testnet only** — the base URL is hardcoded to `https://testnet.binancefuture.com`. Swapping to production would require changing `BASE_URL` in `client.py` and thorough testing.
- **USDT-M futures** — the `/fapi/v1/` endpoint family. COIN-M (`/dapi/`) is out of scope.
- **One-way position mode** — the bot doesn't pass `positionSide`, which means it works in the default one-way mode. Hedge mode users would need to add that parameter.
- **No position tracking** — this is an order placement tool, not a full trading system. It doesn't track open positions or PnL.
- **GTC for limit orders** — Good Till Cancel is the most sensible default. Other `timeInForce` values (IOC, FOK) aren't exposed in the CLI but can be added in `orders.py` easily.

---

## Design Notes

**Why `requests` and not `python-binance`?**  
Direct REST calls give full visibility into what's going over the wire. No library abstraction layer means the signing logic, request format, and response handling are all explicit and auditable. It's also one fewer dependency to version-pin.

**Why separate `validators.py`?**  
So the same validation runs whether the trigger is a CLI argument, a JSON webhook body, or a future web UI — without copy-pasting.

**Why an `OrderResult` wrapper?**  
Raw Binance responses are dictionaries with 20+ keys. The wrapper pulls out the fields worth printing, adds convenience methods like `is_filled()`, and keeps the raw dict available if you need it.
