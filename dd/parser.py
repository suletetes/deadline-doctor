"""Parser for QNX ``traceprinter`` text output.

The traceprinter stream looks like::

    TRACEPRINTER version 1.02
    ...
      TRACE_CYCLES_PER_SEC:: 736629000
    ...
     -- KERNEL EVENTS --
    t:0x4f81e320 CPU:00 CONTROL :TIME msb:0x000037b0 lsb(offset):0x4f81e014
    t:0x4f820f9a CPU:00 PROCESS :PROCCREATE_NAME
                          ppid:0
                           pid:1
                          name:proc/boot/procnto-smp-instr
    t:0x4f820f9a CPU:00 THREAD  :THCREATE      pid:1 tid:1

Notes from the QNX SAT guide that this parser implements:

* ``t:`` is a cycle counter. Only the 32 least-significant bits are printed on
  every line; ``CONTROL:TIME`` events carry the msb at trace start and on
  rollover. We track the msb and also detect 32-bit wrap heuristically.
* Events may be interlaced/out of order by a few cycles. The analyzer clamps
  intervals; the parser reports a warning when time runs backwards.
* Parameter values may contain spaces (e.g. user marker strings), so inline
  parameters are split on ``key:`` tokens rather than on whitespace.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .model import Event, TraceHeader

# t:<one or two hex numbers> CPU:<nn> CLASS :EVENT  rest
EVENT_RE = re.compile(
    r"^t:(?P<ts>.*?)\s+CPU:(?P<cpu>\d+)\s+"
    r"(?P<cls>[A-Z][A-Z_0-9]*)\s*:\s*(?P<ev>[A-Z_0-9]+)\s*(?P<rest>.*)$"
)
# Indented continuation of a multi-line event: "   pid:1"
CONT_RE = re.compile(r"^\s{2,}(?P<key>[A-Za-z_][\w()\[\].-]*):(?P<val>.*)$")
# Header metadata: "  TRACE_CYCLES_PER_SEC:: 736629000"
HEADER_RE = re.compile(r"^\s*(?P<key>[A-Z_][A-Z0-9_]*)\s*::\s*(?P<val>.*)$")
# Inline parameter keys, used to split "pid:1 tid:2 priority:10".
PARAM_KEY_RE = re.compile(r"(?<![^\s])([A-Za-z_][\w()\[\].-]*):")

_WRAP_THRESHOLD = 0x8000_0000


def parse_params(text: str) -> dict[str, str]:
    """Split ``"pid:1 tid:2 str:HELLO WORLD"`` into a dict.

    Values run until the next ``key:`` token, so they may contain spaces.
    """
    text = text.strip()
    if not text:
        return {}
    matches = list(PARAM_KEY_RE.finditer(text))
    params: dict[str, str] = {}
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        params[match.group(1)] = text[start:end].strip()
    return params


@dataclass
class Timebase:
    """Converts 32-bit cycle stamps into absolute 64-bit cycles and us."""

    cycles_per_sec: int
    msb: int = 0
    epoch: int = 0  # number of 2**32 wraps since the last msb event
    prev_t32: int | None = None
    first_abs: int | None = None
    last_us: float = 0.0
    warnings: list[str] = field(default_factory=list)

    def feed(self, tokens: list[str]) -> float:
        """Consume the timestamp tokens of one event; return time in us."""
        values = [int(token, 16) for token in tokens]
        if len(values) >= 2:
            # Full 64-bit stamp printed (start of trace / rollover line).
            self.msb, t32 = values[0], values[1]
            self.epoch = 0
            self.prev_t32 = t32
        else:
            t32 = values[0]
            if (
                self.prev_t32 is not None
                and t32 < self.prev_t32
                and (self.prev_t32 - t32) > _WRAP_THRESHOLD
            ):
                self.epoch += 1
            elif self.prev_t32 is not None and t32 < self.prev_t32:
                self.warnings.append(
                    "timestamp moved backwards (interlaced events); intervals will be clamped"
                )
            self.prev_t32 = t32
        absolute = ((self.msb + self.epoch) << 32) | t32
        if self.first_abs is None:
            self.first_abs = absolute
        if not self.cycles_per_sec:
            return 0.0
        time_us = (absolute - self.first_abs) * 1_000_000.0 / self.cycles_per_sec
        # Interlaced events can arrive a few cycles out of order; keep time
        # monotonic and let the warning explain it.
        if time_us < self.last_us:
            time_us = self.last_us
        else:
            self.last_us = time_us
        return time_us

    def set_msb(self, msb: int) -> None:
        """A CONTROL:TIME event gives the authoritative upper 32 bits."""
        self.msb = msb
        self.epoch = 0
        self.prev_t32 = None


@dataclass
class ParsedTrace:
    header: TraceHeader
    events: list[Event]
    warnings: list[str] = field(default_factory=list)


def parse_file(path: str | Path) -> ParsedTrace:
    return parse_text(Path(path).read_text(encoding="utf-8", errors="replace"))


def parse_trace(source: str | Path) -> ParsedTrace:
    """Parse a path if it exists, otherwise treat the string as trace text."""
    if isinstance(source, Path):
        return parse_file(source)
    candidate = Path(source)
    if "\n" not in source and candidate.exists():
        return parse_file(candidate)
    return parse_text(source)


def parse_text(text: str) -> ParsedTrace:
    header = TraceHeader()
    events: list[Event] = []
    warnings: list[str] = []
    timebase: Timebase | None = None
    pending: Event | None = None
    seen_event = False

    for line in text.splitlines():
        if not seen_event:
            header_match = HEADER_RE.match(line)
            if header_match:
                _apply_header(header, header_match.group("key"), header_match.group("val").strip())
                continue

        event_match = EVENT_RE.match(line)
        if event_match:
            seen_event = True
            if timebase is None:
                timebase = Timebase(header.cycles_per_sec or 0)
            tokens = event_match.group("ts").split()
            try:
                time_us = timebase.feed(tokens)
            except ValueError:
                warnings.append(f"unparsable timestamp: {line[:80]}")
                continue
            event = Event(
                index=len(events),
                time_us=time_us,
                cpu=int(event_match.group("cpu")),
                cls=event_match.group("cls"),
                event=event_match.group("ev"),
                params=parse_params(event_match.group("rest")),
                raw=[line],
            )
            # CONTROL:TIME carries the msb for the following events.
            if event.cls == "CONTROL" and event.event == "TIME" and "msb" in event.params:
                try:
                    if timebase is not None:
                        timebase.set_msb(int(event.params["msb"], 0))
                except ValueError:
                    pass
            events.append(event)
            pending = event
            continue

        if pending is not None:
            cont_match = CONT_RE.match(line)
            if cont_match:
                pending.params[cont_match.group("key")] = cont_match.group("val").strip()
                pending.raw.append(line)
                continue
            if not line.strip():
                continue
        # Anything else is preamble or noise.

    if timebase is not None:
        warnings.extend(timebase.warnings)
    if not events:
        warnings.append("no kernel events found in input")
    if header.cycles_per_sec == 0 and events:
        warnings.append("TRACE_CYCLES_PER_SEC missing; timestamps are in raw cycles")
    return ParsedTrace(header=header, events=events, warnings=warnings)


def _apply_header(header: TraceHeader, key: str, value: str) -> None:
    if key == "TRACE_FILE_NAME":
        header.file_name = value
    elif key == "TRACE_CYCLES_PER_SEC":
        try:
            header.cycles_per_sec = int(value, 0)
        except ValueError:
            pass
    elif key == "TRACE_CPU_NUM":
        try:
            header.cpu_num = int(value, 0)
        except ValueError:
            pass
    elif key == "TRACE_SYSNAME":
        header.sysname = value
    elif key == "TRACE_SYS_RELEASE":
        header.release = value
    elif key == "TRACE_MACHINE":
        header.machine = value
    elif key == "TRACE_TRACELOGGER_ARGS":
        header.tracelogger_args = value
