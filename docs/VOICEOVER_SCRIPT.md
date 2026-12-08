# Voiceover Script - read-aloud (2:50 target)

Companion to `VIDEO_SCRIPT.md` (shot list) and `RECORDING.md` (OBS setup).
Read at a natural pace, ~140-150 words per minute. The bracketed sections are
delivery notes, not spoken text.

## Before you record: the number sync

QEMU runs vary, so **every number you say must come from the footage you
actually cut**. The reference run (2026-12-08, `-Compare` session) was:

| On screen | Reference value |
|---|---|
| semaphore misses (app + tool) | 44 |
| PI misses after the fix | 2 |
| worst response before | 11,709 us (11.7 ms) |
| worst response after | 6,799 us (6.8 ms) |
| inversion time before | 367,374 us (367 ms) |
| inversion time after | 0 |

If your numbers differ, change them here and in the edit - never say one number
while another is on screen.

---

## The script

### 0:00-0:12 - Hook
[Over a red spike crossing a dashed deadline line.]

> A thread had three milliseconds to finish. It took twelve.
> *(beat)*
> And the logs said nothing.

### 0:12-0:25 - The problem
[Animate or show the H / L / M chain.]

> This is priority inversion. The high-priority thread waits on a lock held by
> a low-priority thread - while a medium thread keeps running, and keeps the low
> one from releasing it.

### 0:25-0:40 - Why QNX
[QNX boot banner, then a tracelogger command.]

> QNX is a real-time OS, so every scheduling decision lands in a kernel trace.
> We boot QNX 8.0 in QEMU, and capture one with tracelogger, in wide mode.

### 0:40-1:00 - The workload
[Terminal: `demo-session.ps1 -Variant sem`, the RESULT line.]

> The workload pins three threads to one CPU: L holds the lock, M burns CPU,
> and H has a three-millisecond deadline. In this run H missed **[44]** jobs -
> and counted every one of them itself.

### 1:00-1:20 - The tool
[`dd analyze` runs, the report opens.]

> Deadline Doctor reads the trace. It rebuilds each thread's state - running,
> ready, blocked on what - groups the events into jobs, and checks every job
> against its deadline.

### 1:20-1:45 - The diagnosis
[Report: verdict, deadline table, inversion episode card, timeline band.]

> The report finds the same **[44]** misses the program counted. And here is
> the episode: H blocked for **[11.7]** milliseconds, while M ran for almost
> all of them. The lock holder never got the CPU.
> *(beat)*
> That's the inversion - measured, and with names attached.

### 1:45-1:52 - The fix
[Recommendation card.]

> It recommends the smallest fix: QNX's default mutex, with priority
> inheritance, instead of a semaphore.

### 1:52-2:20 - The proof
[Re-capture, then the compare report.]

> Same workload. One line changed. Capture again - and compare:
> misses go from **[44] to [2]**, worst response from **[11.7] to [6.8]**
> milliseconds, and inversion time from **[367]** milliseconds to **zero**.

### 2:20-2:35 - Breadth
[Quick cuts: sporadic hog trace, server-chain episode, the codelab open.]

> The same analysis covers CPU hogs capped by the sporadic scheduler, and
> server chains across processes. And a codelab walks through all of it.

### 2:35-2:50 - Close
[Repo page and end card.]

> Deadline Doctor: find the deadline miss, name the culprit, prove the fix.
> Built on QNX 8.0.

---

## Delivery notes

- Pause a full beat after "It took twelve" and after "the logs said nothing".
- Drop your voice slightly on "That's the inversion" - it is the thesis.
- "Zero" is the payoff word: slow down on the final compare.
- Do not say "guaranteed", "certified" or "microsecond-accurate": the footage is
  from QEMU, and the report says so.
- Two takes per beat is normal. Keep the best one per beat and cut between them.

## After recording

- [ ] Every spoken number matches its on-screen frame
- [ ] Duration <= 2:59
- [ ] Captions for the six key numbers (44 -> 2, 11.7 -> 6.8 ms, 367 ms -> 0)
- [ ] No copyrighted music; mic track only
- [ ] Upload public to YouTube, link in the Devpost submission
