# SPEC: Deadline Doctor

**Version:** 1.1 (audited)
**Date:** 2026-12-06
**Owner:** Suleiman Abdulkadir
**Target:** QNX Global Hackathon 2026 (Devpost) — Category: Developer Tooling & Host Tools
**Submission deadline:** 2026-12-15, 14:00 ET (submit 2026-12-14)
**Status:** Draft for human review

---

## 1. Executive Summary

Deadline Doctor is a developer tool that turns a raw QNX 8.0 kernel trace into a
diagnosis: *which thread missed its deadline, why, who stole its time, and what
change fixes it*. It ships with a small, instrumented QNX workload that
deliberately provokes classic real-time failures (priority inversion, unbounded
blocking, a rogue CPU hog), captures real traces from QNX 8.0 running in QEMU,
analyzes them, and verifies the fix by comparing before/after traces.

One-line pitch: **"A flight recorder plus a doctor for QNX real-time threads:
it finds the deadline miss, names the culprit, prescribes the fix, and proves
the cure."**

---

## 2. Hackathon Context (verified facts)

| Item | Verified fact | Source |
|---|---|---|
| Deadline | Dec 15, 2026, 2:00 pm ET | Devpost rules |
| Categories | Robotics & Medical; Automotive & Mobility; Low-level Software; Developer Tooling & Host Tools; Open-Source Contribution & Ports | Devpost rules |
| Judging (equal weight) | Technological Implementation; Design; Potential Impact; Innovation & AI Creativity | Devpost rules §6 |
| Required deliverables | Public repo with OSI license; build/run instructions naming QNX version, target and toolchain; text description; YouTube demo video < 3 min | Devpost rules §4 |
| Hardware | QEMU is explicitly accepted; Raspberry Pi 5 supported but optional | Devpost rules, QNX docs |
| Free software | QNX SDP 8.0, Developer Desktop, Hypervisor via QNX Everywhere | qnx.software |
| Bonus prizes | Best Codelab/Tutorial ($3,500); Best use of QNX-specific Technologies ($3,500) | Devpost rules §8 |
| Local dev host | Windows (WSL2 Ubuntu available), i5 vPro, 24 GB RAM | User |

**Constraint corrections that shape this spec:**
1. Nine days remain, not four weeks.
2. Adaptive Partitioning (APS) is **discontinued in QNX 8.0**. Any design or
   pitch that relies on APS is wrong for 8.0. The supported 8.0 mechanisms are
   fixed-priority FIFO/RR scheduling, sporadic scheduling (`SCHED_SPORADIC`) and
   per-thread runtime clocks.
3. The QEMU quick-start image is documented for Ubuntu hosts; development host
   is Windows, so WSL2 Ubuntu is the primary target environment, with native
   Windows QEMU as a fallback.
4. No Raspberry Pi 5: everything must be demonstrable in QEMU.

---

## 3. Problem Statement & Users

**Primary user:** a QNX application developer whose real-time thread misses its
deadline under load and who cannot tell why from logs alone. Today they must
open the System Profiler, manually zoom into a timeline, and reason about thread
states by hand.

**Pain points:**
- Traces are huge and human-unreadable by inspection.
- Priority inversion is invisible in application logs; it shows up only as
  "the critical thread was late".
- Scheduler tuning is trial-and-error: change priorities, re-run, hope.
- QNX 8.0 removed APS, so older tuning advice no longer applies; developers
  need guidance for the 8.0 scheduler (sporadic scheduling, runtime clocks).

**Jobs to be done:**
1. "Tell me if any thread missed its deadline in this trace."
2. "Tell me why, and who was responsible."
3. "Tell me what to change, and prove it will help before I rebuild."
4. "Show me the before/after so I can justify the change."

---

## 4. Goals, Non-Goals, Success Criteria

### 4.1 Goals (MVP, P0)
- Ingest a `traceprinter` text trace captured from a real QNX 8.0 target.
- Reconstruct per-thread state timelines (running / ready / blocked-by-cause).
- Compute per-job response time and detect deadline misses against a rules file.
- Detect and quantify **priority-inversion episodes** and attribute interfering time to named threads.
- Produce a polished single-file HTML report with a Gantt timeline, inversion chain, deadline table and recommendations.
- Provide a **before/after comparison** view (semaphore variant vs priority-inheritance variant).
- Ship a QNX 8.0 workload in C that reliably produces the traces.
- Ship a reproducible quickstart (WSL2 + QEMU + QNX SDP 8.0).
- Ship a codelab that teaches trace reading end to end.

### 4.2 Goals (P1, stretch)
- What-if projection for fixes: PI on/off, holder priority raise, sporadic budget cap.
- Rogue-hog scenario contained with `SCHED_SPORADIC`.
- Server chain scenario (client → resource manager) showing message-passing inheritance.
- HAM-based restart scenario.
- Machine-readable JSON output of the analysis.

