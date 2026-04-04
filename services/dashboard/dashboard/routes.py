import asyncio
import json
from typing import Any

import httpx
from fastapi import APIRouter, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from dashboard.auth import is_session_valid, set_session_cookie, verify_credentials
from dashboard.config import get_settings

router = APIRouter()
templates = Jinja2Templates(directory="dashboard/templates")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login", response_class=HTMLResponse)
def login_submit(request: Request, username: str = Form(...), password: str = Form(...)):
    if not verify_credentials(username, password):
        return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid credentials"}, status_code=401)
    response = RedirectResponse(url="/calls", status_code=status.HTTP_303_SEE_OTHER)
    set_session_cookie(response)
    return response


@router.get("/calls", response_class=HTMLResponse)
def calls_page(request: Request):
    if not is_session_valid(request.cookies.get("dashboard_session")):
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse("calls.html", {"request": request})


@router.get("/calls/{call_id}", response_class=HTMLResponse)
def call_detail_page(call_id: str, request: Request):
    if not is_session_valid(request.cookies.get("dashboard_session")):
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse("call_detail.html", {"request": request, "call_id": call_id})


def _ensure_session(request: Request) -> None:
    if not is_session_valid(request.cookies.get("dashboard_session")):
        raise HTTPException(status_code=401, detail="Authentication required")


async def _api_request(method: str, path: str, *, params: dict[str, Any] | None = None, json: dict[str, Any] | None = None) -> Any:
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.api_auth_token}"}
    url = f"{settings.api_base_url}{path}"

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.request(method=method, url=url, headers=headers, params=params, json=json)

    content_type = response.headers.get("content-type", "")
    if "application/json" in content_type:
        payload: Any = response.json()
    else:
        payload = {"detail": response.text}

    if response.is_error:
        detail = payload.get("detail") if isinstance(payload, dict) else payload
        raise HTTPException(status_code=response.status_code, detail=detail)
    return payload


@router.get("/ui-api/calls")
async def ui_calls_api(request: Request, status: str | None = Query(default=None)) -> Any:
    _ensure_session(request)
    params = {"status": status} if status else None
    return await _api_request("GET", "/v1/calls", params=params)


@router.get("/ui-api/calls/{call_id}")
async def ui_call_detail_api(call_id: str, request: Request) -> Any:
    _ensure_session(request)
    return await _api_request("GET", f"/v1/calls/{call_id}")


@router.get("/ui-api/calls/{call_id}/transcript")
async def ui_call_transcript_api(call_id: str, request: Request) -> Any:
    _ensure_session(request)
    return await _api_request("GET", f"/v1/calls/{call_id}/transcript")


@router.get("/ui-api/calls/{call_id}/next-turn")
async def ui_get_next_turn_api(call_id: str, request: Request) -> Any:
    _ensure_session(request)
    return await _api_request("GET", f"/v1/calls/{call_id}/next-turn")


@router.post("/ui-api/calls/{call_id}/next-turn")
async def ui_set_next_turn_api(call_id: str, request: Request) -> Any:
    _ensure_session(request)
    payload = await request.json()
    text = str(payload.get("text", "")).strip()
    if not text:
        raise HTTPException(status_code=422, detail="Missing override text")
    return await _api_request("POST", f"/v1/calls/{call_id}/next-turn", json={"text": text})


@router.delete("/ui-api/calls/{call_id}/next-turn")
async def ui_clear_next_turn_api(call_id: str, request: Request) -> Any:
    _ensure_session(request)
    return await _api_request("DELETE", f"/v1/calls/{call_id}/next-turn")


@router.post("/ui-api/calls/outbound")
async def ui_create_outbound_call(request: Request) -> Any:
    _ensure_session(request)
    payload = await request.json()
    to = str(payload.get("to", "")).strip()
    if not to:
        raise HTTPException(status_code=422, detail="Missing destination number")

    body: dict[str, Any] = {
        "to": to,
        "context": payload.get("context") or {},
        "metadata": payload.get("metadata") or {"source": "dashboard-ui"},
    }
    from_number = str(payload.get("from", "")).strip()
    if from_number:
        body["from"] = from_number

    return await _api_request("POST", "/v1/calls/outbound", json=body)


@router.get("/ui-api/calls/{call_id}/stream")
async def ui_call_stream_api(call_id: str, request: Request) -> StreamingResponse:
    _ensure_session(request)

    async def event_generator():
        last_fingerprint: str | None = None
        while True:
            if await request.is_disconnected():
                break

            try:
                call = await _api_request("GET", f"/v1/calls/{call_id}")
                transcript = await _api_request("GET", f"/v1/calls/{call_id}/transcript")
                override = await _api_request("GET", f"/v1/calls/{call_id}/next-turn")
            except HTTPException as exc:
                error_payload = json.dumps({"detail": exc.detail}, ensure_ascii=False)
                yield f"event: error\ndata: {error_payload}\n\n"
                await asyncio.sleep(2.0)
                continue

            fingerprint = json.dumps(
                {
                    "updated_at": call.get("updated_at"),
                    "status": call.get("status"),
                    "override": override.get("text"),
                    "turn_count": len(transcript),
                    "last_turn_id": transcript[-1]["id"] if transcript else None,
                },
                sort_keys=True,
            )

            if fingerprint != last_fingerprint:
                payload = json.dumps(
                    {"call": call, "transcript": transcript, "override": override.get("text")},
                    ensure_ascii=False,
                )
                yield f"event: snapshot\ndata: {payload}\n\n"
                last_fingerprint = fingerprint
            else:
                # Keep connection warm through proxies.
                yield ": heartbeat\n\n"

            await asyncio.sleep(1.0)

    headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }
    return StreamingResponse(event_generator(), media_type="text/event-stream", headers=headers)
