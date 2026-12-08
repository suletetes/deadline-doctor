"""Analysis engine: thread timelines, jobs, deadline misses, inversion episodes."""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass

from .model import (
    Analysis,
    InversionEpisode,
    Interval,
    Job,
    KernelKey,
    ReadyWait,
    Recommendation,
)
from .parser import ParsedTrace
from .simulate import project_priority_inheritance, project_sporadic_cap

# Trace thread events -> (state, blocking reason)
STATE_MAP: dict[str, tuple[str, str | None]] = {
    "THRUNNING": ("RUN", None),
    "THREADY": ("RDY", None),
    "THMUTEX": ("BLK", "mutex"),
    "THSEM": ("BLK", "sem"),
    "THCONDVAR": ("BLK", "condvar"),
    "THRECEIVE": ("BLK", "receive"),
    "THREPLY": ("BLK", "reply"),
    "THSEND": ("BLK", "send"),
    "THNANOSLEEP": ("BLK", "sleep"),
    "THWAITTHREAD": ("BLK", "thread"),
    "THSIGWAITINFO": ("BLK", "sigwait"),
    "THINTR": ("BLK", "interrupt"),
    "THSTOPPED": ("STOP", None),
    "THCONT": ("RDY", None),
    "THDEAD": ("DEAD", None),
}

# A thread blocked in these states is waiting on someone else's work.
# 'receive' is deliberately excluded: a server waiting for its next request is
# idle, not blocked. Client-side 'send'/'reply' are real waits.
LOCK_REASONS = {"sem", "mutex", "condvar", "send", "reply"}

MARKER_RE = re.compile(r"\b(JOB_BEGIN|JOB_END|LOCK_BEGIN|LOCK_END)\b(?:\s+(\S+))?")


def _overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


class Names:
    """Maps kernel (pid, tid) to human-readable process/thread names."""

    def __init__(self) -> None:
        self.processes: dict[int, str] = {}
        self.threads: dict[KernelKey, str] = {}

    def display(self, key: KernelKey) -> str:
        process = self.processes.get(key[0], f"pid{key[0]}")
        thread = self.threads.get(key)
        return f"{process}/{thread}" if thread else f"{process}/tid{key[1]}"


@dataclass
class Marker:
    time_us: float
    kind: str  # JOB_BEGIN | JOB_END | LOCK_BEGIN | LOCK_END
    arg: str
    key: KernelKey


def _collect_names(parsed: ParsedTrace) -> Names:
    names = Names()
    for event in parsed.events:
        if event.cls != "PROCESS":
            continue
        pid = event.pid
        if pid is None:
            continue
        if event.event == "PROCCREATE_NAME" and "name" in event.params:
            names.processes[pid] = event.params["name"].lstrip("./")
        elif event.event == "PROCTHREAD_NAME" and event.tid is not None and "name" in event.params:
            names.threads[(pid, event.tid)] = event.params["name"]
    return names


def _build_intervals(
    parsed: ParsedTrace, names: Names
) -> tuple[dict[KernelKey, list[Interval]], Counter, list[str]]:
    intervals: dict[KernelKey, list[Interval]] = defaultdict(list)
    open_iv: dict[KernelKey, Interval] = {}
    priority: dict[KernelKey, int] = {}
    unknown: Counter = Counter()
    warnings: list[str] = []
    last_time = 0.0

    for event in parsed.events:
        last_time = max(last_time, event.time_us)
        if event.cls != "THREAD":
            continue
        key = event.key
        if key is None:
            continue
        # Close the previous interval for this thread.
        previous = open_iv.pop(key, None)
        if previous is not None:
            previous.end_us = max(event.time_us, previous.start_us)
            intervals[key].append(previous)

        mapped = STATE_MAP.get(event.event)
        if mapped is None:
            unknown[event.event] += 1
            continue
        state, reason = mapped
        if state == "DEAD":
            continue
        prio = event.int_param("priority")
        if prio is not None:
            priority[key] = prio
        open_iv[key] = Interval(
            key=key,
            thread=names.display(key),
            state=state,
            reason=reason,
            start_us=event.time_us,
            end_us=event.time_us,
            priority=priority.get(key, 0),
            cpu=event.cpu,
        )

    for key, interval in open_iv.items():
        interval.end_us = max(last_time, interval.start_us)
        intervals[key].append(interval)

    if unknown:
        detail = ", ".join(f"{name}x{count}" for name, count in unknown.most_common(8))
        warnings.append(f"ignored unknown thread events: {detail}")
    return intervals, unknown, warnings