### 4.3 Non-Goals
- Not a replacement for the QNX System Profiler IDE.
- No live tracing in MVP (offline trace files only).
- No kernel modification, no custom BSP, no hardware drivers.
- No APS support (it does not exist in 8.0).
- No AI/ML model inference; "AI Creativity" is satisfied by a smart rule-based
  diagnostic engine, not by a neural network.

### 4.4 Success Criteria (measurable)
| ID | Criterion | How verified |
|---|---|---|
| SC-1 | The tool detects at least the same number of deadline misses as the workload's own in-app counter in the semaphore run | Compare `dd` report vs workload counter log |
| SC-2 | In the PI variant, measured inversion time drops to < 1% of the semaphore variant | `dd compare before after` output |
| SC-3 | `dd analyze` completes in < 5 s on a 10 MB trace file | Timed run |
| SC-4 | `dd demo` produces a full report with no QNX installation present | Run on clean Windows/WSL |
| SC-5 | README quickstart: clone → report in ≤ 10 commands | Follow README verbatim |
| SC-6 | Demo video ≤ 3:00, shows the project running on QNX | YouTube length check |
| SC-7 | Codelab exists and is linked in the Devpost submission | URL check |
| SC-8 | Public repo with visible OSI license | GitHub About section |

---

## 5. Assumptions

1. WSL2 Ubuntu 24.04 will be used for the QNX QEMU target; if KVM is unavailable inside WSL, QEMU runs with TCG software emulation (slower, but adequate).
2. QNX SDP 8.0 and the QEMU quick-start image (`com.qnx.qnx800.quickstart.qemu`) are installed by the owner on day 0–1.
3. `traceprinter` may be run on the host (it ships for Windows/Linux) to decode `.kev` files; the default target image may not include it.
4. The workload can be cross-compiled from the SDP for `x86_64` and copied over SSH into the QEMU guest.
5. Timing numbers from QEMU are treated as relative evidence, not calibrated microsecond measurements.

---

## 6. Requirements

### 6.1 Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-01 | P0 | Parse `traceprinter` text output, including header metadata (`TRACE_CYCLES_PER_SEC`), single-line events, multi-line events with indented `key:value` params, and CPU-tagged events. |
| FR-02 | P0 | Handle the 32-bit cycle counter rollover (lsb wrap) using `CONTROL:TIME msb` events; convert cycles to microseconds. |
| FR-03 | P0 | Support wide-mode traces (`tracelogger -w`) that include thread `priority` and `policy` fields. |
| FR-04 | P0 | Build a per-thread interval timeline with states: RUNNING, READY, BLOCKED (sem, mutex, condvar, receive, reply, send, sleep, wait-thread, signal-wait, stopped), DEAD. |
| FR-05 | P0 | Map pid/tid to readable process/thread names via `PROCCREATE_NAME` / `PROCTHREAD_NAME`. |
| FR-06 | P0 | Delimit jobs per thread using user trace markers emitted by the workload (`TraceEvent` user events), with a heuristic fallback (release on wakeup, completion on block). |
| FR-07 | P0 | Compute per-job: release time, start time, completion time, response time, execution time, ready latency, blocked time by cause. |
| FR-08 | P0 | Load deadline/priority rules from a JSON file (YAML optional if PyYAML is installed); flag deadline misses and report severity. |
| FR-09 | P0 | Detect inversion episodes: a thread H blocked on an object held by L while a thread M with priority > L runs on the same CPU; accumulate duration and attribute to M. |
| FR-10 | P0 | Detect priority-inheritance boosts in wide traces (holder priority rises to H) and mark episodes where PI prevented inversion. |
| FR-11 | P0 | Emit a single-file HTML report with: summary cards, deadline table, Gantt timeline, inversion chain, recommendations, raw evidence (timestamped trace lines). |
| FR-12 | P0 | `dd compare before after` produces a side-by-side HTML + console summary of the two analyses. |
| FR-13 | P0 | `dd demo` runs the full pipeline on a bundled sample trace without QNX installed. |
| FR-14 | P0 | CLI: `dd analyze`, `dd compare`, `dd demo`, `dd explain <trace> --job <job>`, `dd --version`, `dd --help`. |
| FR-15 | P1 | What-if projection: for each inversion episode, project response time after (a) enabling PI, (b) raising holder priority, (c) capping the interfering thread with a sporadic budget. |
| FR-16 | P1 | JSON export of full analysis (`--json`). |
| FR-17 | P1 | Rule engine supports per-thread overrides and severity thresholds. |
| FR-18 | P1 | Detect starvation (a READY thread not running for > threshold). |
| FR-19 | P2 | Server-chain analysis (client blocked in SEND/REPLY) with inheritance across processes. |
| FR-20 | P1 | Workload scenarios: S1 inversion (sem vs PI mutex vs explicit PRIO_NONE), S2 rogue hog vs sporadic cap. |

