import hmac
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

API_KEY = os.environ.get("API_KEY", "key-9fe32c327194ccbabcb9")

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

@app.get("/verify")
def verify():
    return {"code": "svc-f4bf8d45c1"}

@app.get("/")
def root():
    return {"status": "ok"}

def bad(msg):
    return JSONResponse({"error": msg}, status_code=400)

def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)

@app.post("/total")
async def total(request: Request):
    key = request.headers.get("x-api-key", "")
    if not hmac.compare_digest(key.encode(), API_KEY.encode()):
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    try:
        body = await request.json()
    except Exception:
        return bad("body must be valid JSON")

    if not isinstance(body, dict) or "items" not in body:
        return bad("items is required")
    items = body["items"]
    if not isinstance(items, list):
        return bad("items must be a list")

    total = 0
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            return bad(f"item {i} must be an object")

        qty = it.get("qty")
        if not is_number(qty) or qty != int(qty) or qty < 1:
            return bad(f"item {i}: qty must be a whole number >= 1")

        price = it.get("price")
        if price is None and it.get("sku") == "straw":
            price = 0
        if not is_number(price) or price < 0:
            return bad(f"item {i}: price must be a number >= 0")

        if it.get("sku") == "straw":
            price = 0
        total += price * int(qty)

    if len(items) > 0:
        total += 5

    if isinstance(total, float) and total == int(total):
        total = int(total)
    return {"total": total}
