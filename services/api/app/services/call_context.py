import re
from typing import Any, Mapping

MAX_NAME_CHARS = 80
MAX_OBJECTIVE_CHARS = 240
MAX_TALKING_POINTS_CHARS = 480
MAX_TALKING_POINT_ITEMS = 3


def _normalize_text(value: Any, max_chars: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


def _summarize_talking_points(value: Any) -> str:
    raw_text = str(value or "").strip()
    if not raw_text:
        return ""

    prepared = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    prepared = re.sub(r"\s*(Point\s+\d+:)", r"\n\1", prepared, flags=re.IGNORECASE)
    prepared = re.sub(r"\s*[•*-]\s+", "\n- ", prepared)

    items: list[str] = []
    seen: set[str] = set()
    for chunk in prepared.split("\n"):
        normalized = _normalize_text(chunk, 160)
        if not normalized or normalized in seen:
            continue
        items.append(normalized)
        seen.add(normalized)
        if len(items) >= MAX_TALKING_POINT_ITEMS:
            break

    if not items:
        return _normalize_text(raw_text, MAX_TALKING_POINTS_CHARS)

    return _normalize_text("; ".join(items), MAX_TALKING_POINTS_CHARS)


def build_agent_context(context: Mapping[str, Any] | None) -> dict[str, str]:
    if not isinstance(context, Mapping):
        return {}

    normalized: dict[str, str] = {}

    caller_name = context.get("customer_name") or context.get("name")
    objective = context.get("objective")
    talking_points = context.get("talking_points") or context.get("topic")

    caller_name_text = _normalize_text(caller_name, MAX_NAME_CHARS)
    objective_text = _normalize_text(objective, MAX_OBJECTIVE_CHARS)
    talking_points_text = _summarize_talking_points(talking_points)

    if caller_name_text:
        normalized["customer_name"] = caller_name_text
    if objective_text:
        normalized["objective"] = objective_text
    if talking_points_text:
        normalized["talking_points"] = talking_points_text

    return normalized
