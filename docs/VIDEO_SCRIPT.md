# Video Script - Deadline Doctor (3:00 hard limit)

Target length: **2:45** (buffer before the 3:00 cutoff; judges are not required to watch beyond 3:00).
Format: screen recording + terminal footage of QNX running in QEMU, voiceover, captions for every number.
Music: none, or a royalty-free track you have rights to. No third-party trademarks in frame.

## Story arc

> A real-time thread misses its deadline. The logs say nothing. We read the kernel trace and find the
> culprit in one click, fix it, and prove the fix with a second trace.

Hook (0:00) -> the mystery (0:15) -> the tool (0:45) -> the diagnosis (1:05) -> the fix (1:50) ->
breadth (2:20) -> close (2:40).

## Shot list

| Time | Visual | Voiceover | On-screen text |
|---|---|---|---|
| 0:00-0:12 | Black screen, then a single red line on a timeline spiking past a dashed deadline. | "A thread had 3 milliseconds to finish. It took 3.7. The application logs say nothing." | `deadline 3 ms` / `response 3.7 ms` |
| 0:12-0:25 | Animate the inversion cartoon: H waits, L holds the lock, M runs. | "This is priority inversion. The high-priority thread waits on a lock held by a low-priority thread - while a medium thread keeps running." | `H waits on L` -> `M preempts L` |
| 0:25-0:40 | Terminal: QNX boot banner `QNX ... 8.0.0 x86pc x86_64` in QEMU (2-3 s, then jump cut). | "QNX is a real-time OS, so we can literally see what happened: every scheduling event is recorded in a kernel trace." | `QNX 8.0 · QEMU x86_64` |
| 0:40-1:00 | Terminal: `tracelogger -w ...` and the workload printing `RESULT lock=sem jobs=... misses=...`. | "We run a small workload that provokes the bug, capture a trace - and feed it to Deadline Doctor." | `tracelogger -w` |
| 1:00-1:20 | Command: `dd analyze samples/sem.trace.txt --rules samples/rules.json --out sem.report.html`. Console summary appears. | "The tool reconstructs every thread's state from the trace and checks each job against its deadline." | `dd analyze` |
| 1:20-1:45 | Report: verdict banner, deadline table, Gantt with the red inversion band. Zoom into the episode card. | "One missed job. And here is the episode: H was blocked for 3.4 milliseconds while M ran for 2.9 of them. The holder, L, never got the CPU." | `1 miss · 2,900 us interference` |
| 1:45-1:52 | Recommendation card with projected response. | "It recommends the smallest fix: use QNX's default priority-inheritance mutex instead of a semaphore - projected response drops to 800 microseconds." | `projected: 3,700 -> 800 us` |
| 1:52-2:20 | Terminal: rerun with `--lock=mutex-pi`, capture, then `dd compare before after`. Compare report: 1 -> 0 misses, 3,700 -> 800 us. | "Same workload, one line changed. We capture again and compare: zero misses, worst response down from 3.7 milliseconds to 0.8." | `misses 1 -> 0` / `worst 3,700 -> 800 us` |
| 2:20-2:35 | Quick cuts: `hog-fifo` vs `hog-sporadic` trace lanes; server-chain episode chip; `docs/CODELAB.md` open on screen. | "The same analysis covers CPU hogs capped by the sporadic scheduler, and server chains across processes. A codelab walks you through all of it." | `SCHED_SPORADIC` / `server chains` / `codelab` |
| 2:35-2:50 | Repo page + logo + URL. | "Deadline Doctor: find the deadline miss, name the culprit, prove the fix. Built on QNX 8.0." | `github.com/<user>/deadline-doctor` |
| 2:50-2:55 | Black. | (silence) | - |

## Recording checklist

- [ ] QNX console footage: boot QEMU, run one real capture (even a short one) - the rules require footage of the project functioning.
- [ ] Terminal: font >= 16 px, dark theme matching the report (the palette in `report.html.j2`).
- [ ] Hide personal info: no license keys, no email, no `/home/<name>` paths. Use a clean prompt.
- [ ] Numbers on screen must match the report exactly.
- [ ] Record 1440p or 1080p, 30/60 fps, then cut.
- [ ] Voiceover: one take per shot; captions for the key numbers.
- [ ] Export and check duration <= 2:59 before uploading.
- [ ] Upload public to YouTube with a title and description linking the repo.

## Thumbnail idea

Dark background, the red inversion band on a thread lane, big text: **"3.7 ms > 3 ms"**, subtitle "why your RT thread was late".

## Notes

- The demo numbers come from the synthetic samples until real QNX captures replace them; if the real numbers
  differ, update the report and the script together (never re-use stale numbers in the video).
- Keep the QNX footage visible early - it proves the project runs on the platform.
