"""What-if projections for the recommendations.

These are deliberately simple, trace-driven estimates. Every number is labeled
as an estimate in the report, together with the assumption it rests on.
"""

from __future__ import annotations

from .model import InversionEpisode, Interval, Job, KernelKey


def _overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


def remaining_critical_work_us(
    lock: tuple[KernelKey, float, float],
    blocked_start: float,
    intervals: dict[KernelKey, list[Interval]],
) -> float:
    """Estimate the holder's remaining work inside a critical section.

    Work is estimated as the holder's observed running time inside the lock
    interval. Remaining = total observed work - work done before the victim
    blocked. Assumption: the holder's work in this trace is representative.
    """
    holder_key, lock_start, lock_end = lock
    executed_total = 0.0
    executed_before = 0.0
    for interval in intervals.get(holder_key, []):
        if interval.state != "RUN":
            continue
        executed_total += _overlap(interval.start_us, interval.end_us, lock_start, lock_end)
        executed_before += _overlap(interval.start_us, interval.end_us, lock_start, blocked_start)
    return max(0.0, executed_total - executed_before)


def project_priority_inheritance(
    episode: InversionEpisode,
    job: Job | None,
    lock: tuple[KernelKey, float, float] | None,
    intervals: dict[KernelKey, list[Interval]],
) -> float | None:
    """Projected response-time gain if priority inheritance is used.

    With PI the holder runs at the victim's priority, so medium-priority
    interference disappears. The holder's remaining work still delays the
    victim. Gain = interference removed, bounded by the actual wait.
    """
    if job is None or lock is None:
        return episode.interference_us or None
    remaining = remaining_critical_work_us(lock, episode.start_us, intervals)
    projected = job.response_us - episode.blocked_us + remaining
    gain = max(0.0, job.response_us - projected)
    # Never promise more than the interference actually observed.
    return min(gain, episode.interference_us) if episode.interference_us else gain


def project_sporadic_cap(thread: str, episodes: list[InversionEpisode]) -> float | None:
    """Projected gain if ``thread`` is capped to a quarter of its observed run time."""
    observed = sum(ep.interferers_us.get(thread, 0.0) for ep in episodes)
    if observed <= 0:
        return None
    # Assumption: a sporadic budget caps the hog at ~25% of its observed burst.
    return observed * 0.75