def _collect_markers(parsed: ParsedTrace, run_index: dict[int, tuple[list[float], list[Interval]]]) -> list[Marker]:
    markers: list[Marker] = []
    for event in parsed.events:
        text = _user_event_text(event)
        candidates = list(event.params.values())
        if event.cls == "USER":
            candidates.append(event.event)
        if text:
            candidates.append(text)
        matched = None
        for candidate in candidates:
            matched = MARKER_RE.search(candidate)
            if matched:
                break
        if not matched:
            continue
        key = event.key
        if key is None:
            # USREVENT lines carry no pid/tid: attribute to the thread that
            # was running on that CPU when the marker was emitted.
            key = _thread_at(run_index, event.time_us, event.cpu)
        if key is None:
            continue
        markers.append(Marker(event.time_us, matched.group(1), re.sub(r"[^A-Za-z0-9_]+$", "", matched.group(2) or ""), key))
    return markers


def _user_event_text(event) -> str | None:
    """Recover a user event string.

    traceprinter prints ``STR:"text"`` for most user events but sometimes only
    the raw payload words (``d0``, ``d1``, ...). Decode those as little-endian
    bytes up to the NUL terminator.
    """
    if "STR" in event.params:
        return event.params["STR"].strip().strip('"').rstrip(',').rstrip('"')
    words: list[int] = []
    for name in ("d0", "d1", "d2", "d3"):
        if name not in event.params:
            break
        try:
            words.append(int(event.params[name], 0))
        except ValueError:
            return None
    if not words:
        return None
    data = b"".join(word.to_bytes(4, "little") for word in words)
    return data.split(b"\x00")[0].decode("ascii", "replace") or None


def _build_run_index(intervals: dict[KernelKey, list[Interval]]) -> dict[int, tuple[list[float], list[Interval]]]:
    """RUN intervals per CPU, sorted by start time (disjoint per CPU)."""
    by_cpu: dict[int, list[Interval]] = defaultdict(list)
    for thread_intervals in intervals.values():
        for interval in thread_intervals:
            if interval.state == "RUN" and interval.end_us > interval.start_us:
                by_cpu[interval.cpu].append(interval)
    index: dict[int, tuple[list[float], list[Interval]]] = {}
    for cpu, cpu_intervals in by_cpu.items():
        cpu_intervals.sort(key=lambda interval: interval.start_us)
        index[cpu] = ([interval.start_us for interval in cpu_intervals], cpu_intervals)
    return index


def _thread_at(run_index: dict[int, tuple[list[float], list[Interval]]], time_us: float, cpu: int) -> KernelKey | None:
    starts, cpu_intervals = run_index.get(cpu, ([], []))
    position = bisect_right(starts, time_us) - 1
    while position >= 0:
        interval = cpu_intervals[position]
        if interval.end_us > time_us:
            return interval.key
        break
    return None


def _lock_intervals(markers: list[Marker]) -> list[tuple[KernelKey, float, float]]:
    open_locks: dict[KernelKey, float] = {}
    locks: list[tuple[KernelKey, float, float]] = []
    for marker in markers:
        if marker.kind == "LOCK_BEGIN":
            open_locks[marker.key] = marker.time_us
        elif marker.kind == "LOCK_END" and marker.key in open_locks:
            locks.append((marker.key, open_locks.pop(marker.key), marker.time_us))
    return locks


def _build_jobs(
    markers: list[Marker],
    intervals: dict[KernelKey, list[Interval]],
    names: Names,
    rules: dict,
    warnings: list[str],
) -> list[Job]:
    open_jobs: dict[tuple[KernelKey, str], float] = {}
    jobs: list[Job] = []
    for marker in markers:
        slot = (marker.key, marker.arg)
        if marker.kind == "JOB_BEGIN":
            open_jobs[slot] = marker.time_us
        elif marker.kind == "JOB_END" and slot in open_jobs:
            release = open_jobs.pop(slot)
            jobs.append(
                _make_job(
                    names.display(marker.key),
                    marker.arg,
                    release,
                    marker.time_us,
                    intervals.get(marker.key, []),
                    rules,
                )
            )
    for (key, arg), release in open_jobs.items():
        warnings.append(f"unterminated job '{arg}' on {names.display(key)} (no JOB_END)")
    jobs.sort(key=lambda job: (job.release_us, job.thread))
    return jobs