### 6.2 Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-01 | Host tool runs on Windows 11 (native Python) and WSL/Linux, Python ≥ 3.10. |
| NFR-02 | No network access required at analysis time; no cloud services. |
| NFR-03 | Reproducible output: same input + rules ⇒ byte-identical JSON (timestamps normalized). |
| NFR-04 | Report is a single self-contained HTML file (no external CDN assets). |
| NFR-05 | Memory: analyze a 50 MB trace in under 1 GB RAM. |
| NFR-06 | All code MIT licensed; third-party assets documented. |
| NFR-07 | Build instructions specify QNX SDP 8.0, QEMU x86_64 target, `qcc` toolchain. |
| NFR-08 | Video and docs in English. |
| NFR-09 | Robust error messages for malformed traces (line number, reason). |
| NFR-10 | Unit-test coverage of parser and analyzer ≥ 80% on core modules. |

### 6.3 Constraints & Boundaries

- **Always:** keep the repo buildable and the demo runnable; commit the spec; run tests before pushing; keep the report self-contained; label estimates as estimates.
- **Ask first:** changing the project scope, adding a Python dependency, changing the demo scenario, altering the final video script.
- **Never:** claim APS usage, claim certified-safety status, present QEMU timings as calibrated hardware numbers, commit license keys or myQNX credentials.

---

## 7. Prior Art & Competitive Analysis

| Project | What it does | Gap we fill |
|---|---|---|
| QNX System Profiler (IDE) | Interactive timeline, manual inversion spotting | We automate the diagnosis and prescribe fixes |
| `qnx-rtcheck` (Emart29) | CI checker with rules; parses traces; SVG timeline | We add root-cause chains, fix projection, before/after verification, and a product-grade report |
| `qnx-scheduloscope` (fetachino) | Simulates QNX scheduling from a model | We work from *real traces* and project fixes onto real evidence |
| `tracelogger`/`traceprinter` | Capture and dump events | We are the interpretation layer above them |

**Differentiation statement:** "Existing tools show you the trace or check thresholds. Deadline Doctor explains the failure, attributes it, proposes the smallest fix, and verifies it against a second real trace."

---

## 8. Design

### 8.1 System Overview

```
┌────────────────────────── QNX 8.0 target (QEMU x86_64) ──────────────────────────┐
│  deadline-workload (C)                                                           │
│  thread H (5 ms period, 3 ms deadline) ──┐                                       │
│  thread M (CPU hog)                     ├──> shared object (sem | mutex)          │
│  thread L (long critical section) ───────┘                                       │
│  user markers: TraceEvent(<user event>, "JOB_BEGIN/H ...")                        │
└───────────────┬──────────────────────────────────────────────────────────────────┘
                │ tracelogger -w -s 3 -f /tmp/run.kev
                ▼
        run.kev  ──(traceprinter on host)──►  run.trace.txt
                                                    │
                                                    ▼
┌──────────────────────────── Host tool: Deadline Doctor ──────────────────────────┐
│ parser ─► event model ─► thread state machine ─► job builder ─► analyzer        │
│                                                    ├─ deadline check            │
│                                                    ├─ blocking breakdown        │
│                                                    ├─ inversion detector        │
│                                                    └─ what-if projector        │
│          rules.yml ────────────────────────────────┘                             │
│                                                    ▼                             │
│                                     report.html  +  analysis.json  + console    │
└──────────────────────────────────────────────────────────────────────────────────┘
```

### 8.2 QNX Workload Design (`qnx/`)

**Scenario S1 — Inversion (the flagship demo).**
- Process `inversion`, three threads pinned to one CPU (`ThreadCtl(_NTO_TCTL_RUNMASK)`):
  - `H` (priority 30, SCHED_FIFO): every 5 ms, locks the shared object, holds 200 µs, unlocks; deadline 3 ms; emits `JOB_BEGIN`/`JOB_END` markers.
  - `M` (priority 20, SCHED_FIFO): CPU-burn loop (e.g. 10 ms busy / 1 ms sleep).
  - `L` (priority 10, SCHED_FIFO): every 20 ms locks the shared object and holds it 4 ms.
- Build variants:
  - `--lock sem`: POSIX semaphore as the mutual-exclusion primitive → no priority inheritance → inversion.
  - `--lock mutex-pi`: mutex with default `PTHREAD_PRIO_INHERIT` → bounded blocking.
  - `--lock mutex-none`: mutex explicitly set to `PTHREAD_PRIO_NONE` → inversion with a mutex.
