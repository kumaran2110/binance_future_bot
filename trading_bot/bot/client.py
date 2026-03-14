"""
client.py
---------
Thin wrapper around Binance Futures Testnet REST API.

Why direct REST calls instead of python-binance?
  - Full visibility into what's being sent and received
  - No library version surprises
  - Easier to log exactly what hit the wire

All signing follows Binance's HMAC-SHA256 spec:
  https://binance-docs.github.io/apidocs/futures/en/#signed-trade-and-user_data-endpoint-security
"""

import hashlib
import hmac
import time
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode

import requests

from bot.logging_config import setup_logger

BASE_URL = "https://testnet.binancefuture.com"
RECV_WINDOW = 5000  # milliseconds — how long the server accepts a request after its timestamp

logger = setup_logger("bot.client")


class BinanceAPIError(Exception):
    """Raised when Binance returns an error code in the response body."""

    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"Binance API error {code}: {message}")


class BinanceClient:
    """
    Handles authentication, request signing, and raw HTTP calls.
    Keeps no order logic here — that lives in orders.py.
    """

    def __init__(self, api_key: str, api_secret: str, timeout: int = 10):
        if not api_key or not api_secret:
            raise ValueError(
                "API key and secret are required. "
                "Set BINANCE_API_KEY and BINANCE_API_SECRET in your .env file."
            )
        self._api_key = api_key
        self._api_secret = api_secret
        self._timeout = timeout

        self._session = requests.Session()
        self._session.headers.update(
            {
                "X-MBX-APIKEY": self._api_key,
                "Content-Type": "application/json",
            }
        )
        logger.debug("BinanceClient initialised (testnet: %s)", BASE_URL)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _timestamp(self) -> int:
        """Current time in milliseconds — Binance requires this on signed endpoints."""
        return int(time.time() * 1000)

    def _sign(self, params: dict) -> str:
        """
        Build the query string and HMAC-SHA256 sign it.
        Returns the signature (not the full query string).
        """
        query_string = urlencode(params)
        signature = hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return signature

    def _request(self, method: str, endpoint: str, signed: bool, **params) -> Any:
        """
        Low-level request dispatcher.
        - Adds timestamp + signature for signed endpoints.
        - Logs the outgoing request and the raw response.
        - Raises BinanceAPIError on API-level errors.
        - Raises requests.RequestException on network failures.
        """
        url = f"{BASE_URL}{endpoint}"

        if signed:
            params["timestamp"] = self._timestamp()
            params["recvWindow"] = RECV_WINDOW
            params["signature"] = self._sign(params)

        logger.debug("→ %s %s | params: %s", method.upper(), endpoint, _redact(params))

        try:
            if method.upper() == "GET":
                response = self._session.get(url, params=params, timeout=self._timeout)
            elif method.upper() == "POST":
                response = self._session.post(url, params=params, timeout=self._timeout)
            elif method.upper() == "DELETE":
                response = self._session.delete(url, params=params, timeout=self._timeout)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")

        except requests.exceptions.ConnectionError as exc:
            logger.error("Network error reaching %s: %s", url, exc)
            raise
        except requests.exceptions.Timeout:
            logger.error("Request to %s timed out after %ds", url, self._timeout)
            raise

        logger.debug(
            "← %s %s | status: %d | body: %s",
            method.upper(),
            endpoint,
            response.status_code,
            response.text[:2000],  # cap log line length
        )

        data = response.json()

        # Binance puts error details in the body even on non-2xx responses
        if isinstance(data, dict) and "code" in data and data["code"] != 200:
            raise BinanceAPIError(code=data["code"], message=data.get("msg", "unknown error"))

        if not response.ok:
            response.raise_for_status()

        return data

    # ------------------------------------------------------------------
    # Public API surface
    # ------------------------------------------------------------------

    def get_server_time(self) -> dict:
        """Quick connectivity check — no auth needed."""
        return self._request("GET", "/fapi/v1/time", signed=False)

    def get_exchange_info(self) -> dict:
        """Symbol metadata, tick sizes, lot sizes, etc."""
        return self._request("GET", "/fapi/v1/exchangeInfo", signed=False)

    def get_account(self) -> dict:
        """Account balances and positions."""
        return self._request("GET", "/fapi/v2/account", signed=True)

    def place_order(self, **order_params) -> dict:
        """
        POST a new order. Caller is responsible for building the right params
        (see orders.py). Returns the raw response dict from Binance.
        """
        return self._request("POST", "/fapi/v1/order", signed=True, **order_params)

    def cancel_order(self, symbol: str, order_id: int) -> dict:
        return self._request(
            "DELETE",
            "/fapi/v1/order",
            signed=True,
            symbol=symbol,
            orderId=order_id,
        )

    def get_open_orders(self, symbol: str | None = None) -> list:
        params = {}
        if symbol:
            params["symbol"] = symbol
        return self._request("GET", "/fapi/v1/openOrders", signed=True, **params)


# ------------------------------------------------------------------
# Utility
# ------------------------------------------------------------------

def _redact(params: dict) -> dict:
    """Hide the signature in logs — it's a derived value, not a secret,
    but keeping it out reduces noise and avoids copy-paste mishaps."""
    return {k: ("***" if k == "signature" else v) for k, v in params.items()}
