import asyncio
import inspect
import json
import logging
import time
from functools import lru_cache
from typing import Any

from pythonjsonlogger import jsonlogger

from worker.config import get_settings
from worker.prompts import build_opening_instruction, build_timeout_instruction, compose_system_prompt
from worker.transcript_client import consume_next_turn_override, push_call_status, push_transcript_turn

logger = logging.getLogger("agent-worker")
handler = logging.StreamHandler()
handler.setFormatter(jsonlogger.JsonFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
logger.handlers = [handler]
logger.setLevel(logging.INFO)
settings = get_settings()

try:
    from livekit import rtc
    from livekit.agents import Agent, AgentSession, JobContext, WorkerOptions, cli
    from livekit.agents.tts.stream_adapter import StreamAdapter
    from livekit.plugins import elevenlabs, openai, silero
except Exception as exc:
    logger.exception("Failed importing livekit agent packages: %s", exc)
    raise


def _preview_text(value: object, limit: int = 160) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _serialized_size(value: object) -> int:
    try:
        return len(json.dumps(value, ensure_ascii=False))
    except Exception:
        return len(str(value))


def _install_elevenlabs_debug_logging() -> None:
    try:
        from livekit.plugins.elevenlabs import tts as elevenlabs_tts_module
    except Exception:
        logger.exception("Failed loading ElevenLabs internals for debug instrumentation")
        return

    connection_cls = getattr(elevenlabs_tts_module, "_Connection", None)
    if connection_cls is None or getattr(connection_cls, "_voicecall_debug_installed", False):
        return

    original_register_stream = connection_cls.register_stream
    original_send_content = connection_cls.send_content
    original_aclose = connection_cls.aclose

    def register_stream_with_debug(self, stream, emitter, done_fut) -> None:  # type: ignore[no-untyped-def]
        original_register_stream(self, stream, emitter, done_fut)

        debug_contexts = getattr(self, "_voicecall_debug_contexts", None)
        if debug_contexts is None:
            debug_contexts = {}
            setattr(self, "_voicecall_debug_contexts", debug_contexts)

        context_id = getattr(stream, "_context_id", "")
        debug_contexts[context_id] = {
            "opened_at": time.monotonic(),
            "send_count": 0,
            "flush_count": 0,
            "text_chars": 0,
            "max_chunk_chars": 0,
            "first_preview": "",
            "timeout_seconds": getattr(getattr(stream, "_conn_options", None), "timeout", None),
        }

    def send_content_with_debug(self, content) -> None:  # type: ignore[no-untyped-def]
        debug_contexts = getattr(self, "_voicecall_debug_contexts", None)
        if debug_contexts is None:
            debug_contexts = {}
            setattr(self, "_voicecall_debug_contexts", debug_contexts)

        context_id = getattr(content, "context_id", "")
        stats = debug_contexts.setdefault(
            context_id,
            {
                "opened_at": time.monotonic(),
                "send_count": 0,
                "flush_count": 0,
                "text_chars": 0,
                "max_chunk_chars": 0,
                "first_preview": "",
                "timeout_seconds": None,
            },
        )

        text = str(getattr(content, "text", "") or "")
        text_len = len(text)
        stats["send_count"] += 1
        stats["text_chars"] += text_len
        stats["max_chunk_chars"] = max(int(stats["max_chunk_chars"]), text_len)
        if bool(getattr(content, "flush", False)):
            stats["flush_count"] += 1
        if text.strip() and not stats["first_preview"]:
            stats["first_preview"] = _preview_text(text)

        original_send_content(self, content)

    async def aclose_with_debug(self) -> None:  # type: ignore[no-untyped-def]
        ws = getattr(self, "_ws", None)
        debug_contexts = getattr(self, "_voicecall_debug_contexts", {}) or {}
        close_code = getattr(ws, "close_code", None)
        ws_closed = bool(getattr(ws, "closed", False)) if ws is not None else None
        try:
            ws_exception = ws.exception() if ws is not None else None
        except Exception as exc:
            ws_exception = f"<exception-read-failed {exc!r}>"

        context_stats: list[dict[str, Any]] = []
        now = time.monotonic()
        for context_id, stats in debug_contexts.items():
            opened_at = stats.get("opened_at")
            age_ms = int((now - opened_at) * 1000) if isinstance(opened_at, (int, float)) else None
            context_stats.append(
                {
                    "context_id": context_id,
                    "age_ms": age_ms,
                    "send_count": stats.get("send_count"),
                    "flush_count": stats.get("flush_count"),
                    "text_chars": stats.get("text_chars"),
                    "max_chunk_chars": stats.get("max_chunk_chars"),
                    "timeout_seconds": stats.get("timeout_seconds"),
                    "first_preview": stats.get("first_preview"),
                }
            )

        active_contexts = sorted(getattr(self, "_active_contexts", set()))
        should_log = bool(active_contexts) or bool(ws_exception) or close_code not in (None, 1000)
        if should_log:
            logger.warning(
                "ElevenLabs websocket closing close_code=%s closed=%s exception=%r active_contexts=%s context_stats=%s",
                close_code,
                ws_closed,
                ws_exception,
                active_contexts,
                context_stats,
            )

        await original_aclose(self)

    connection_cls.register_stream = register_stream_with_debug
    connection_cls.send_content = send_content_with_debug
    connection_cls.aclose = aclose_with_debug
    setattr(connection_cls, "_voicecall_debug_installed", True)
    logger.info("Installed ElevenLabs websocket debug instrumentation")


def build_tts() -> object:
    provider = settings.tts_provider.strip().lower()

    if provider == "elevenlabs":
        if not settings.elevenlabs_api_key or not settings.elevenlabs_voice_id:
            raise ValueError("ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID are required when TTS_PROVIDER=elevenlabs")
        _install_elevenlabs_debug_logging()
        logger.info(
            "Configuring TTS provider=%s voice_id=%s model=%s",
            provider,
            settings.elevenlabs_voice_id,
            settings.elevenlabs_tts_model,
        )
        return elevenlabs.TTS(
            api_key=settings.elevenlabs_api_key,
            voice_id=settings.elevenlabs_voice_id,
            model=settings.elevenlabs_tts_model,
        )

    logger.info(
        "Configuring TTS provider=openai voice=%s model=%s speed=%s",
        settings.openai_tts_voice,
        settings.openai_tts_model,
        settings.openai_tts_speed,
    )
    return StreamAdapter(
        tts=openai.TTS(
            api_key=settings.openai_api_key,
            model=settings.openai_tts_model,
            voice=settings.openai_tts_voice,
            speed=settings.openai_tts_speed,
        ),
        text_pacing=settings.openai_tts_text_pacing,
    )


def build_local_whisper_stt() -> object:
    params = inspect.signature(openai.STT).parameters
    kwargs: dict[str, object] = {}

    if "model" in params:
        kwargs["model"] = settings.whisper_model
    if "api_key" in params:
        kwargs["api_key"] = settings.whisper_api_key
    if settings.whisper_base_url and "base_url" in params:
        kwargs["base_url"] = settings.whisper_base_url
    elif settings.whisper_base_url and "client_options" in params:
        kwargs["client_options"] = {"base_url": settings.whisper_base_url}
    else:
        logger.warning("openai.STT does not expose base_url/client_options; local whisper endpoint may be ignored")

    logger.info("Configuring STT for local Whisper endpoint=%s model=%s", settings.whisper_base_url, settings.whisper_model)
    return openai.STT(**kwargs)


@lru_cache(maxsize=1)
def get_vad() -> object:
    logger.info("Loading Silero VAD model")
    return silero.VAD.load()


async def entrypoint(ctx: JobContext) -> None:
    await ctx.connect()
    participant = await ctx.wait_for_participant()
    attrs = participant.attributes or {}
    metadata_blob = getattr(participant, "metadata", "") or "{}"
    call_id = str(attrs.get("call_id", "") or "")
    context_blob = attrs.get("context_json", "{}")
    try:
        metadata_dict = json.loads(metadata_blob) if isinstance(metadata_blob, str) else metadata_blob
    except Exception:
        metadata_dict = {}
    if isinstance(metadata_dict, dict):
        if not call_id:
            call_id = str(metadata_dict.get("call_id", "") or "")
        if context_blob in (None, "", "{}"):
            context_blob = metadata_dict.get("context_json", {})
    try:
        context = json.loads(context_blob) if isinstance(context_blob, str) else context_blob
    except Exception:
        context = {}

    logger.info("Starting agent for room=%s participant=%s call_id=%s", ctx.room.name, participant.identity, call_id)

    system_prompt = compose_system_prompt(context)
    opening_instruction = build_opening_instruction(context)
    logger.info(
        "Prompt metrics room=%s call_id=%s context_chars=%s system_prompt_chars=%s opening_instruction_chars=%s context_preview=%s",
        ctx.room.name,
        call_id,
        _serialized_size(context),
        len(system_prompt),
        len(opening_instruction),
        _preview_text(context, limit=220),
    )

    agent = Agent(instructions=system_prompt)

    session = AgentSession(
        stt=build_local_whisper_stt(),
        vad=get_vad(),
        llm=openai.LLM(model=settings.openai_model, api_key=settings.openai_api_key),
        tts=build_tts(),
        allow_interruptions=True,
    )

    start_time = time.monotonic()
    disconnect_event = asyncio.Event()
    disconnect_reason: str | None = None

    transcript_sink = settings.transcript_sink.strip().lower()

    async def _emit_status(status: str) -> None:
        if not call_id:
            return
        try:
            await push_call_status(call_id=call_id, status=status)
        except Exception:
            logger.exception("Failed to push call status room=%s call_id=%s status=%s", ctx.room.name, call_id, status)

    async def _emit_turn(speaker: str, text: str, confidence: float = 1.0) -> None:
        text = text.strip()
        if not text:
            return
        now_ms = int(time.time() * 1000)
        start_ms = now_ms
        end_ms = now_ms

        if transcript_sink in {"log", "both"} and text:
            logger.info(
                "Transcript turn room=%s call_id=%s speaker=%s start_ms=%s end_ms=%s text=%s",
                ctx.room.name,
                call_id,
                speaker,
                start_ms,
                end_ms,
                text,
            )

        if transcript_sink in {"http", "both"} and call_id:
            try:
                await push_transcript_turn(
                    call_id=call_id,
                    speaker=speaker,
                    text=text,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    confidence=confidence,
                )
            except Exception:
                logger.exception("Failed to push transcript turn call_id=%s", call_id)

    @session.on("user_input_transcribed")
    def on_user_input_transcribed(event) -> None:  # type: ignore[no-untyped-def]
        # User events include interim fragments; persist only final turns.
        if not bool(getattr(event, "is_final", False)):
            return
        text = str(getattr(event, "transcript", "") or "")
        asyncio.create_task(_emit_turn("user", text))
        if call_id:
            asyncio.create_task(_apply_owner_override(call_id))

    @session.on("conversation_item_added")
    def on_conversation_item_added(event) -> None:  # type: ignore[no-untyped-def]
        item = getattr(event, "item", None)
        if not item:
            return
        role = str(getattr(item, "role", "") or "").lower()
        if role != "assistant":
            return
        text = str(getattr(item, "text_content", "") or "")
        logger.info(
            "Assistant turn metrics room=%s call_id=%s chars=%s preview=%s",
            ctx.room.name,
            call_id,
            len(text),
            _preview_text(text),
        )
        asyncio.create_task(_emit_turn("assistant", text))

    @ctx.room.on("participant_disconnected")
    def on_participant_disconnected(disconnected_participant) -> None:  # type: ignore[no-untyped-def]
        nonlocal disconnect_reason

        if getattr(disconnected_participant, "identity", None) != participant.identity:
            return

        try:
            disconnect_reason = rtc.DisconnectReason.Name(
                getattr(disconnected_participant, "disconnect_reason", 0) or rtc.DisconnectReason.UNKNOWN_REASON
            )
        except Exception:
            disconnect_reason = str(getattr(disconnected_participant, "disconnect_reason", "unknown"))

        logger.info(
            "Linked participant disconnected room=%s call_id=%s participant=%s reason=%s",
            ctx.room.name,
            call_id,
            participant.identity,
            disconnect_reason,
        )
        disconnect_event.set()

    async def _apply_owner_override(target_call_id: str) -> None:
        try:
            owner_text = await consume_next_turn_override(target_call_id)
        except Exception:
            logger.exception("Failed checking next-turn override call_id=%s", target_call_id)
            return

        if not owner_text:
            return

        logger.info(
            "Applying next-turn override room=%s call_id=%s text=%s",
            ctx.room.name,
            target_call_id,
            owner_text,
        )
        try:
            await session.interrupt(force=True)
        except Exception:
            logger.exception("Failed interrupting session for next-turn override call_id=%s", target_call_id)

        # Clear the committed user turn so this turn doesn't also trigger an LLM reply.
        session.clear_user_turn()
        handle = session.say(owner_text, add_to_chat_ctx=True)
        asyncio.create_task(handle.wait_for_playout())

    await session.start(room=ctx.room, agent=agent)
    await _emit_status("in_progress")
    await session.generate_reply(instructions=opening_instruction)

    while time.monotonic() - start_time < settings.max_call_duration_seconds and not disconnect_event.is_set():
        await asyncio.sleep(1)

    if disconnect_event.is_set():
        await _emit_status("completed")
        ctx.shutdown(reason=disconnect_reason or "participant_disconnected")
        return

    await session.generate_reply(instructions=build_timeout_instruction())
    await session.generate_reply(instructions=settings.agent_fallback_text)
    await _emit_status("completed")
    ctx.shutdown(reason="max_duration_reached")


def run_agent_worker() -> None:
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            ws_url=settings.livekit_url,
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret,
            agent_name="phone-ai-agent",
        )
    )


if __name__ == "__main__":
    run_agent_worker()
