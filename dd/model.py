"""Data model for Deadline Doctor.

Every structure here is plain data (dataclasses) so it can be serialized to
JSON and asserted on in tests without pulling in the rest of the tool.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

KernelKey = tuple[int, int]  # (pid, tid)


@dataclass
class TraceHeader:
    file_name: str = ""
    cycles_per_sec: int = 0
    cpu_num: int = 1
    sysname: str = ""
    release: str = ""
    machine: str = ""
    tracelogger_args: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Event:
    """One kernel trace event."""

    index: int
    time_us: float
    cpu: int
    cls: str
    event: str
    params: dict[str, str] = field(default_factory=dict)
    raw: list[str] = field(default_factory=list)

    # -- typed accessors -------------------------------------------------
    def int_param(self, name: str) -> int | None:
        value = self.params.get(name)
        if value is None:
            return None
        try:
            return int(value, 0)
        except ValueError:
            return None

    @property
    def pid(self) -> int | None:
        return self.int_param("pid")

    @property
    def tid(self) -> int | None:
        return self.int_param("tid")

    @property
    def key(self) -> KernelKey | None:
        pid, tid = self.pid, self.tid
        if pid is None or tid is None:
            return None
        return (pid, tid)

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "time_us": round(self.time_us, 3),
            "cpu": self.cpu,
            "class": self.cls,
            "event": self.event,
            "params": self.params,
        }


@dataclass
class Interval:
    """A thread state interval reconstructed from trace events."""

    key: KernelKey
    thread: str
    state: str  # RUN | RDY | BLK | STOP | DEAD
    reason: str | None
    start_us: float
    end_us: float
    priority: int = 0
    cpu: int = 0

    @property
    def duration_us(self) -> float:
        return max(0.0, self.end_us - self.start_us)

    def to_dict(self) -> dict[str, Any]:
        return {
            "thread": self.thread,
            "state": self.state,
            "reason": self.reason,
            "start_us": round(self.start_us, 3),
            "end_us": round(self.end_us, 3),
            "priority": self.priority,
            "cpu": self.cpu,
        }


@dataclass
class Job:
    """One activation of a periodic/real-time thread, delimited by markers."""

    thread: str
    name: str
    release_us: float
    end_us: float
    start_us: float | None
    response_us: float
    ready_latency_us: float
    exec_us: float
    blocked_us: dict[str, float]
    preempted_us: float
    deadline_us: float | None = None
    missed: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key, value in list(data.items()):
            if isinstance(value, float):
                data[key] = round(value, 3)
        data["blocked_us"] = {k: round(v, 3) for k, v in self.blocked_us.items()}
        return data


@dataclass
class InversionEpisode:
    """A blocked high-priority thread was delayed by medium-priority work."""

    victim: str
    victim_priority: int
    holder: str | None
    holder_priority: int | None
    start_us: float
    end_us: float
    blocked_us: float
    interferers_us: dict[str, float] = field(default_factory=dict)
    classification: str = "inversion"  # inversion | prevented-by-pi | unknown-holder

    @property
    def interference_us(self) -> float:
        return sum(self.interferers_us.values())

    @property
    def top_interferer(self) -> str | None:
        if not self.interferers_us:
            return None
        return max(self.interferers_us.items(), key=lambda item: item[1])[0]

    def to_dict(self) -> dict[str, Any]:
        return {
            "victim": self.victim,
            "victim_priority": self.victim_priority,
            "holder": self.holder,
            "holder_priority": self.holder_priority,
            "start_us": round(self.start_us, 3),
            "end_us": round(self.end_us, 3),
            "blocked_us": round(self.blocked_us, 3),
            "interference_us": round(self.interference_us, 3),
            "interferers_us": {k: round(v, 3) for k, v in self.interferers_us.items()},
            "classification": self.classification,
        }


@dataclass
class ReadyWait:
    """A thread was runnable but received no CPU for a measurable window."""

    thread: str
    start_us: float
    end_us: float
    priority: int = 0

    @property
    def duration_us(self) -> float:
        return max(0.0, self.end_us - self.start_us)

    def to_dict(self) -> dict[str, Any]:
        return {
            "thread": self.thread,
            "start_us": round(self.start_us, 3),
            "end_us": round(self.end_us, 3),
            "duration_us": round(self.duration_us, 3),
            "priority": self.priority,
        }


@dataclass
class Recommendation:
    severity: str  # high | medium | low
    title: str
    detail: str
    action: str
    projected_gain_us: float | None = None
    projected_response_us: float | None = None
    confidence: str = "medium"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key in ("projected_gain_us", "projected_response_us"):
            if data[key] is not None:
                data[key] = round(data[key], 3)
        return data


@dataclass
class Analysis:
    trace_path: str
    header: TraceHeader
    duration_us: float
    threads: list[str]
    jobs: list[Job]
    inversions: list[InversionEpisode]
    recommendations: list[Recommendation]
    warnings: list[str] = field(default_factory=list)
    intervals: list[Interval] = field(default_factory=list)
    ready_waits: list[ReadyWait] = field(default_factory=list)

    @property
    def misses(self) -> list[Job]:
        return [job for job in self.jobs if job.missed]

    @property
    def worst_response_us(self) -> float:
        return max((job.response_us for job in self.jobs), default=0.0)

    @property
    def inversion_us(self) -> float:
        return sum(ep.interference_us for ep in self.inversions if ep.classification == "inversion")

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace": self.trace_path,
            "header": self.header.to_dict(),
            "duration_us": round(self.duration_us, 3),
            "threads": self.threads,
            "summary": {
                "jobs": len(self.jobs),
                "deadline_misses": len(self.misses),
                "worst_response_us": round(self.worst_response_us, 3),
                "inversion_us": round(self.inversion_us, 3),
            },
            "jobs": [job.to_dict() for job in self.jobs],
            "inversions": [ep.to_dict() for ep in self.inversions],
            "ready_waits": [wait.to_dict() for wait in self.ready_waits],
            "recommendations": [rec.to_dict() for rec in self.recommendations],
            "warnings": self.warnings,
        }
