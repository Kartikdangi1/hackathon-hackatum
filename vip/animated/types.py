"""Plain data types shared by the renderer and the service (no heavy imports)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ClipStats:
    frames: int = 0
    rendered: int = 0
    step: int = 1
    audio_motion_s: float = 0.0
    first_frame_s: float = 0.0
    total_s: float = 0.0
    ms_per_rendered: float = 0.0
    ms_per_frame_out: float = 0.0
    parts: dict = field(default_factory=dict)
