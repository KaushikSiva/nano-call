import httpx

from worker.config import get_settings

_CLIENT: httpx.AsyncClient | None = None


def _client() -> httpx.AsyncClient:
    global _CLIENT
    if _CLIENT is None or _CLIENT.is_closed:
        _CLIENT = httpx.AsyncClient(timeout=10.0)
    return _CLIENT


async def push_call_status(call_id: str, status: str, provider_sid: str | None = None) -> None:
    settings = get_settings()
    payload = {
        "call_id": call_id,
        "status": status,
    }
    if provider_sid:
        payload["provider_sid"] = provider_sid

    headers = {"Authorization": f"Bearer {settings.api_auth_token}"}
    await _client().post(f"{settings.api_base_url}/v1/webhooks/internal/call-status", json=payload, headers=headers)


async def push_transcript_turn(call_id: str, speaker: str, text: str, start_ms: int, end_ms: int, confidence: float = 1.0) -> None:
    settings = get_settings()
    payload = {
        "call_id": call_id,
        "speaker": speaker,
        "text": text,
        "start_ms": start_ms,
        "end_ms": end_ms,
        "confidence": confidence,
    }
    headers = {"Authorization": f"Bearer {settings.api_auth_token}"}
    await _client().post(f"{settings.api_base_url}/v1/webhooks/internal/transcript", json=payload, headers=headers)


async def consume_next_turn_override(call_id: str) -> str | None:
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.api_auth_token}"}
    response = await _client().post(
        f"{settings.api_base_url}/v1/calls/{call_id}/next-turn/consume",
        headers=headers,
        timeout=5.0,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    payload = response.json()
    text = payload.get("text")
    if isinstance(text, str) and text.strip():
        return text.strip()
    return None