- The app counts its own deadline misses and prints them, so the tool's count can be cross-checked.

**Scenario S2 — Rogue hog vs sporadic cap (P1).**
- A high-priority thread spins in a burst; run it once as FIFO (starves H) and once as `SCHED_SPORADIC` with an initial budget and low priority → budget exhaustion visible in the trace.

**Scenario S3 (stretch) — Server chain.**
- Client sends to a resource manager; server thread inherits the client's priority while processing.

Workload code requirements: `qcc` build via `Makefile`, no external deps beyond libc/pthread, command-line flags for scenario/variant/duration, deterministic-ish behavior, user trace markers, and a `run-on-qemu.sh` orchestration script.

### 8.3 Trace Capture Pipeline (`scripts/`)

1. `scripts/build-target.sh` — `source $QNX_ENV; qcc ... -o inversion`
2. `scripts/run-capture.sh --variant sem --seconds 3`:
   - scp binary to guest; start `tracelogger -w -s 3 -f /tmp/run.kev`
   - run workload; wait; stop tracing
   - scp `run.kev` back to host
3. `scripts/decode.sh run.kev` → `run.trace.txt` via host `traceprinter` (Windows or WSL).
4. `scripts/capture-all.sh` → produces `samples/sem.trace.txt`, `pi.trace.txt`, `none.trace.txt`.

Fallback if host `traceprinter` is unavailable: copy `traceprinter` + `libtraceparser.so` into the guest and decode there, then scp the text back (documented in the README).

### 8.4 Trace Event Model & Parser (`dd/parser.py`)

**Input line grammar** (from the QNX SAT guide):

```
t:<hex cycles> CPU:<nn> <CLASS> :<EVENT>  <k>:<v> <k>:<v> ...
<indented continuation lines>:   <k>:<v>
```

**Parsed record:** `{index, cycle, cpu, cls, event, params: dict, raw: [lines]}`

**MVP event subset:**
- `CONTROL`: `TIME` (msb/lsb), `BUFFER`
- `PROCESS`: `PROCCREATE_NAME`, `PROCTHREAD_NAME`, `PROCDEATH`
- `THREAD`: `THCREATE`, `THRUNNING`, `THREADY`, `THMUTEX`, `THSEM`, `THCONDVAR`, `THRECEIVE`, `THREPLY`, `THSEND`, `THNANOSLEEP`, `THWAITTHREAD`, `THSIGWAITINFO`, `THSTOPPED`, `THCONT`, `THDEAD`, `THINTR`
- `COMM`: `SND_MESSAGE`, `REC_MESSAGE`, `REPLY`, `SND_PULSE`, `REC_PULSE`, `SND_PULSE_EXE`
- `INT`: `INTR_ENTER`, `INTR_EXIT`
- `KER_*`: `KER_EXIT`/`KER_CALL` for selected calls (trace event control)
- `USER` class: user markers inserted via `TraceEvent`

**Timebase:** maintain `msb` from `CONTROL:TIME`; absolute cycle = `(msb << 32) | t32`. If no msb event is seen, treat `t` as monotonic with wrap detection (increment epoch when t decreases). Convert to µs using `TRACE_CYCLES_PER_SEC` from the header. Document this as a known limitation for traces > 2^32 cycles with missing msb events.

### 8.5 Analysis Engine (`dd/analyzer.py`)

**State machine per (pid, tid):** consume events in order; each thread event closes the previous interval and opens a new one:

| Trace event | State |
|---|---|
| THRUNNING | RUNNING |
| THREADY | READY |
| THSEM / THMUTEX / THCONDVAR / THRECEIVE / THREPLY / THSEND / THNANOSLEEP / THWAITTHREAD / THSIGWAITINFO | BLOCKED(reason) |
| THSTOPPED | STOPPED |
| THDEAD | DEAD |

**Jobs:** from user markers `JOB_BEGIN <name>` … `JOB_END <name>`; fallback: activation = first THREADY after a block/sleep, completion = next block after RUNNING.

**Metrics per job:** release, first-run, end, response = end − release, ready latency = first-run − release, execution = Σ RUNNING, blocked-by-cause, preempted = response − execution − blocked.

**Deadline check:** rules file, e.g.
```yaml
threads:
  - match: "inversion/H"
    period_ms: 5
    deadline_ms: 3
severity:
  miss: major
  inversion_ms: 500
```

