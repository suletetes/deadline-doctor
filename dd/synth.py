"""Synthetic trace generation.

Produces realistic ``traceprinter``-format traces for the inversion workload
without needing a QNX target. Used by the test suite and by ``dd demo`` until
real traces captured on QNX are committed under ``samples/``.

The timeline mirrors ``qnx/inversion.c``:

* ``L`` (priority 10) holds a lock and does ~1.5 ms of work.
* ``H`` (priority 30) wakes every 5 ms and needs the lock; deadline 3 ms.
* ``M`` (priority 20) is a CPU hog.

In the ``sem`` variant, M preempts L while H waits on a semaphore: H misses.
In the ``pi`` variant, L inherits H's priority and finishes: H passes.
"""

from __future__ import annotations

PID = 4097
TID_H, TID_M, TID_L = 1, 2, 3
CYCLES_PER_SEC = 736_629_000

HEADER = f"""TRACEPRINTER version 1.02
TRACEPARSER LIBRARY version 1.02
 -- HEADER FILE INFORMATION --
       TRACE_FILE_NAME:: synthetic.kev
            TRACE_DATE:: Sun Dec  7 10:00:00 2026
       TRACE_VER_MAJOR:: 1
       TRACE_VER_MINOR:: 01
   TRACE_LITTLE_ENDIAN:: TRUE
        TRACE_ENCODING:: 16 byte events
       TRACE_BOOT_DATE:: Sun Dec  7 09:59:00 2026
  TRACE_CYCLES_PER_SEC:: {CYCLES_PER_SEC}
         TRACE_CPU_NUM:: 1
         TRACE_SYSNAME:: QNX
        TRACE_NODENAME:: localhost
     TRACE_SYS_RELEASE:: 8.0.0
     TRACE_SYS_VERSION:: 2026/11/01-10:00:00EST
         TRACE_MACHINE:: x86pc
     TRACE_SYSPAGE_LEN:: 4096
TRACE_TRACELOGGER_ARGS:: tracelogger -w -s 12 -f synthetic.kev
 -- KERNEL EVENTS --
"""