def _fallback_jobs(
    intervals: dict[KernelKey, list[Interval]],
    names: Names,
    rules: dict,
    warnings: list[str],
) -> list[Job]:
    """Heuristic jobs for traces without any user markers.

    A job is assumed to be released when a sleeping/receiving thread wakes and
    to complete when it next sleeps or blocks on a message.
    """
    warnings.append(
        "no JOB_BEGIN/JOB_END markers found; using heuristic job boundaries "
        "(instrument the workload for precise results)"
    )
    jobs: list[Job] = []
    for key, thread_intervals in intervals.items():
        release: float | None = None
        for interval in thread_intervals:
            if interval.state == "RUN" and release is None:
                release = interval.start_us
            elif interval.state == "BLK" and interval.reason in ("sleep", "receive", "reply"):
                if release is not None:
                    jobs.append(
                        _make_job(
                            names.display(key), "job", release, interval.start_us,
                            thread_intervals, rules,
                        )
                    )
                release = interval.end_us
    jobs.sort(key=lambda job: (job.release_us, job.thread))
    return jobs


def _find_ready_waits(
    intervals: dict[KernelKey, list[Interval]], rules: dict
) -> list[ReadyWait]:
    """Runnable threads that got no CPU for longer than the threshold."""
    threshold_us = float(rules.get("thresholds", {}).get("starvation_ms", 0)) * 1000.0
    if threshold_us <= 0:
        return []
    waits = [
        ReadyWait(
            thread=interval.thread,
            start_us=interval.start_us,
            end_us=interval.end_us,
            priority=interval.priority,
        )
        for thread_intervals in intervals.values()
        for interval in thread_intervals
        if interval.state == "RDY" and interval.duration_us >= threshold_us
    ]
    waits.sort(key=lambda wait: wait.duration_us, reverse=True)
    return waits


def _job_metrics(
    release: float, end: float, intervals: list[Interval]
) -> tuple[float | None, float, dict[str, float]]:
    exec_us = 0.0
    blocked: dict[str, float] = defaultdict(float)
    first_run: float | None = None
    for interval in intervals:
        overlap = _overlap(interval.start_us, interval.end_us, release, end)
        if overlap <= 0:
            continue
        if interval.state == "RUN":
            exec_us += overlap
            if first_run is None or interval.start_us < first_run:
                first_run = max(interval.start_us, release)
        elif interval.state == "BLK":
            blocked[interval.reason or "other"] += overlap
    return first_run, exec_us, dict(blocked)


def _make_job(
    thread: str,
    name: str,
    release: float,
    end: float,
    intervals: list[Interval],
    rules: dict,
) -> Job:
    first_run, exec_us, blocked = _job_metrics(release, end, intervals)
    response = max(0.0, end - release)
    rule = _match_rule(thread, rules)
    deadline_us = None
    if rule and rule.get("deadline_ms") is not None:
        deadline_us = float(rule["deadline_ms"]) * 1000.0
    return Job(
        thread=thread,
        name=name,
        release_us=release,
        end_us=end,
        start_us=first_run,
        response_us=response,
        ready_latency_us=(first_run - release) if first_run is not None else response,
        exec_us=exec_us,
        blocked_us=blocked,
        preempted_us=max(0.0, response - exec_us - sum(blocked.values())),
        deadline_us=deadline_us,
        missed=deadline_us is not None and response > deadline_us,
    )


def _match_rule(thread: str, rules: dict) -> dict | None:
    for rule in rules.get("threads", []):
        pattern = rule.get("match")
        if not pattern:
            continue
        try:
            if re.search(pattern, thread):
                return rule
        except re.error as error:
            raise ValueError(f"invalid regex in rules '{pattern}': {error}") from error
    return None


def _priority_at(intervals: list[Interval], time_us: float) -> int | None:
    for interval in intervals:
        if interval.start_us <= time_us < interval.end_us:
            return interval.priority
    if intervals:
        return intervals[-1].priority
    return None


