from __future__ import annotations

import json
from typing import Iterable

# Frame types after which the center closes the stream; ``close`` is the
# SDK runner's last event, the others are the center's own terminal frames.
TERMINAL_TYPES = frozenset({"complete", "error", "cancelled"})
STREAM_END_TYPES = frozenset({"close"})
# The center injects these before relaying the Host Agent's SDK events.
CENTER_FRAME_TYPES = frozenset({"start", "psop_update", "resolution"})


def iter_frames(lines: Iterable[str]) -> Iterable[dict]:
    """Yield parsed ``data:`` frames, skipping comment heartbeats.

    Frames are ``data: <json>\\n\\n`` only (no ``event:`` / ``id:`` lines); a
    non-JSON payload is surfaced as ``{"type": "<raw>"}`` so it still fails an
    assertion on frame types instead of being dropped.
    """
    for line in lines:
        if not line or line.startswith(":"):
            continue
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        try:
            yield json.loads(payload)
        except ValueError:
            yield {"type": payload}


def read_stream(response, *, max_frames: int = 5000) -> list[dict]:
    """Collect every frame of an SSE response until the stream ends.

    Returns the frame list; the HTTP status is available on ``response``.
    """
    frames: list[dict] = []
    for frame in iter_frames(response.iter_lines()):
        frames.append(frame)
        if frame.get("type") in STREAM_END_TYPES:
            break
        if len(frames) >= max_frames:  # pragma: no cover - runaway-stream guard
            raise AssertionError(f"SSE stream exceeded {max_frames} frames without closing")
    return frames


def types(frames: list[dict]) -> list[str]:
    return [str(f.get("type")) for f in frames]


def of_type(frames: list[dict], *frame_types: str) -> list[dict]:
    return [f for f in frames if f.get("type") in frame_types]


def first_of_type(frames: list[dict], frame_type: str) -> dict:
    for frame in frames:
        if frame.get("type") == frame_type:
            return frame
    raise AssertionError(f"no {frame_type!r} frame in {types(frames)}")


def assert_order(frames: list[dict], *frame_types: str) -> None:
    """Assert the frame types appear in the given relative order (others may interleave)."""
    seen = types(frames)
    positions = []
    cursor = 0
    for frame_type in frame_types:
        try:
            cursor = seen.index(frame_type, cursor) + 1
        except ValueError:
            raise AssertionError(f"{frame_type!r} not found after position {cursor} in {seen}") from None
        positions.append(cursor)
    return positions


def index_of(frames: list[dict], frame_type: str, *, key: str | None = None, value=None) -> int:
    for i, frame in enumerate(frames):
        if frame.get("type") != frame_type:
            continue
        if key is None or frame.get("data", {}).get(key) == value:
            return i
    raise AssertionError(f"no {frame_type!r} frame{f' with data.{key}={value!r}' if key else ''} in {types(frames)}")


def sdk_frames(frames: list[dict]) -> list[dict]:
    """The Host Agent's SDK events: center-generated frames removed."""
    return [f for f in frames if f.get("type") not in CENTER_FRAME_TYPES]