**Inversion detection algorithm (pseudo):**
```
for each H interval blocked on object O at time [b, e):
    holder L = owner of O (from latest THMUTEX/THSEM owner if available,
               else the last thread that RAN inside the critical section)
    for each M interval RUNNING on the same CPU during [b, e) with prio(L) < prio(M) < prio(H):
        add interference(M, overlap)
    if holder priority observed == prio(H) during [b,e): episode.classify = "prevented-by-PI"
    else: episode.classify = "inversion"
```
Owner inference: thread events do not always name the owner, so the MVP uses the heuristic "the last thread RUNNING while H was blocked is the holder if it later releases H" plus explicit `JOB_*` markers around critical sections (`LOCK_BEGIN`/`LOCK_END` emitted by the workload around its critical section). The workload markers make attribution deterministic and are documented as part of the instrumentation contract.

**Output model:** `Analysis { header, threads[], jobs[], misses[], inversions[], recommendations[], warnings[] }` serialized to JSON.

### 8.6 What-If Projector (`dd/simulate.py`, P1)

Projection is trace-driven and conservative:
- `enable_pi`: projected blocking for H = remaining critical section of L at time H blocked + unavoidable interference from threads with priority ≥ H. Derived from the observed critical-section length (`LOCK_BEGIN`→`LOCK_END`).
- `raise_holder`: same formula, assuming L runs at H until release.
- `sporadic_cap`: interference from M clamped to its observed budget per period.
Each projection is labeled **ESTIMATE** with the assumptions printed next to it. No claim of exactness.

### 8.7 Report Design (`dd/report.py` + `dd/templates/report.html.j2`)

Single-file HTML with sections:
1. **Header** — trace metadata, target, duration, rules file, tool version.
2. **Summary cards** — deadline misses, worst response time, inversion time, top culprit.
3. **Verdict banner** — PASS / FAIL with color semantics (green/amber/red), never color-only (also icons + text, WCAG AA).
4. **Deadline table** — thread, jobs, misses, worst RT, deadline, margin.
5. **Gantt timeline** — SVG, one lane per thread, color by state (running/ready/blocked), red overlay bands for inversion episodes, user markers, zoom by time window; legend.
6. **Inversion chain** — H → blocked on O held by L → preempted by M, with durations and timestamped evidence lines.
7. **Recommendations** — ranked, each with rationale, confidence, projected gain (P1), and the exact code/config change.
8. **Before/after** (compare mode) — delta table and two mini-timelines.
9. **Appendix** — raw evidence excerpts with trace line numbers.

Design language: dark UI, monospace for times, no chart library, hand-rolled SVG. Accessible: min 4.5:1 contrast, text labels.

### 8.8 CLI (`dd/cli.py`)

```
dd analyze <trace.txt> [--rules rules.yml] [--out report.html] [--json out.json] [--open]
dd compare <before.txt> <after.txt> [--rules rules.yml] [--out compare.html]
dd demo [--out report.html]
dd explain <trace.txt> --job <name|index>
dd --version | --help
```
Exit codes: 0 = pass, 1 = deadline misses found, 2 = error. Suitable for CI.

### 8.9 Repository Structure

```
deadline-doctor/
├── README.md
├── LICENSE
├── docs/
│   ├── SPEC.md
│   ├── CODELAB.md
│   └── img/
├── qnx/
│   ├── Makefile
│   ├── inversion.c
│   ├── hog.c
│   └── markers.h
├── scripts/
│   ├── build-target.sh
│   ├── run-capture.sh
│   ├── decode.sh
│   └── capture-all.sh
├── samples/
│   ├── sem.trace.txt
│   ├── pi.trace.txt
│   └── rules.yml
├── dd/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── parser.py
│   ├── model.py
│   ├── analyzer.py
│   ├── simulate.py
│   ├── report.py
│   └── templates/report.html.j2
└── tests/
    ├── traces/…
    └── test_parser.py / test_analyzer.py / test_simulate.py
```

### 8.10 Tech Stack & Commands

- Target: QNX SDP 8.0, `qcc` (GCC 12.2), C11, POSIX threads, QEMU x86_64.
- Host: Python 3.10+, Jinja2 (report templating; the only runtime dependency), pytest for tests.
- Build: `make -C qnx`
- Test: `python -m pytest -q`
- Demo: `python -m dd demo --open`
- Lint: `python -m ruff check dd tests` (if available)
- Capture: `scripts/capture-all.sh --seconds 3`

### 8.11 Code Style

- Python: type hints on public functions, dataclasses for the model, no global state, small pure functions, docstrings on non-trivial algorithms.
- C: C11, one responsibility per thread function, no magic numbers (named constants), `err()` wrapper for QNX calls that reports `errno`, markers via a `marker()` helper.
- Naming: `snake_case` (Python/C functions), `UPPER_SNAKE` constants, thread names `H`, `M`, `L` documented in code and README.

### 8.12 Testing Strategy

