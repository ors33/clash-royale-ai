from __future__ import annotations

import hmac
from typing import Any

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .config import BRIDGE_TOKEN, ROOT
from .decision import DecisionEngine
from .vision import VisionEngine, decode_image, register_template

app = FastAPI(title="Clash Royale Agent", version="0.1.0")
vision = VisionEngine()
engine = DecisionEngine()


async def require_api_token(authorization: str | None = Header(default=None)) -> None:
    expected = f"Bearer {BRIDGE_TOKEN}"
    if BRIDGE_TOKEN == "change-me-to-a-long-random-secret" or not hmac.compare_digest(authorization or "", expected):
        raise HTTPException(status_code=401, detail="Missing or invalid API token. Use BRIDGE_TOKEN from .env.")


class ManualState(BaseModel):
    hand_cards: list[Any] = Field(default_factory=list)
    enemy_units: list[dict[str, Any]] = Field(default_factory=list)
    elixir: float | None = Field(default=None, ge=0, le=10)


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return FileResponse(ROOT / "src" / "clash_agent" / "web" / "index.html")


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "service": "clash-royale-agent", "version": "0.1.0"}


@app.post("/api/analyze")
async def analyze(file: UploadFile = File(...), _auth: None = Depends(require_api_token)) -> JSONResponse:
    raw = await file.read()
    try:
        image = decode_image(raw)
        state = vision.analyze(image)
        decision = engine.decide(state)
        return JSONResponse({"state": state, "decision": decision})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/decide")
async def manual_decide(state: ManualState, _auth: None = Depends(require_api_token)) -> dict[str, Any]:
    return engine.decide(state.model_dump())


@app.post("/api/templates")
async def add_template(
    file: UploadFile = File(...),
    kind: str = Form(...),
    label: str = Form(...),
    x: float = Form(...),
    y: float = Form(...),
    w: float = Form(...),
    h: float = Form(...),
    _auth: None = Depends(require_api_token),
) -> dict[str, Any]:
    if min(x, y, w, h) < 0 or x + w > 1 or y + h > 1 or w == 0 or h == 0:
        raise HTTPException(status_code=400, detail="La boîte doit être normalisée entre 0 et 1.")
    try:
        path = register_template(await file.read(), kind, label, {"x": x, "y": y, "w": w, "h": h})
        return {"ok": True, "kind": kind, "label": path.stem, "stored_as": str(path.relative_to(ROOT))}
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.websocket("/ws/bridge")
async def bridge_socket(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token", "")
    if BRIDGE_TOKEN == "change-me-to-a-long-random-secret" or not hmac.compare_digest(token, BRIDGE_TOKEN):
        await websocket.close(code=1008, reason="Set a private BRIDGE_TOKEN in .env")
        return
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_bytes()
            try:
                image = decode_image(raw)
                state = vision.analyze(image)
                decision = engine.decide(state)
                await websocket.send_json({"type": "analysis", "state": state, "decision": decision})
            except Exception as exc:
                await websocket.send_json({"type": "error", "detail": str(exc)})
    except WebSocketDisconnect:
        return
