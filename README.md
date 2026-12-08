# Deadline Doctor

> Find out **why** your QNX real-time thread missed its deadline - and **prove** the fix.

Deadline Doctor reads a QNX 8.0 kernel trace captured with `tracelogger -w` and decoded
with `traceprinter`, and turns it into a diagnosis:

- per-job **response times** and **deadline misses**
- a **blocking breakdown** (semaphore, mutex, message, sleep, preemption)
- **priority-inversion episodes** with the interfering threads attributed by name
- **priority-inheritance boosts** that prevented inversion
- ranked **recommendations** with projected response-time gains
- a single-file **HTML report** with a thread-state timeline and a before/after comparison

It ships with an instrumented QNX workload that reproduces the classic failures on purpose,
so the whole story - bug, diagnosis, fix, verification - is reproducible.

## Quick start (no QNX needed)

The bundled demo uses synthetic traces generated from the same workload model:

```sh
pip install -r requirements.txt
python -m dd demo --open
```

You get `deadline-demo.html`: semaphore variant misses its deadline, priority-inheritance
variant does not.

```
sem: misses=1 worst=3,700 us inversion=2,900 us
pi:  misses=0 worst=800 us inversion=0 us
```

## Analyze a real trace

On the QNX target (QEMU or hardware):

```sh
tracelogger -w -s 10 -f /tmp/run.kev
./inversion --lock=sem --seconds=8
```

Bring it back and decode it on the host (traceprinter ships for Windows, Linux and QNX):

```sh
scp root@<target>:/tmp/run.kev .
traceprinter -f run.kev -o run.trace.txt
```

Then:

```sh
python -m dd analyze run.trace.txt --rules samples/rules.json --out report.html --open
```

Exit code is `0` when every deadline is met, `1` when there are misses (CI-friendly).

## Real results on QNX 8.0

Measured on QNX SDP 8.0 running in QEMU x86_64 (KVM), workload built with `qcc` (GCC 12.2),
captured with `tracelogger -w`, decoded with `traceprinter`:

| Variant | App's own counter | Deadline Doctor |
|---|---|---|
| semaphore | 1801 jobs, **123 misses**, worst 27,129 us | 1801 jobs, **123 misses**, worst 27,131 us |
| mutex + PI | 1800 jobs, **0 misses**, worst 1,758 us | 1800 jobs, **0 misses**, worst 1,759 us |

`dd compare` on the two real traces: **123 misses -> 0**, worst response **27.1 ms -> 1.8 ms**,
inversion time **1.09 s -> 0**.

The deadlines come from `samples/rules.json`; the raw traces are `samples/sem.trace.txt`
and `samples/pi.trace.txt`.

## The QNX workload (`qnx/`)

Three threads pinned to one CPU:

| Thread | Priority | Behaviour |
|---|---|---|
| `L` | 10 | Holds the lock for a long critical section |
| `M` | 20 | CPU hog |
| `H` | 30 | Needs the lock every 5 ms, deadline 3 ms, counts its own misses |

Lock variants:

```sh
./inversion --lock=sem          # no priority inheritance  -> inversion
./inversion --lock=mutex-pi     # QNX default PI mutex    -> bounded blocking
./inversion --lock=mutex-none   # mutex with PRIO_NONE    -> inversion
```

Build with the QNX SDP environment loaded:

```sh
source ~/qnx800/qnxsdp-env.sh
make -C qnx
```

or `QNX_ENV=~/qnx800/qnxsdp-env.sh scripts/build-target.sh`.

Capture and decode everything with `TARGET_IP=<guest-ip> scripts/capture-all.sh 10`.

## How it works

```
QNX 8.0 target (QEMU x86_64)
  inversion.c ──► tracelogger -w ──► run.kev
                                      │ traceprinter (host)
                                      ▼
                               run.trace.txt
                                      │
Deadline Doctor (host)                ▼
  parser.py ──► analyzer.py ──► report.py ──► report.html
                 │  ├─ thread state machine
                 │  ├─ job metrics + deadline check
                 │  ├─ inversion detector
                 │  └─ what-if projections
                 └─ rules.json (deadlines per thread)
```

The analyzer reconstructs each thread's state (running / ready / blocked-on-what) from kernel
events, groups them into jobs using user trace markers (`JOB_BEGIN` / `JOB_END`), and detects
inversion when a blocked thread's lock holder is preempted by a thread with a priority between
the holder's and the victim's.

## Evidence of QNX use

- `qnx/inversion.c` - QNX 8.0 target app: `ThreadCtl(_NTO_TCTL_RUNMASK)` CPU pinning,
  `SCHED_FIFO` priorities, `PTHREAD_PRIO_INHERIT` / `PTHREAD_PRIO_NONE` mutexes, POSIX
  semaphores, `TraceEvent()` user markers, `clock_nanosleep` absolute timers.
- `qnx/markers.h` - user trace event instrumentation.
- `scripts/run-capture.sh` / `capture-all.sh` - `tracelogger -w` on the QNX target.
- `dd/parser.py` - parser for the QNX kernel-trace text format (msb/lsb cycle counter,
  multi-line events, wide-mode priorities).
- `samples/*.trace.txt` - traceprinter output consumed by the tool.

Build/run details: QNX SDP 8.0, target QEMU x86_64 (Raspberry Pi 5 BSP also supported),
toolchain `qcc` (GCC 12.2) for the target and Python 3.10+ on the host.

## Honest limits

- QEMU timings are **relative evidence**, not calibrated hardware measurements; the report
  never claims otherwise.
- What-if gains are **estimates** derived from the observed trace, labeled as such.
- The bundled traces were captured on QNX 8.0 in QEMU; absolute latencies on real hardware
  will differ, but the inversion pattern is the same.

## Repository layout

```
dd/         host tool (parser, analyzer, simulator, report, CLI)
qnx/        QNX 8.0 workload in C
scripts/    build / capture / decode helpers
samples/    sample traces and rules
tests/      unit tests
docs/       specification and setup notes
tools/      sample generator
```

## Tests

```sh
python -m unittest discover -s tests -v
```

## License

MIT - see [LICENSE](LICENSE).