- Unit: parser (golden small trace snippets; multi-line events; wrap), analyzer (synthetic interval sequences), simulator (formula cases).
- Integration: `samples/sem.trace.txt` and `samples/pi.trace.txt` → golden JSON summaries (misses, inversion ms).
- End-to-end: `dd demo` exit code and report generation.
- On-target: manual checklist documented in `docs/TESTPLAN.md`.
- Coverage target: ≥ 80% on `dd/parser.py`, `dd/analyzer.py`.

---

## 9. Task Backlog

Phases respect dependencies. Each task has acceptance and verification.
"Me" = agent, "You" = Suleiman.

### Phase 0 — Day 0 (2026-12-06): Bootstrap
- [ ] T0.1 Register on Devpost and join the hackathon. **You.** Accept: profile shows "joined". Verify: devpost page.
- [ ] T0.2 Create myQNX account, request QNX Everywhere license, deploy in License Manager. **You.** Accept: license active. Verify: qnx.com/getqnx flow.
- [ ] T0.3 Install QNX Software Center and SDP 8.0 on Windows. **You.** Accept: `qcc -V` lists x86_64 targets. Verify: PowerShell `qcc -V`.
- [ ] T0.4 Install the QEMU quick-start package `com.qnx.qnx800.quickstart.qemu`. **You.** Accept: `images/qemu` present.
- [ ] T0.5 Create the repo scaffold and push public GitHub repo with MIT license. **Me + You.**
- [ ] T0.6 Commit this SPEC. **Me.**

### Phase 1 — Day 1 (Dec 7): QNX boots in QEMU
- [ ] T1.1 Unpack the QEMU image in WSL2 Ubuntu. **You.** Accept: `unpack_qemu_image.sh` completes.
- [ ] T1.2 `mkqnximage --run` boots QNX. **You.** Accept: login shell over serial; `uname` shows QNX 8.0 x86_64.
- [ ] T1.3 Enable SSH and obtain the guest IP. **You.** Accept: `ssh root@<ip>` works.
- [ ] T1.4 Verify target tools: `tracelogger`, `gcc`/`qcc`, `slay`. **You.** Accept: commands exist (tracelogger mandatory).
- [ ] T1.5 Write `docs/SETUP.md` with the exact steps that worked. **Me.** Accept: a fresh reader can follow it.

### Phase 2 — Days 2–3 (Dec 8–9): Workload + capture
- [ ] T2.1 `qnx/inversion.c` S1 with `--lock sem|mutex-pi|mutex-none`, job + lock markers, miss counter. **Me.** Accept: builds with `qcc`; prints misses.
- [ ] T2.2 `scripts/build-target.sh`, `scripts/run-capture.sh`, `scripts/decode.sh`. **Me.** Accept: one command captures and decodes.
- [ ] T2.3 Capture `samples/sem.trace.txt` and `samples/pi.trace.txt` (wide mode, 3 s). **Me + You.** Accept: both files present; sem shows misses.
- [ ] T2.4 `qnx/hog.c` S2 (FIFO vs sporadic). **Me (P1).** Accept: sporadic variant shows budget drop in trace.
- [ ] T2.5 Document the marker instrumentation contract in README. **Me.**

### Phase 3 — Days 3–5 (Dec 9–11): Analyzer core
- [ ] T3.1 `dd/parser.py` + `dd/model.py`: line grammar, multi-line params, msb/wrap, µs conversion. **Me.** Accept: parses both samples fully; unit tests pass.
- [ ] T3.2 Thread state machine → intervals. **Me.** Accept: no unknown-state crashes; unknown events counted as warnings.
- [ ] T3.3 Job builder from markers + fallback. **Me.** Accept: job count matches workload's own printed cycles.
- [ ] T3.4 Metrics + deadline check with rules file. **Me.** Accept: misses match app counter (SC-1).
- [ ] T3.5 Inversion detector + attribution + PI-boost classification. **Me.** Accept: sem trace shows inversion episodes; PI trace shows prevented episodes.
- [ ] T3.6 JSON export + CLI `analyze`/`explain`. **Me.** Accept: `dd analyze samples/sem.trace.txt --json out.json`.
- [ ] T3.7 Golden tests + fixtures. **Me.** Accept: `pytest -q` green.

### Phase 4 — Days 5–7 (Dec 11–13): Report + compare + polish
- [ ] T4.1 HTML report template with Gantt SVG. **Me + You (design).** Accept: opens offline; readable at 1280 px.
- [ ] T4.2 Recommendations engine. **Me.** Accept: each miss yields ≥ 1 ranked recommendation.
- [ ] T4.3 `dd compare` before/after view. **Me.** Accept: SC-2 met in the console summary.
- [ ] T4.4 `dd demo` with bundled samples. **Me.** Accept: SC-4.
- [ ] T4.5 What-if projections. **Me (P1).** Accept: projections labeled ESTIMATE with assumptions.
- [ ] T4.6 Accessibility + visual polish pass. **You.** Accept: contrast ≥ 4.5:1; no color-only meaning.

