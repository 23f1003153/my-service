from fastapi import FastAPI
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
