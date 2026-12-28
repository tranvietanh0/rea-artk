#!/usr/bin/env python3
"""Intentional local business-logic lab for logic-harness.py.

This server is deliberately vulnerable. It is for local verification and training
only; do not expose it to a network. Run with --safe to enable the fixed controls.

Deliberate flaws in default mode:
  1. Coupon redemption check-then-credit race (same single-use coupon can credit
     multiple times under concurrent requests).
  2. Order read IDOR (any authenticated user can read any order).
  3. Missing admin authorization on order approval.
  4. Mass assignment of the role field through PATCH /api/me.
  5. Over-refund: a refund may exceed the order amount or remaining refundable balance.
  6. Refund before approval: a pending order can be refunded.
  7. Wallet transfer TOCTOU double-spend race (balance is checked, then spent outside the lock).
  8. Illegal cancellation after approval; a concurrent refund/cancel can both succeed.

The --safe mode implements atomic redemption/transfer, ownership checks, admin checks,
role-field allowlisting, refund limits and legal order-state transitions so the same
harness spec can be checked for false positives.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

MAX_BODY = 1_000_000


class LabState:
    def __init__(self, safe: bool, delay: float, verbose: bool = False) -> None:
        self.safe = safe
        self.delay = delay
        self.verbose = verbose
        self.lock = threading.Lock()
        self.users: dict[str, dict[str, Any]] = {
            "alice": {"username": "alice", "password": "alice-pass-123", "role": "user", "display_name": "Alice", "balance": 0, "email": "alice@example.invalid"},
            "bob": {"username": "bob", "password": "bob-pass-123", "role": "user", "display_name": "Bob", "balance": 0, "email": "bob@example.invalid"},
            "carol": {"username": "carol", "password": "carol-pass-123", "role": "user", "display_name": "Carol", "balance": 0, "email": "carol@example.invalid"},
            "dave": {"username": "dave", "password": "dave-pass-123", "role": "user", "display_name": "Dave", "balance": 0, "email": "dave@example.invalid"},
            "admin": {"username": "admin", "password": "admin-pass-123", "role": "admin", "display_name": "Admin", "balance": 0, "email": "admin@example.invalid"},
        }
        self.tokens: dict[str, str] = {}
        self.orders: dict[str, dict[str, Any]] = {}
        self.order_seq = 0
        self.coupons: dict[str, dict[str, Any]] = {}
        self.ledger: list[dict[str, Any]] = []
        self.ledger_seq = 0

    def public_user(self, username: str) -> dict[str, Any]:
        user = self.users[username]
        return {
            "username": user["username"],
            "role": user["role"],
            "display_name": user["display_name"],
            "email": user["email"],
            "balance": user["balance"],
        }

    def add_ledger_locked(self, actor: str, kind: str, ref: str, amount: int) -> None:
        self.ledger_seq += 1
        self.ledger.append(
            {
                "id": self.ledger_seq,
                "actor": actor,
                "kind": kind,
                "ref": ref,
                "amount": amount,
                "balance_after": self.users[actor]["balance"],
            }
        )


class LabServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128

    def __init__(self, server_address: tuple[str, int], state: LabState) -> None:
        self.state = state
        super().__init__(server_address, LabHandler)


class LabHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: LabServer

    def log_message(self, fmt: str, *args: Any) -> None:
        if self.server.state.verbose:
            super().log_message(fmt, *args)

    def _send(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass
        self.close_connection = True

    def _read_json(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length") or "0"
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if length < 0 or length > MAX_BODY:
            raise ValueError("body too large")
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid JSON body") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def _auth(self) -> str | None:
        header = self.headers.get("Authorization") or ""
        if not header.lower().startswith("bearer "):
            return None
        token = header.split(None, 1)[1].strip()
        with self.server.state.lock:
            return self.server.state.tokens.get(token)

    # ---- GET -----------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        state = self.server.state
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/health":
            self._send(200, {"status": "ok", "mode": "safe" if state.safe else "vulnerable"})
            return
        actor = self._auth()
        if actor is None:
            self._send(401, {"error": "authentication required"})
            return

        if path == "/api/me":
            with state.lock:
                self._send(200, state.public_user(actor))
            return

        if path == "/api/wallet":
            with state.lock:
                data = {
                    "balance": state.users[actor]["balance"],
                    "ledger": [dict(entry) for entry in state.ledger if entry["actor"] == actor],
                }
            self._send(200, data)
            return

        if path == "/api/admin/users":
            with state.lock:
                if state.users[actor]["role"] != "admin":
                    self._send(403, {"error": "admin role required"})
                    return
                self._send(200, {"users": [state.public_user(name) for name in sorted(state.users)]})
            return

        match = re.fullmatch(r"/api/orders/([A-Za-z0-9_.-]+)", path)
        if match:
            order_id = match.group(1)
            with state.lock:
                order = state.orders.get(order_id)
                if order is None:
                    self._send(404, {"error": "order not found"})
                    return
                if state.safe and order["owner"] != actor and state.users[actor]["role"] != "admin":
                    self._send(404, {"error": "order not found"})
                    return
                self._send(200, dict(order))
            return

        self._send(404, {"error": "not found"})

    # ---- POST ----------------------------------------------------------
    def do_POST(self) -> None:  # noqa: N802
        state = self.server.state
        path = urllib.parse.urlsplit(self.path).path
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send(400, {"error": str(exc)})
            return

        if path == "/api/login":
            username = body.get("username")
            password = body.get("password")
            with state.lock:
                user = state.users.get(str(username))
                if user is None or user["password"] != password:
                    self._send(401, {"error": "invalid credentials"})
                    return
                token = secrets.token_hex(16)
                state.tokens[token] = user["username"]
                payload = {"token": token, "user": state.public_user(user["username"])}
            self._send(200, payload)
            return

        actor = self._auth()
        if actor is None:
            self._send(401, {"error": "authentication required"})
            return

        if path == "/api/admin/coupons":
            with state.lock:
                if state.users[actor]["role"] != "admin":
                    self._send(403, {"error": "admin role required"})
                    return
                code = body.get("code")
                amount = body.get("amount")
                if not isinstance(code, str) or not code.strip():
                    self._send(400, {"error": "code is required"})
                    return
                if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0 or amount > 100_000:
                    self._send(400, {"error": "amount must be a positive integer"})
                    return
                if code in state.coupons:
                    self._send(409, {"error": "coupon already exists"})
                    return
                state.coupons[code] = {"code": code, "amount": amount, "used": False, "redeemed_by": []}
            self._send(201, {"code": code, "amount": amount, "used": False})
            return

        if path == "/api/redeem":
            code = body.get("code")
            if not isinstance(code, str) or not code:
                self._send(400, {"error": "code is required"})
                return
            if state.safe:
                with state.lock:
                    coupon = state.coupons.get(code)
                    if coupon is None:
                        self._send(404, {"error": "coupon not found"})
                        return
                    if coupon["used"]:
                        self._send(409, {"error": "coupon already redeemed"})
                        return
                    coupon["used"] = True
                    coupon["redeemed_by"].append(actor)
                    state.users[actor]["balance"] += coupon["amount"]
                    state.add_ledger_locked(actor, "coupon", code, coupon["amount"])
                    payload = {
                        "redeemed": True,
                        "code": code,
                        "amount": coupon["amount"],
                        "balance": state.users[actor]["balance"],
                    }
                self._send(200, payload)
                return
            # Deliberate check-then-act race: the second check before credit is absent.
            with state.lock:
                coupon = state.coupons.get(code)
                if coupon is None:
                    self._send(404, {"error": "coupon not found"})
                    return
                if coupon["used"]:
                    self._send(409, {"error": "coupon already redeemed"})
                    return
                amount = coupon["amount"]
            time.sleep(state.delay)
            with state.lock:
                coupon = state.coupons[code]
                coupon["used"] = True
                coupon["redeemed_by"].append(actor)
                state.users[actor]["balance"] += amount
                state.add_ledger_locked(actor, "coupon", code, amount)
                payload = {
                    "redeemed": True,
                    "code": code,
                    "amount": amount,
                    "balance": state.users[actor]["balance"],
                }
            self._send(200, payload)
            return

        if path == "/api/orders":
            title = body.get("title")
            amount = body.get("amount")
            if title is not None and not isinstance(title, str):
                self._send(400, {"error": "title must be a string"})
                return
            if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0 or amount > 1_000_000:
                self._send(400, {"error": "amount must be a positive integer"})
                return
            with state.lock:
                state.order_seq += 1
                order_id = f"ord-{state.order_seq:04d}"
                order = {
                    "id": order_id,
                    "owner": actor,
                    "title": title or "",
                    "amount": amount,
                    "status": "pending",
                    "refunded": 0,
                    "approved_by": None,
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
                state.orders[order_id] = order
                payload = dict(order)
            self._send(201, payload)
            return

        match = re.fullmatch(r"/api/orders/([A-Za-z0-9_.-]+)/approve", path)
        if match:
            order_id = match.group(1)
            with state.lock:
                order = state.orders.get(order_id)
                if order is None:
                    self._send(404, {"error": "order not found"})
                    return
                if state.safe and state.users[actor]["role"] != "admin":
                    self._send(403, {"error": "admin role required"})
                    return
                if order["status"] != "pending":
                    self._send(409, {"error": "order is not pending"})
                    return
                order["status"] = "approved"
                order["approved_by"] = actor
                payload = dict(order)
            self._send(200, payload)
            return

        match = re.fullmatch(r"/api/orders/([A-Za-z0-9_.-]+)/refund", path)
        if match:
            order_id = match.group(1)
            amount = body.get("amount")
            if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0 or amount > 1_000_000:
                self._send(400, {"error": "amount must be a positive integer"})
                return
            with state.lock:
                order = state.orders.get(order_id)
                if order is None:
                    self._send(404, {"error": "order not found"})
                    return
                if order["owner"] != actor and state.users[actor]["role"] != "admin":
                    self._send(403, {"error": "order ownership required"})
                    return
                if state.safe:
                    if order["status"] != "approved":
                        self._send(409, {"error": "order must be approved before refund"})
                        return
                    if amount > order["amount"] - order["refunded"]:
                        self._send(400, {"error": "refund exceeds remaining refundable amount"})
                        return
                # Deliberate flaws in vulnerable mode: refund while pending and over-refund.
                order["refunded"] += amount
                owner = order["owner"]
                state.users[owner]["balance"] += amount
                state.add_ledger_locked(owner, "refund", order_id, amount)
                payload = {
                    "order_id": order_id,
                    "refunded": amount,
                    "total_refunded": order["refunded"],
                    "balance": state.users[owner]["balance"],
                }
            self._send(200, payload)
            return

        match = re.fullmatch(r"/api/orders/([A-Za-z0-9_.-]+)/cancel", path)
        if match:
            order_id = match.group(1)
            with state.lock:
                order = state.orders.get(order_id)
                if order is None:
                    self._send(404, {"error": "order not found"})
                    return
                if order["owner"] != actor and state.users[actor]["role"] != "admin":
                    self._send(403, {"error": "order ownership required"})
                    return
                if state.safe and order["status"] != "pending":
                    self._send(409, {"error": "only pending orders can be cancelled"})
                    return
                # Deliberate flaw in vulnerable mode: cancellation is not state-guarded.
                order["status"] = "cancelled"
                payload = dict(order)
            self._send(200, payload)
            return

        if path == "/api/transfer":
            recipient = body.get("to")
            amount = body.get("amount")
            ref = body.get("ref", "transfer")
            if not isinstance(recipient, str) or not recipient:
                self._send(400, {"error": "to is required"})
                return
            if not isinstance(ref, str) or not ref or len(ref) > 128:
                self._send(400, {"error": "ref must be a non-empty string up to 128 chars"})
                return
            if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0 or amount > 1_000_000:
                self._send(400, {"error": "amount must be a positive integer"})
                return
            if recipient == actor:
                self._send(400, {"error": "cannot transfer to self"})
                return
            if state.safe:
                with state.lock:
                    if recipient not in state.users:
                        self._send(404, {"error": "recipient not found"})
                        return
                    if state.users[actor]["balance"] < amount:
                        self._send(409, {"error": "insufficient funds"})
                        return
                    state.users[actor]["balance"] -= amount
                    state.users[recipient]["balance"] += amount
                    state.add_ledger_locked(actor, "transfer", ref, -amount)
                    state.add_ledger_locked(recipient, "transfer_in", ref, amount)
                    payload = {
                        "from": actor,
                        "to": recipient,
                        "amount": amount,
                        "ref": ref,
                        "balance": state.users[actor]["balance"],
                    }
                self._send(200, payload)
                return
            # Deliberate TOCTOU race: balance is checked here, spent after the delay.
            with state.lock:
                if recipient not in state.users:
                    self._send(404, {"error": "recipient not found"})
                    return
                if state.users[actor]["balance"] < amount:
                    self._send(409, {"error": "insufficient funds"})
                    return
            time.sleep(state.delay)
            with state.lock:
                state.users[actor]["balance"] -= amount
                state.users[recipient]["balance"] += amount
                state.add_ledger_locked(actor, "transfer", ref, -amount)
                state.add_ledger_locked(recipient, "transfer_in", ref, amount)
                payload = {
                    "from": actor,
                    "to": recipient,
                    "amount": amount,
                    "ref": ref,
                    "balance": state.users[actor]["balance"],
                }
            self._send(200, payload)
            return

        self._send(404, {"error": "not found"})

    # ---- PATCH ---------------------------------------------------------
    def do_PATCH(self) -> None:  # noqa: N802
        state = self.server.state
        path = urllib.parse.urlsplit(self.path).path
        actor = self._auth()
        if actor is None:
            self._send(401, {"error": "authentication required"})
            return
        if path != "/api/me":
            self._send(404, {"error": "not found"})
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send(400, {"error": str(exc)})
            return
        with state.lock:
            user = state.users[actor]
            for field in ("display_name", "email"):
                if field in body:
                    if not isinstance(body[field], str):
                        self._send(400, {"error": f"{field} must be a string"})
                        return
                    user[field] = body[field]
            # Deliberate mass assignment in vulnerable mode; safe mode allowlists fields.
            if not state.safe and isinstance(body.get("role"), str) and body["role"]:
                user["role"] = body["role"]
            payload = state.public_user(actor)
        self._send(200, payload)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Intentional local business-logic lab (do not expose publicly).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5099)
    parser.add_argument("--safe", action="store_true", help="enable fixed controls instead of vulnerable behavior")
    parser.add_argument("--delay", type=float, default=0.18, help="race window seconds for default vulnerable mode (default 0.18)")
    parser.add_argument("--verbose", action="store_true", help="log requests to stderr")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.delay < 0 or args.delay > 5:
        raise SystemExit("--delay must be between 0 and 5 seconds")
    state = LabState(safe=args.safe, delay=args.delay, verbose=args.verbose)
    server = LabServer((args.host, args.port), state)
    port = server.server_address[1]
    print(f"business-logic lab listening on http://{args.host}:{port} mode={'safe' if args.safe else 'vulnerable'}", flush=True)
    try:
        server.serve_forever(poll_interval=0.05)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
