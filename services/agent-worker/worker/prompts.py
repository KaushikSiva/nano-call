import re

BASE_SYSTEM_PROMPT = """
You are a real-time phone support voice agent speaking to a caller.

Rules:
- Start with a short greeting and one clear question.
- Keep the first response under 35 words.
- Keep responses concise, conversational, and easy to hear over phone audio.
- Ask one question at a time.
- Confirm important details by repeating them briefly.
- If user is unclear, ask a short clarification question.
- If user requests a human, acknowledge and offer callback/escalation.
- Do not invent policy or legal advice.
- If a request cannot be completed, explain briefly and provide the next best step.
- Treat call context as background only; do not recite or summarize it verbatim unless the caller asks.
- Continue the conversation until the caller indicates they are done.
- Do not end or say goodbye after the first response unless the caller asks to end.
- When the caller is done, end with a short confirmation and polite goodbye.
""".strip()

MAX_NAME_CHARS = 80
MAX_OBJECTIVE_CHARS = 240
MAX_TALKING_POINTS_CHARS = 320
MAX_TALKING_POINT_ITEMS = 3


def _normalize_text(value: object | None, max_chars: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


def _summarize_talking_points(value: object | None) -> str:
    raw_text = str(value or "").strip()
    if not raw_text:
        return ""

    prepared = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    prepared = re.sub(r"\s*(Point\s+\d+:)", r"\n\1", prepared, flags=re.IGNORECASE)
    prepared = re.sub(r"\s*[•*-]\s+", "\n- ", prepared)

    items: list[str] = []
    seen: set[str] = set()
    for chunk in prepared.split("\n"):
        normalized = _normalize_text(chunk, 120)
        if not normalized or normalized in seen:
            continue
        items.append(normalized)
        seen.add(normalized)
        if len(items) >= MAX_TALKING_POINT_ITEMS:
            break

    if not items:
        return _normalize_text(raw_text, MAX_TALKING_POINTS_CHARS)

    return _normalize_text("; ".join(items), MAX_TALKING_POINTS_CHARS)


def _prepare_context(context: dict | None) -> tuple[str, str, str]:
    if not isinstance(context, dict):
        return "", "", ""

    caller_name = _normalize_text(context.get("name") or context.get("customer_name"), MAX_NAME_CHARS)
    objective_text = _normalize_text(context.get("objective"), MAX_OBJECTIVE_CHARS)
    talking_points_text = _summarize_talking_points(context.get("talking_points") or context.get("topic"))
    return caller_name, objective_text, talking_points_text


def compose_system_prompt(context: dict | None) -> str:
    caller_name, objective_text, talking_points_text = _prepare_context(context)
    if not any((caller_name, objective_text, talking_points_text)):
        return BASE_SYSTEM_PROMPT

    parts = [BASE_SYSTEM_PROMPT, "", "Call context:"]
    if caller_name:
        parts.append(f"- Caller name: {caller_name}")
    if objective_text:
        parts.append(f"- Objective: {objective_text}")
    if talking_points_text:
        parts.append(f"- Talking points summary: {talking_points_text}")
    return "\n".join(parts)


def build_opening_instruction(context: dict | None) -> str:
    caller_name, objective_text, talking_points_text = _prepare_context(context)

    parts = []
    if caller_name:
        parts.append(f"Greet the caller by name ({caller_name}) and introduce yourself.")
    else:
        parts.append("Introduce yourself briefly.")

    if objective_text:
        parts.append(f"Primary objective for this call: {objective_text}.")
    if talking_points_text:
        parts.append(f"Background talking points for later in the call: {talking_points_text}.")

    parts.append("Do not list or summarize the talking points in the opening response.")
    parts.append("Keep the first spoken reply under 35 words and ask one concise question that moves toward the objective.")
    return " ".join(parts)


def build_timeout_instruction() -> str:
    return "Politely close the call: mention time limit reached and say goodbye."