def _find_inversions(
    intervals: dict[KernelKey, list[Interval]],
    locks: list[tuple[KernelKey, float, float]],
    rules: dict,
    run_index: dict[int, tuple[list[float], list[Interval]]],
) -> list[InversionEpisode]:
    min_block_us = float(rules.get("thresholds", {}).get("inversion_ms", 0)) * 1000.0
    episodes: list[InversionEpisode] = []
    for victim_key, victim_intervals in intervals.items():
        for blocked_iv in victim_intervals:
            if blocked_iv.state != "BLK" or blocked_iv.reason not in LOCK_REASONS:
                continue
            start, end = blocked_iv.start_us, blocked_iv.end_us
            if end - start <= 0:
                continue
            holder: tuple[KernelKey, float, float] | None = None
            for lock_key, lock_start, lock_end in locks:
                if lock_key == victim_key:
                    continue
                if lock_start <= start < lock_end:
                    if holder is None or lock_start > holder[1]:
                        holder = (lock_key, lock_start, lock_end)
            if holder is None:
                # A server may take its lock just after the client blocks
                # (receive -> process). Use the lock with the largest overlap.
                best_overlap = 0.0
                for lock_key, lock_start, lock_end in locks:
                    if lock_key == victim_key:
                        continue
                    overlap = _overlap(lock_start, lock_end, start, end)
                    if overlap > best_overlap:
                        best_overlap = overlap
                        holder = (lock_key, lock_start, lock_end)
            if holder is None:
                # No lock evidence: do not attribute interference to anyone.
                continue
            holder_key = holder[0]
            # The victim wakes when the holder releases, so the lock must end
            # at the end of the wait (small tolerance for event ordering), and
            # must cover most of it.
            tolerance = max(50.0, 0.05 * (end - start))
            if abs(holder[2] - end) > tolerance:
                continue
            if _overlap(holder[1], holder[2], start, end) < 0.5 * (end - start):
                continue
            holder_prio = _priority_at(intervals.get(holder_key, []), start)
            victim_prio = blocked_iv.priority

            interferers: dict[str, float] = defaultdict(float)
            starts, cpu_intervals = run_index.get(blocked_iv.cpu, ([], []))
            position = bisect_left(starts, start)
            if position > 0:
                position -= 1  # interval that started just before the block
            while position < len(cpu_intervals) and starts[position] < end:
                other = cpu_intervals[position]
                position += 1
                if other.key in (victim_key, holder_key):
                    continue
                overlap = _overlap(other.start_us, other.end_us, start, end)
                if overlap <= 0:
                    continue
                if holder_prio is not None:
                    if not (holder_prio < other.priority < victim_prio):
                        continue
                elif not (other.priority < victim_prio):
                    continue
                interferers[other.thread] += overlap

            boosted = False
            if holder_key is not None:
                for interval in intervals.get(holder_key, []):
                    if _overlap(interval.start_us, interval.end_us, start, end) > 0:
                        if interval.state in ("RUN", "RDY") and interval.priority >= victim_prio:
                            boosted = True
                            break

            blocked_us = end - start
            interference = sum(interferers.values())
            if interference < min_block_us and blocked_us < min_block_us:
                continue
            if holder_key is None:
                classification = "unknown-holder"
            elif boosted:
                classification = "prevented-by-pi"
            elif interference > 0:
                classification = "inversion"
            else:
                classification = "inversion"
            episodes.append(
                InversionEpisode(
                    victim=blocked_iv.thread,
                    victim_priority=victim_prio,
                    holder=intervals[holder_key][0].thread if holder_key else None,
                    holder_priority=holder_prio,
                    start_us=start,
                    end_us=end,
                    blocked_us=blocked_us,
                    interferers_us=dict(interferers),
                    classification=classification,
                )
            )
    episodes.sort(key=lambda ep: ep.interference_us, reverse=True)
    return episodes


def _job_for_episode(jobs: list[Job], episode: InversionEpisode) -> Job | None:
    for job in jobs:
        if job.thread == episode.victim and job.release_us <= episode.start_us <= job.end_us:
            return job
    return None


