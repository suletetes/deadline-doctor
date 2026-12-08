# Devpost Submission Draft - Deadline Doctor

Status: **draft**; fill `[TBD]` fields after the real QNX capture.

## Category

Developer Tooling & Host Tools

## Tagline

Find the deadline miss, name the culprit, prove the fix - from a QNX kernel trace.

## Inspiration

Real-time systems fail quietly. When a high-priority thread misses its deadline,
application logs usually say nothing. The classic cause - priority inversion -
is invisible without a kernel trace, and even then you have to read a huge
timeline by hand. We wanted a tool that turns that trace into a diagnosis.

## What it does

Deadline Doctor ingests a QNX 8.0 kernel trace (`tracelogger -w` -> `traceprinter`)
and produces a single-file HTML report with:

- per-job response times, ready latency, execution, blocking by cause
- deadline misses against a per-thread rules file
- priority-inversion episodes: victim, lock holder, interfering threads, time lost
- priority-inheritance boosts that prevented inversion
- ranked recommendations with projected response-time gains
- a before/after comparison mode that proves a fix with a second trace

It ships with an instrumented QNX workload (`qnx/inversion.c`, `qnx/hog.c`) that
reproduces the failures on purpose, plus scripts to build, capture and decode
traces from a QNX target running in QEMU.

## How we built it

- Target: C11 on QNX SDP 8.0 (`qcc`), POSIX threads, semaphores,
  `PTHREAD_PRIO_INHERIT` / `PTHREAD_PRIO_NONE` mutexes, `SCHED_FIFO` /
  `SCHED_SPORADIC`, `ThreadCtl(_NTO_TCTL_RUNMASK)`, `TraceEvent()` user markers.
- Capture: `tracelogger -w` on the QNX target in QEMU (x86_64).
- Host: Python 3.10+, parser for the traceprinter text format (msb/lsb cycle
  counter with wrap handling, multi-line events, wide-mode priorities),
  interval/state-machine analyzer, Jinja2 report, SVG Gantt.
- Tests: 24 unit tests (`python -m unittest discover -s tests`).

## Challenges

- QNX 8.0 removed adaptive partitioning; the scheduler story is now
  fixed-priority + sporadic budgets + runtime clocks, so the analysis and
  recommendations target those.
- Attributing a blocked thread to a lock holder from a trace alone is
  ambiguous; the workload emits `LOCK_BEGIN`/`LOCK_END` markers as an explicit
  instrumentation contract, and the analyzer degrades gracefully without them.
- The cycle counter is 32-bit with msb events and interlaced writes; the parser
  tracks msb, detects wrap, and clamps monotonicity.

## Accomplishments

- On a real QNX 8.0 trace, the tool's deadline-miss count matches the workload's
  own in-app counter exactly (123 vs 123) and the worst response within 2 us
  (27,131 vs 27,129 us).
- Semaphore variant: 123 misses, 27.1 ms worst response, 1.09 s inversion.
- Priority-inheritance variant: 0 misses, 1.76 ms worst response, 0 inversion.

## What we learned

- QNX mutexes default to priority inheritance; semaphores do not.
- Fixed-priority channels trade inheritance for predictability
  (`_NTO_CHF_FIXED_PRIORITY` is a foot-gun in a client/server design).
- A trace is only as good as its markers.

## What's next

- Live tracing mode.
- Server-chain and HAM recovery scenarios.
- Rules presets for common QNX patterns.

## Evidence of QNX use

`qnx/inversion.c`, `qnx/hog.c`, `scripts/run-capture.sh`, `dd/parser.py`,
`samples/*.trace.txt` - see the README section "Evidence of QNX use".

## Links

- Repo: [TBD - public URL]
- Video: [TBD - YouTube]
- Codelab: [TBD - docs/CODELAB.md or hosted]
