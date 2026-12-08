# Codelab: Read a QNX kernel trace like a detective

In this codelab you will reproduce a classic real-time bug on QNX 8.0, read the
kernel trace that proves it, diagnose it with Deadline Doctor, and verify the
fix with a second trace.

**Time:** 30-45 minutes
**Level:** beginner-friendly; some C and shell

## What you'll learn

- What a QNX kernel trace (`.kev`) is and how `tracelogger` / `traceprinter` work
- How to read thread state events (`THREADY`, `THRUNNING`, `THSEM`, `THMUTEX`)
- What priority inversion is and why it makes a deadline miss
- Why QNX mutexes default to priority inheritance, and what happens when they don't
- How to prove a fix with a before/after comparison

## Two paths

| Path | Needs | Use for |
|---|---|---|
| **Quick** | Python + the repo | Steps 0, 1, 3-5 on the bundled synthetic traces |
| **Full** | QNX SDP 8.0 + QEMU | Everything, including capturing real traces |

The quick path is enough to learn the concepts; the full path is the real thing.

## Background in two minutes

A real-time thread is periodic: every period it must finish before its
**deadline**. The OS schedules threads by **priority** - the highest-priority
runnable thread gets the CPU.

Now the trap:

1. High-priority `H` needs a resource held by low-priority `L` → `H` blocks.
2. Medium-priority `M` becomes runnable. `M` > `L`, so `M` preempts `L`.
3. `L` never finishes, so `H` waits behind `M` - even though `H` outranks it.

That is **priority inversion** (made famous by the Mars Pathfinder).
**Priority inheritance (PI)** fixes it: while `H` waits, `L` temporarily runs
at `H`'s priority, so `M` cannot preempt it.

## Step 0 - Get the code and run the demo

```sh
git clone <your-repo-url> deadline-doctor
cd deadline-doctor
pip install -r requirements.txt
python -m dd demo --open
```

Look at the generated report:

- the **verdict banner** (deadline misses detected)
- the **timeline**: one lane per thread, red bands = inversion
- the **inversion episode**: which thread was blocked, by whom, for how long
- the **recommendation** with a projected gain

Keep this report open; you will compare it with your own traces.

## Step 1 - Meet the workload

Open `qnx/inversion.c`. Three threads share one CPU:

| Thread | Priority | What it does |
|---|---|---|
| `L` | 10 | takes the lock, does ~1.5 ms of work, releases |
| `M` | 20 | burns CPU |
| `H` | 30 | takes the lock every 5 ms, deadline 3 ms |

`H` also counts its own misses and prints them at the end.

## Step 2 - Capture your own trace (full path only)

Build the workload with the QNX SDP environment loaded:

```sh
source ~/qnx800/qnxsdp-env.sh
make -C qnx
```

With the QNX guest running (see `docs/SETUP.md`), capture a trace:

```sh
TARGET_IP=<guest-ip> scripts/run-capture.sh sem 10
```

This copies the binary to the guest, runs `tracelogger -w -s 10` (wide mode:
thread priorities are recorded), runs the workload, and brings the `.kev`
file back.

> No QNX yet? Skip this: `samples/sem.trace.txt` is a trace of the same
> scenario, generated from the workload model.

## Step 3 - Decode the trace

A `.kev` file is binary. Decode it with `traceprinter` (ships for Windows,
Linux and QNX):

```sh
traceprinter -f samples/sem.kev -o samples/sem.trace.txt
```

If you are using the bundled sample, it is already decoded. Open
`samples/sem.trace.txt` and look at the shape:

```
t:0x00000000 CPU:00 CONTROL :TIME msb:0x00000000 lsb(offset):0x00000000
t:0x...      CPU:00 PROCESS :PROCCREATE_NAME
                      ppid:0
                       pid:4097
                      name:./inversion
t:0x...      CPU:00 THREAD  :THRUNNING     pid:4097 tid:1 priority:30 policy:2
```

- `t:` is a cycle counter - the header's `TRACE_CYCLES_PER_SEC` converts it to time.
- `CLASS:EVENT` tells you what the kernel did.
- `pid`/`tid` identify the thread; `priority` shows its current priority
  (watch for a boosted value - that's PI in action).

## Step 4 - Find the smoking gun by hand

Search the file for the high-priority thread's events. In the semaphore trace:

1. `H` (tid 1) gets `THSEM` - it is blocked on a semaphore.
2. Right after, `M` (tid 2) gets `THRUNNING`, and `L` (tid 3) goes `THREADY`.
3. `H` stays blocked while `M` runs for ~2.9 ms.

That is the inversion: `H` waits, `M` runs, `L` (the lock holder) cannot.

Compare with the PI trace (`samples/pi.trace.txt`): when `H` blocks, `L` runs
with `priority:30` - it inherited `H`'s priority - and finishes quickly.

## Step 5 - Run the diagnosis

```sh
python -m dd analyze samples/sem.trace.txt \
    --rules samples/rules.json \
    --out sem.report.html --open
```

The console summary should say:

```
misses:     1
inversions: 1 episode(s), 2,900 us
  MISS inversion/H 'H': 3,700 us > 3,000 us
  EPISODE inversion/H: blocked 3,450 us (inversion, interference 2,900 us)
```

Cross-check: the workload's own `RESULT ... misses=` line should agree with
the tool's count. The tool only read the trace, not the program's output.

## Step 6 - Prove the fix

```sh
python -m dd compare samples/sem.trace.txt samples/pi.trace.txt \
    --rules samples/rules.json --out compare.html --open
```

Expected:

```
before: misses=1 worst=3,700 us inversion=2,900 us
after:  misses=0 worst=800 us inversion=0 us
```

The "after" trace uses the same workload with a `PTHREAD_PRIO_INHERIT` mutex.
Same work, same priorities - only the blocking protocol changed.

## Step 7 - Challenges

1. **Mutex without inheritance.** The QNX mutex default is PI, so run the
   `mutex-none` variant (`PTHREAD_PRIO_NONE`) and re-analyze. Does the inversion
   come back?
2. **CPU hog containment.** Capture `hog-fifo` and `hog-sporadic`
   (`./hog --policy=...`). The sporadic run caps the rogue thread's budget.
   Compare the victim's worst response.
3. **Server chain.** A resource manager that does not inherit its client's
   priority (channel created with `_NTO_CHF_FIXED_PRIORITY`) shows the same
   inversion across processes. See `dd/synth.py` `_generate_server`.
4. **No markers.** Delete the `JOB_BEGIN`/`JOB_END` lines from a sample and run
   the tool. It falls back to heuristic job boundaries - how much worse is the
   attribution?

## Step 8 - How the detector decides

From the trace alone, the analyzer:

1. Reconstructs every thread's intervals (`RUNNING`, `READY`, `BLOCKED-on-X`).
2. Groups them into jobs (`JOB_BEGIN` → `JOB_END` user markers).
3. For every interval where a thread `H` is blocked on a lock:
   - finds the lock **holder** `L` (from `LOCK_BEGIN`/`LOCK_END` markers),
   - finds every thread `M` that **ran** during the wait with
     `priority(L) < priority(M) < priority(H)`,
   - sums that time as **interference**.
4. If the holder's observed priority rose to `H`'s, the episode is classified
   `prevented-by-pi`; otherwise it is `inversion`.

Everything is derived from kernel events - no guesses from application logs.

## What next

- Read `docs/SPEC.md` for the full design
- Try the tool on your own QNX application traces
- Cut a critical section, cap a hog, and prove the improvement with `dd compare`