### Phase 5 — Days 7–8 (Dec 13–14): Video + docs
- [ ] T5.1 README: pitch, architecture diagram, quickstart, QNX evidence section (file/function list), screenshots. **You + Me.**
- [ ] T5.2 CODELAB.md: step-by-step trace reading exercise. **You + Me.** Accept: a beginner can follow it.
- [ ] T5.3 Video script + storyboard (hook: red deadline → diagnosis → fix → green). **You + Me.**
- [ ] T5.4 Record the 3-min video (screen + target console + report). **You.** Accept: ≤ 3:00, shows QNX running.
- [ ] T5.5 Upload to YouTube (public). **You.**
- [ ] T5.6 Devpost submission text + repo URL + video URL + codelab URL. **You + Me.** Accept: all required fields filled.

### Phase 6 — Day 9 (Dec 14–15): Buffer + submit
- [ ] T6.1 Rehearse from a clean clone. **You.** Accept: SC-5.
- [ ] T6.2 Final audit vs submission checklist. **Me.**
- [ ] T6.3 Submit at least 24 h early. **You.**

---

## 10. Risks & Mitigations

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | QNX install/QEMU boot takes > 2 days on Windows | Medium | High | Start day 0; use WSL2 Ubuntu 24.04; fall back to native Windows QEMU with TCG; keep the host tool buildable in parallel with synthetic traces |
| R2 | `traceprinter` missing on target | High | Low | Decode on host (ships for Windows/Linux); else copy binary + lib into guest |
| R3 | QEMU timing noise makes numbers look silly | High | Medium | Present relative deltas and event ordering; label environment; never claim calibrated µs |
| R4 | Prior art (`qnx-rtcheck`, `qnx-scheduloscope`) reduces perceived novelty | Medium | Medium | Positioning in §7; emphasize fix projection + verification |
| R5 | Scope creep (too many scenarios) | High | High | P0 freeze day 5; S2/S3/what-if are P1 and cut first |
| R6 | User has no QNX C experience | High | Medium | Agent writes the workload; user validates via documented runs; keep workload ≤ 500 LOC |
| R7 | Deadline collision / late submit | Low | Fatal | Submit Dec 14; buffer day |

---

## 11. Validation Plan

- Unit + golden tests in CI (`pytest`).
- On-target acceptance: `docs/TESTPLAN.md` checklist:
  - T-A: sem variant → misses > 0, tool agrees.
  - T-B: PI variant → inversion prevented, tool agrees.
  - T-C: mutex-none variant → inversion present.
  - T-D: rogue hog → sporadic cap reduces starvation.
  - T-E: malformed trace → clean error with line number.
- Judge-readiness: repo cloned fresh, `dd demo` runs, README instructions followed verbatim.

---

## 12. Submission Checklist (rules compliance)

- [ ] Public GitHub repo, MIT license visible in About.
- [ ] README: QNX version (8.0), target (QEMU x86_64), toolchain (`qcc`, Python 3.x).
- [ ] Evidence of QNX use section: `qnx/*.c` (QNX APIs used: ChannelCreate, MsgSend/MsgReceive, pthread mutex, ThreadCtl, TraceEvent...), `scripts/*` (tracelogger on target), sample traces.
- [ ] Text description (features + functionality).
- [ ] YouTube video < 3 min, public, shows the project running.
- [ ] Category selected: Developer Tooling & Host Tools.
- [ ] Codelab URL provided for the bonus prize.
- [ ] No third-party trademarks or copyrighted music in the video.
- [ ] Submitted before Dec 15, 2:00 pm ET (planned Dec 14).

---

## 13. Audit Log (analyze → audit → fix)

This section records the self-audit performed on v1.0 and the fixes applied in v1.1.

**Audit method:** re-read against (a) official hackathon rules, (b) judging criteria, (c) QNX 8.0 technical facts, (d) prior art, (e) 9-day feasibility.

