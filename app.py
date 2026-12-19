from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

@app.get("/verify")
def verify():
    return {"code": "svc-f4bf8d45c1"}

@app.get("/")
def root():
    return {"status": "ok"}

def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0

@app.post("/total")
async def total(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list):
        items = []

    total = 0.0
    for it in items:
        if not isinstance(it, dict):
            continue
        price = 0.0 if it.get("sku") == "straw" else num(it.get("price"))
        qty = num(it.get("qty"))
        total += price * qty

    if len(items) > 0:
        total += 5

    if total == int(total):
        total = int(total)
    return {"total": total}