class TraceBuilder:
    """Small helper that formats traceprinter-compatible event lines."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.event(0.0, "CONTROL", "TIME", inline={"msb": "0x00000000", "lsb(offset)": "0x00000000"})

    def _cycles(self, us: float) -> int:
        return int(round(us * CYCLES_PER_SEC / 1_000_000))

    def event(
        self,
        us: float,
        cls: str,
        event: str,
        inline: dict[str, object] | None = None,
        extra: dict[str, object] | None = None,
    ) -> None:
        line = f"t:0x{self._cycles(us):08x} CPU:00 {cls:<8}:{event:<14}"
        if inline:
            line += " " + " ".join(f"{key}:{value}" for key, value in inline.items())
        self.lines.append(line)
        for key, value in (extra or {}).items():
            self.lines.append(f"{key:>26}:{value}")

    # -- domain helpers ---------------------------------------------------
    def process(self, us: float, name: str = "./inversion", pid: int = PID) -> None:
        self.event(us, "PROCESS", "PROCCREATE_NAME", extra={"ppid": 0, "pid": pid, "name": name})

    def thread_name(self, us: float, tid: int, name: str, pid: int = PID) -> None:
        self.event(us, "PROCESS", "PROCTHREAD_NAME", extra={"pid": pid, "tid": tid, "name": name})

    def thread(self, us: float, event: str, tid: int, priority: int, pid: int = PID) -> None:
        self.event(
            us,
            "THREAD",
            event,
            inline={"pid": pid, "tid": tid, "priority": priority, "policy": 2},
        )

    def marker(self, us: float, tid: int, text: str, pid: int = PID) -> None:
        self.event(us, "USER", "STRING", inline={"pid": pid, "tid": tid, "str": text})

    def render(self) -> str:
        return HEADER + "\n".join(self.lines) + "\n"


def _prologue(tb: TraceBuilder) -> None:
    tb.process(0.0)
    tb.thread_name(0.0, TID_H, "H")
    tb.thread_name(0.0, TID_M, "M")
    tb.thread_name(0.0, TID_L, "L")
    for tid in (TID_H, TID_M, TID_L):
        tb.thread(0.0, "THCREATE", tid, 10)
        tb.thread(0.0, "THREADY", tid, 10)


def generate(variant: str = "sem") -> str:
    """Return a traceprinter-format trace for ``variant``.

    Variants: ``sem``, ``pi`` (lock inversion) and ``server`` / ``server-fixed``
    (message-passing inversion with a fixed-priority channel vs the default
    inheriting channel).
    """
    if variant in ("server", "server-fixed"):
        return _generate_server(fixed=variant == "server")
    if variant not in ("sem", "pi"):
        raise ValueError(f"unknown variant: {variant}")
    pi = variant == "pi"
    block_event = "THMUTEX" if pi else "THSEM"
    tb = TraceBuilder()
    _prologue(tb)

    # L takes the lock at 100 us and does ~1.5 ms of work.
    tb.thread(100.0, "THRUNNING", TID_L, 10)
    tb.marker(100.0, TID_L, "LOCK_BEGIN")

    # First H job: released at 1 ms, needs the lock at 1.05 ms.
    tb.thread(1000.0, "THREADY", TID_H, 30)
    tb.marker(1000.0, TID_H, "JOB_BEGIN H")
    tb.thread(1000.0, "THRUNNING", TID_H, 30)
    tb.thread(1050.0, block_event, TID_H, 30)

    if pi:
        # Priority inheritance boosts L to 30; it is not preempted by M.
        tb.thread(1050.0, "THREADY", TID_L, 30)
        tb.thread(1050.0, "THRUNNING", TID_L, 30)
        tb.marker(1600.0, TID_L, "LOCK_END")
        tb.thread(1600.0, "THREADY", TID_L, 10)
        tb.thread(1600.0, "THREADY", TID_H, 30)
        tb.thread(1600.0, "THRUNNING", TID_H, 30)
    else:
        # M (priority 20) preempts L (priority 10) while H waits.
        tb.thread(1100.0, "THREADY", TID_M, 20)
        tb.thread(1100.0, "THRUNNING", TID_M, 20)
        tb.thread(1100.0, "THREADY", TID_L, 10)
        tb.thread(4000.0, "THNANOSLEEP", TID_M, 20)
        tb.thread(4000.0, "THRUNNING", TID_L, 10)
        tb.marker(4500.0, TID_L, "LOCK_END")
        tb.thread(4500.0, "THREADY", TID_L, 10)
        tb.thread(4500.0, "THREADY", TID_H, 30)
        tb.thread(4500.0, "THRUNNING", TID_H, 30)

    # H's own short critical section, then the job ends.
    tb.marker(4600.0 if not pi else 1700.0, TID_H, "LOCK_BEGIN")
    tb.marker(4700.0 if not pi else 1800.0, TID_H, "LOCK_END")
    tb.marker(4700.0 if not pi else 1800.0, TID_H, "JOB_END H")
    tb.thread(4700.0 if not pi else 1800.0, "THNANOSLEEP", TID_H, 30)

    if pi:
        # M is ready but cannot run while L/H are runnable; it runs afterwards.
        tb.thread(1100.0, "THREADY", TID_M, 20)
        tb.thread(1800.0, "THRUNNING", TID_M, 20)
        tb.thread(4000.0, "THNANOSLEEP", TID_M, 20)
        tb.thread(1600.0, "THNANOSLEEP", TID_L, 10)
    else:
        tb.thread(4500.0, "THNANOSLEEP", TID_L, 10)

    # Second H job at 6 ms: uncontended, passes.
    tb.thread(6000.0, "THREADY", TID_H, 30)
    tb.marker(6000.0, TID_H, "JOB_BEGIN H")
    tb.thread(6000.0, "THRUNNING", TID_H, 30)
    tb.marker(6100.0, TID_H, "LOCK_BEGIN")
    tb.marker(6300.0, TID_H, "LOCK_END")
    tb.marker(6300.0, TID_H, "JOB_END H")
    tb.thread(6300.0, "THNANOSLEEP", TID_H, 30)

    # L wakes at 8 ms and works again, uncontended.
    tb.thread(8000.0, "THREADY", TID_L, 10)
    tb.thread(8000.0, "THRUNNING", TID_L, 10)
    tb.marker(8000.0, TID_L, "LOCK_BEGIN")
    tb.marker(9500.0, TID_L, "LOCK_END")
    tb.thread(9500.0, "THNANOSLEEP", TID_L, 10)

    # Third H job at 11 ms: uncontended, passes.
    tb.thread(11000.0, "THREADY", TID_H, 30)
    tb.marker(11000.0, TID_H, "JOB_BEGIN H")
    tb.thread(11000.0, "THRUNNING", TID_H, 30)
    tb.marker(11100.0, TID_H, "LOCK_BEGIN")
    tb.marker(11300.0, TID_H, "LOCK_END")
    tb.marker(11300.0, TID_H, "JOB_END H")
    tb.thread(11300.0, "THNANOSLEEP", TID_H, 30)

    tb.thread(12000.0, "THREADY", TID_M, 20)
    return tb.render()


SERVER_PID = 5000


def _generate_server(fixed: bool) -> str:
    """Client/server message-passing inversion.

    ``fixed=True`` models a channel created with _NTO_CHF_FIXED_PRIORITY:
    the server does not inherit the client's priority and is preempted by a
    medium-priority thread. ``fixed=False`` is the default inheriting channel.
    The server does the same 250 us of work in both variants.
    """
    pid = SERVER_PID
    tb = TraceBuilder()
    tb.process(0.0, name="./server_demo", pid=pid)
    tb.thread_name(0.0, 1, "C", pid=pid)
    tb.thread_name(0.0, 2, "S", pid=pid)
    tb.thread_name(0.0, 3, "M", pid=pid)
    for tid in (1, 2, 3):
        tb.thread(0.0, "THCREATE", tid, 10, pid=pid)
        tb.thread(0.0, "THREADY", tid, 10, pid=pid)

    # Server idle, then waiting for a message.
    tb.thread(100.0, "THRUNNING", 2, 10, pid=pid)
    tb.thread(900.0, "THRECEIVE", 2, 10, pid=pid)

    # Client sends at 1 ms and blocks.
    tb.thread(1000.0, "THREADY", 1, 30, pid=pid)
    tb.marker(1000.0, 1, "JOB_BEGIN C", pid=pid)
    tb.thread(1000.0, "THRUNNING", 1, 30, pid=pid)
    tb.thread(1050.0, "THSEND", 1, 30, pid=pid)

    # Server receives; its priority is the client's unless the channel is fixed.
    server_prio = 10 if fixed else 30
    tb.thread(1050.0, "THREADY", 2, server_prio, pid=pid)
    tb.thread(1050.0, "THRUNNING", 2, server_prio, pid=pid)
    tb.marker(1100.0, 2, "LOCK_BEGIN", pid=pid)
    tb.thread(1200.0, "THREADY", 3, 20, pid=pid)

    if fixed:
        tb.thread(1200.0, "THRUNNING", 3, 20, pid=pid)
        tb.thread(1200.0, "THREADY", 2, 10, pid=pid)
        tb.thread(3900.0, "THNANOSLEEP", 3, 20, pid=pid)
        tb.thread(3900.0, "THRUNNING", 2, 10, pid=pid)
        reply_time = 4000.0
    else:
        reply_time = 1300.0

    tb.marker(reply_time, 2, "LOCK_END", pid=pid)
    tb.thread(reply_time, "THREPLY", 2, server_prio, pid=pid)
    tb.thread(reply_time, "THRECEIVE", 2, 10, pid=pid)

    end_time = reply_time + 200.0
    tb.thread(reply_time, "THREADY", 1, 30, pid=pid)
    tb.thread(reply_time, "THRUNNING", 1, 30, pid=pid)
    tb.marker(end_time, 1, "JOB_END C", pid=pid)
    tb.thread(end_time, "THNANOSLEEP", 1, 30, pid=pid)

    if not fixed:
        tb.thread(1500.0, "THRUNNING", 3, 20, pid=pid)
        tb.thread(1800.0, "THNANOSLEEP", 3, 20, pid=pid)
        tb.thread(2000.0, "THREADY", 2, 10, pid=pid)
    return tb.render()


def rules() -> dict:
    """Default rules matching the synthetic workload."""
    return {
        "threads": [
            {"match": r"inversion/H$", "period_ms": 5, "deadline_ms": 3},
            {"match": r"inversion/L$", "deadline_ms": 25},
            {"match": r"inversion/M$"},
        ],
        "thresholds": {"inversion_ms": 0.1, "starvation_ms": 0.5},
    }
