import hmac
import json
import os
import threading
import urllib.request
from decimal import Decimal, ROUND_HALF_UP
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

API_KEY = os.environ.get("API_KEY", "key-9fe32c327194ccbabcb9")

REDIS_URL = (os.environ.get("KV_REST_API_URL")
             or os.environ.get("UPSTASH_REDIS_REST_URL"))
REDIS_TOKEN = (os.environ.get("KV_REST_API_TOKEN")
               or os.environ.get("UPSTASH_REDIS_REST_TOKEN"))

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])


# ---------- storage ----------
class MemoryStore:
    def __init__(self):
        self.lock = threading.Lock()
        self.orders = {}
        self.count = 0
        self.revenue = 0

    def create(self, order_id, total):
        """Returns (created, stored_total)."""
        with self.lock:
            if order_id in self.orders:
                return False, self.orders[order_id]
            self.orders[order_id] = total
            self.count += 1
            self.revenue += total
            return True, total

    def summary(self):
        with self.lock:
            return self.count, self.revenue


class RedisStore:
    PREFIX = "desk:svc-f4bf8d45c1:"

    def _cmd(self, *args):
        req = urllib.request.Request(
            REDIS_URL, data=json.dumps(list(args)).encode(),
            headers={"Authorization": f"Bearer {REDIS_TOKEN}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read())["result"]

    def _pipe(self, cmds):
        req = urllib.request.Request(
            REDIS_URL.rstrip("/") + "/pipeline",
            data=json.dumps(cmds).encode(),
            headers={"Authorization": f"Bearer {REDIS_TOKEN}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return [x.get("result") for x in json.loads(r.read())]

    def create(self, order_id, total):
        key = self.PREFIX + "order:" + order_id
        ok = self._cmd("SET", key, json.dumps(total), "NX")
        if ok == "OK":
            self._pipe([["INCR", self.PREFIX + "count"],
                        ["INCRBYFLOAT", self.PREFIX + "revenue", str(total)]])
            return True, total
        return False, json.loads(self._cmd("GET", key))

    def summary(self):
        c, r = self._pipe([["GET", self.PREFIX + "count"],
                           ["GET", self.PREFIX + "revenue"]])
        return int(c or 0), float(r or 0)


store = RedisStore() if (REDIS_URL and REDIS_TOKEN) else MemoryStore()


# ---------- helpers ----------
def bad(msg):
    return JSONResponse({"error": msg}, status_code=400)


def unauthorized():
    return JSONResponse({"error": "unauthorized"}, status_code=401)


def authed(request):
    key = request.headers.get("x-api-key", "")
    return hmac.compare_digest(key.encode(), API_KEY.encode())


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def tidy(n):
    if isinstance(n, float) and n == int(n):
        return int(n)
    return n


def compute_total(items, coupon=None):
    """Returns (total, error_message)."""
    if not isinstance(items, list):
        return None, "items must be a list"
    subtotal = 0
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            return None, f"item {i} must be an object"
        qty = it.get("qty")
        if not is_number(qty) or qty != int(qty) or qty < 1:
            return None, f"item {i}: qty must be a whole number >= 1"
        price = it.get("price")
        if price is None and it.get("sku") == "straw":
            price = 0
        if not is_number(price) or price < 0:
            return None, f"item {i}: price must be a number >= 0"
        if it.get("sku") == "straw":
            price = 0
        subtotal += price * int(qty)

    if len(items) == 0:
        return 0, None

    if isinstance(coupon, str) and coupon == "ROE76":
        discounted = Decimal(str(subtotal)) * Decimal("0.9")
        subtotal = int(discounted.quantize(Decimal(1), rounding=ROUND_HALF_UP))

    return tidy(subtotal + 5), None

async def read_json(request):
    try:
        return await request.json(), None
    except Exception:
        return None, "body must be valid JSON"


# ---------- routes ----------
@app.get("/verify")
def verify():
    return {"code": "svc-f4bf8d45c1"}


@app.get("/")
def root():
    return {"status": "ok"}


@app.post("/total")
async def total_route(request: Request):
    if not authed(request):
        return unauthorized()
    total, err = compute_total(body["items"], body.get("coupon"))
    if err:
        return bad(err)
    if not isinstance(body, dict) or "items" not in body:
        return bad("items is required")
    total, err = compute_total(body["items"], body.get("coupon"))
    if err:
        return bad(err)
    return {"total": total}


@app.post("/orders")
async def create_order(request: Request):
    if not authed(request):
        return unauthorized()
    body, err = await read_json(request)
    if err:
        return bad(err)
    if not isinstance(body, dict):
        return bad("body must be an object")

    order_id = body.get("order_id")
    if isinstance(order_id, bool) or not isinstance(order_id, (str, int)) \
            or str(order_id) == "":
        return bad("order_id is required")
    order_id = str(order_id)

    if "items" not in body:
        return bad("items is required")
    total, err = compute_total(body["items"])
    if err:
        return bad(err)

    created, stored_total = store.create(order_id, total)
    return JSONResponse({"order_id": order_id, "total": stored_total},
                        status_code=201 if created else 200)


@app.get("/orders/summary")
def orders_summary(request: Request):
    if not authed(request):
        return unauthorized()
    count, revenue = store.summary()
    return {"count": count, "revenue": tidy(revenue)}