def _recommend(
    jobs: list[Job],
    episodes: list[InversionEpisode],
    intervals: dict[KernelKey, list[Interval]],
    locks: list[tuple[KernelKey, float, float]],
    ready_waits: list[ReadyWait],
    rules: dict,
    warnings: list[str],
) -> list[Recommendation]:
    recs: list[Recommendation] = []
    severity_cfg = rules.get("severity", {})
    inversion_severity = severity_cfg.get("inversion", "high")
    miss_severity = severity_cfg.get("miss", "high")
    inversions = [ep for ep in episodes if ep.classification == "inversion"]
    for episode in inversions[:3]:
        job = _job_for_episode(jobs, episode)
        lock = next(
            ((key, start, end) for key, start, end in locks if start <= episode.start_us < end),
            None,
        )
        gain = project_priority_inheritance(episode, job, lock, intervals)
        projected = job.response_us - gain if job is not None and gain is not None else None
        recs.append(
            Recommendation(
                severity=inversion_severity,
                title=f"Priority inversion: {episode.victim} waited {episode.blocked_us:,.0f} us",
                detail=(
                    f"While {episode.victim} (prio {episode.victim_priority}) was blocked, "
                    f"{episode.top_interferer or 'another thread'} ran for "
                    f"{episode.interference_us:,.0f} us even though "
                    f"{episode.holder or 'the lock holder'} (prio {episode.holder_priority}) "
                    f"held the resource. This is the classic priority-inversion pattern."
                ),
                action=(
                    "Use a mutex with PTHREAD_PRIO_INHERIT (the QNX default) instead of a "
                    "semaphore for this critical section, or raise the holder's priority."
                ),
                projected_gain_us=gain,
                projected_response_us=projected,
                confidence="high" if lock is not None else "medium",
            )
        )
    for episode in episodes:
        if episode.classification == "prevented-by-pi":
            recs.append(
                Recommendation(
                    severity="info",
                    title=f"Priority inheritance worked for {episode.victim}",
                    detail=(
                        f"The holder was boosted to the victim's priority and the wait was "
                        f"bounded to {episode.blocked_us:,.0f} us."
                    ),
                    action="Shorten the critical section or use PTHREAD_PRIO_PROTECT for a hard ceiling.",
                    projected_gain_us=None,
                    confidence="high",
                )
            )
            break
    misses = [job for job in jobs if job.missed]
    if misses:
        worst = max(misses, key=lambda job: job.response_us)
        recs.append(
            Recommendation(
                severity=miss_severity,
                title=f"{len(misses)} deadline miss(es); worst {worst.response_us:,.0f} us on {worst.thread}",
                detail=(
                    f"Deadline {worst.deadline_us:,.0f} us, response {worst.response_us:,.0f} us "
                    f"(exec {worst.exec_us:,.0f} us, blocked {sum(worst.blocked_us.values()):,.0f} us, "
                    f"preempted {worst.preempted_us:,.0f} us)."
                ),
                action=(
                    "Fix the inversion first, then re-check. Assign priorities rate-monotonically "
                    "(shorter period = higher priority) and consider SCHED_SPORADIC for CPU hogs."
                ),
                projected_gain_us=None,
                confidence="high",
            )
        )
    if inversions:
        top = max(
            (name for episode in inversions for name in episode.interferers_us),
            key=lambda name: sum(ep.interferers_us.get(name, 0) for ep in inversions),
            default=None,
        )
        if top:
            gain = project_sporadic_cap(top, inversions)
            recs.append(
                Recommendation(
                    severity="medium",
                    title=f"Contain the CPU hog: {top}",
                    detail=(
                        f"{top} accumulated the most interference during inversions. A "
                        "sporadic budget caps its run time while still allowing bursts."
                    ),
                    action="Run it with SCHED_SPORADIC: set sched_ss_init_budget and a low sched_ss_low_priority.",
                    projected_gain_us=gain,
                    confidence="medium",
                )
            )
    if ready_waits:
        top = ready_waits[0]
        recs.append(
            Recommendation(
                severity="low",
                title=f"Runnable but starved: {top.thread} waited {top.duration_us:,.0f} us without CPU",
                detail=(
                    "A thread in the READY state received no CPU for a long window. "
                    "Either a burst thread is monopolizing the CPU or the priority "
                    "assignment lets lower-priority work run first."
                ),
                action=(
                    "Review priorities (rate-monotonic: shorter period = higher priority) and cap "
                    "bursty threads with SCHED_SPORADIC (init budget + low priority)."
                ),
                projected_gain_us=None,
                confidence="medium",
            )
        )
    no_prio = [iv for ivs in intervals.values() for iv in ivs if iv.priority == 0]
    if no_prio:
        warnings.append(
            "no thread priorities in trace; capture with 'tracelogger -w' (wide mode) for inversion analysis"
        )
    return recs


def analyze(parsed: ParsedTrace, rules: dict | None = None, trace_path: str = "") -> Analysis:
    rules = rules or {}
    warnings = list(parsed.warnings)
    names = _collect_names(parsed)
    intervals, _unknown, interval_warnings = _build_intervals(parsed, names)
    warnings.extend(interval_warnings)
    run_index = _build_run_index(intervals)
    markers = _collect_markers(parsed, run_index)
    locks = _lock_intervals(markers)
    if markers:
        jobs = _build_jobs(markers, intervals, names, rules, warnings)
    else:
        jobs = _fallback_jobs(intervals, names, rules, warnings)
    episodes = _find_inversions(intervals, locks, rules, run_index)
    ready_waits = _find_ready_waits(intervals, rules)
    recommendations = _recommend(
        jobs, episodes, intervals, locks, ready_waits, rules, warnings
    )
    duration = max((event.time_us for event in parsed.events), default=0.0)
    threads: list[str] = []
    for key in intervals:
        display = names.display(key)
        if display not in threads:
            threads.append(display)
    return Analysis(
        trace_path=trace_path,
        header=parsed.header,
        duration_us=duration,
        threads=threads,
        jobs=jobs,
        inversions=episodes,
        recommendations=recommendations,
        warnings=warnings,
        intervals=[interval for intervals_ in intervals.values() for interval in intervals_],
        ready_waits=ready_waits,
    )