| # | Finding | Severity | Fix applied |
|---|---|---|---|
| A1 | v1.0 assumed APS-based demos; APS was discontinued in 8.0 | Critical | §2 correction; scenarios now use semaphore/mutex protocols and SCHED_SPORADIC; the tool recommends 8.0-supported mechanisms |
| A2 | v1.0 assumed a 4-week plan | Critical | All tasks remapped to 9 days with a submit-early buffer |
| A3 | QNX mutexes default to PTHREAD_PRIO_INHERIT, so a naive "mutex inversion" demo would not show inversion | High | Workload variants now include `sem`, `mutex-pi`, and explicit `mutex-none` |
| A4 | Prior art exists for inversion detection from traces | High | §7 competitive analysis + differentiation statement; added fix projection/verification as the novelty |
| A5 | Owner attribution from trace alone is ambiguous | High | Workload emits `LOCK_BEGIN`/`LOCK_END` markers; analyzer documents the instrumentation contract and the heuristic fallback |
| A6 | 32-bit cycle counter wrap could corrupt timelines | Medium | FR-02 + explicit msb handling and documented limitation |
| A7 | Timing claims from QEMU could be challenged by judges | Medium | NFR/Boundaries: relative evidence only; report labels the environment |
| A8 | Windows host with an Ubuntu-only QEMU image | High | Assumption 1: WSL2 primary, native QEMU fallback, R1 mitigation |
| A9 | "AI Creativity" criterion could tempt fake AI | Medium | Non-goal §4.3: rule-based diagnostic engine; creativity shown by the analysis, not a bolted-on model |
| A10 | Category choice: Robotics & Medical might look more impressive | Medium | Developer Tooling chosen for execution safety and skill fit; bonus prizes (codelab, QNX-specific tech) compensate for lower glamour |
| A11 | Video is the single most weighted artifact for community/impact | Medium | Video script task T5.3 with a hook→diagnosis→fix→proof storyboard |
| A12 | `dd demo` must work without QNX so judges can test easily | High | FR-13 + SC-4 as P0 |
| A13 | Trace file size could blow memory | Low | NFR-05 + streaming parser design (parse line-by-line into compact tuples) |

**Post-fix analysis (v1.1):** the plan is now internally consistent with QNX 8.0,
has one clear differentiator, targets three prize pools (category, codelab,
QNX-specific tech), and its riskiest dependency (QNX in QEMU) is scheduled
first with a two-day budget. The remaining weak point is the QEMU-on-Windows
boot; if it fails on day 1, fall back to native Windows QEMU with TCG and keep
the host tool on synthetic traces.

---

## 14. Open Questions (need human decision)

1. Final project name: Deadline Doctor vs. alternatives (TraceMD, Inversion Hunter)?
2. WSL2 Ubuntu version installed? (`wsl -l -v`)
3. GitHub account/username and repo name.
4. Do you want a public codelab on Dev.to/GitHub Pages or just `docs/CODELAB.md`?
5. Video style: face cam intro or screen-only?

---

## 15. Decision Log

| Date | Decision | Rationale |
|---|---|---|
| 2026-12-06 | Project: Deadline Doctor | Fits skills, QEMU-only, low C surface, multi-prize potential |
| 2026-12-06 | Category: Developer Tooling & Host Tools | Rules allow host tools analyzing QNX; execution risk lowest |
| 2026-12-06 | No APS anywhere | Discontinued in QNX 8.0 |
| 2026-12-06 | Python 3.10+ with Jinja2 as the only runtime dependency | Keeps the report template editable for design iteration; installed once, no network at analysis time |

---

## 16. Implementation Status (2026-12-08)

Implemented and verified **on real QNX 8.0** (QEMU x86_64 with KVM, SDP 8.0 installed at
`C:\qnx800`, workload cross-built with `qcc` GCC 12.2 and also built on target with gcc):

- [x] Trace parser (header, multi-line events, inline params with spaces, msb/lsb wrap, monotonic clamping)
- [x] Thread state machine, job builder from markers, heuristic fallback jobs
- [x] Deadline rules (JSON), severity overrides, ready-wait detection
- [x] Inversion detector with lock-marker attribution, PI-boost classification, server-chain holder heuristic
- [x] What-if projections (PI gain, projected response, sporadic cap)
- [x] HTML report (summary cards, verdict, Gantt SVG, episodes, ready waits, recommendations, warnings), compare mode
- [x] CLI: `analyze`, `compare`, `demo`, `explain`, JSON export, CI-friendly exit codes
- [x] QNX workload `qnx/inversion.c` (sem / mutex-pi / mutex-none) and `qnx/hog.c` (fifo / sporadic), trace markers, thread names
- [x] Capture/decode scripts, synthetic sample traces + rules, packaging (`pyproject.toml`), GitHub Actions CI
- [x] Server-chain scenario covered in `dd/synth.py` + analyzer test (a `qnx/server.c` workload is still a P2 follow-up)
- [x] **QNX SDP 8.0 installed, license deployed, QEMU quick-start image booted in WSL (KVM)**
- [x] **Real traces captured and analyzed**: tool misses (123) match the app counter (123); PI variant 0 misses; inversion 1.09 s -> 0

Remaining: demo video (script in `docs/VIDEO_SCRIPT.md`), public GitHub repo, Devpost submission.
