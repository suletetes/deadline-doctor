"""HTML report rendering: a self-contained page with an SVG timeline."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

import jinja2
from markupsafe import Markup

from . import __version__
from .model import Analysis, InversionEpisode, Job

TEMPLATE_DIR = Path(__file__).parent / "templates"

STATE_COLORS: dict[tuple[str, str | None], str] = {
    ("RUN", None): "#34d399",
    ("RDY", None): "#fbbf24",
    ("BLK", "sem"): "#f87171",
    ("BLK", "mutex"): "#f87171",
    ("BLK", "condvar"): "#f87171",
    ("BLK", "receive"): "#a78bfa",
    ("BLK", "reply"): "#a78bfa",
    ("BLK", "send"): "#a78bfa",
    ("BLK", "sleep"): "#64748b",
    ("BLK", "interrupt"): "#fb923c",
    ("STOP", None): "#94a3b8",
}
DEFAULT_COLOR = "#475569"


def _color(state: str, reason: str | None) -> str:
    return STATE_COLORS.get((state, reason), STATE_COLORS.get((state, None), DEFAULT_COLOR))


def _nice_step(duration_us: float, target_ticks: int = 6) -> float:
    raw = max(duration_us / max(1, target_ticks), 1.0)
    for step in (100, 200, 500, 1000, 2000, 5000, 10_000, 20_000, 50_000, 100_000):
        if step >= raw:
            return float(step)
    return 1_000_000.0


def gantt_svg(analysis: Analysis, width: int = 1120, lane_h: int = 26) -> str:
    """Render thread state intervals as a compact SVG Gantt chart."""
    intervals = analysis.intervals
    threads: list[str] = []
    for interval in intervals:
        if interval.thread not in threads:
            threads.append(interval.thread)
    if not threads:
        return "<svg width='10' height='10'></svg>"

    margin_left, margin_top, margin_bottom, margin_right = 190, 30, 26, 24
    plot_w = width - margin_left - margin_right
    height = margin_top + lane_h * len(threads) + margin_bottom
    duration = max(analysis.duration_us, 1.0)

    def x(time_us: float) -> float:
        return margin_left + (time_us / duration) * plot_w

    parts: list[str] = [
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' "
        f"width='100%' role='img' aria-label='Thread state timeline'>",
        f"<rect x='0' y='0' width='{width}' height='{height}' fill='#0b1220' rx='8'/>",
    ]

    # Time grid + axis labels.
    step = _nice_step(duration)
    tick = 0.0
    while tick <= duration + 1e-6:
        px = x(tick)
        parts.append(
            f"<line x1='{px:.1f}' y1='{margin_top - 6}' x2='{px:.1f}' "
            f"y2='{height - margin_bottom + 2}' stroke='#1f2937' stroke-width='1'/>"
        )
        label = f"{tick / 1000:g} ms" if duration >= 2000 else f"{tick:g} us"
        parts.append(
            f"<text x='{px:.1f}' y='{margin_top - 12}' fill='#94a3b8' font-size='10' "
            f"text-anchor='middle' font-family='ui-monospace, Consolas, monospace'>{label}</text>"
        )
        tick += step

    for lane, thread in enumerate(threads):
        y = margin_top + lane * lane_h
        parts.append(
            f"<text x='{margin_left - 12}' y='{y + lane_h / 2 + 4:.1f}' fill='#e5e7eb' "
            f"font-size='11' text-anchor='end' font-family='ui-monospace, Consolas, monospace'>"
            f"{html.escape(thread)}</text>"
        )
        parts.append(
            f"<rect x='{margin_left}' y='{y + 4}' width='{plot_w}' height='{lane_h - 8}' "
            f"fill='#111827' rx='3'/>"
        )
        for interval in intervals:
            if interval.thread != thread or interval.duration_us <= 0:
                continue
            left = x(interval.start_us)
            right = x(interval.end_us)
            if right - left < 0.5:
                continue
            parts.append(
                f"<rect x='{left:.1f}' y='{y + 6}' width='{right - left:.1f}' "
                f"height='{lane_h - 12}' fill='{_color(interval.state, interval.reason)}' rx='2'>"
                f"<title>{html.escape(thread)} {interval.state}"
                f"{' ' + interval.reason if interval.reason else ''} "
                f"{interval.start_us:,.0f}-{interval.end_us:,.0f} us</title></rect>"
            )

    # Inversion bands on the victim lane.
    for episode in analysis.inversions:
        if episode.victim not in threads:
            continue
        lane = threads.index(episode.victim)
        y = margin_top + lane * lane_h
        left, right = x(episode.start_us), x(episode.end_us)
        stroke = "#ef4444" if episode.classification == "inversion" else "#38bdf8"
        parts.append(
            f"<rect x='{left:.1f}' y='{y + 4}' width='{max(1.0, right - left):.1f}' "
            f"height='{lane_h - 8}' fill='none' stroke='{stroke}' stroke-width='1.5' "
            f"stroke-dasharray='4 3' rx='3'/>"
        )

    parts.append("</svg>")
    return "".join(parts)


def summary(analysis: Analysis) -> dict[str, float]:
    return {
        "jobs": len(analysis.jobs),
        "misses": len(analysis.misses),
        "worst_us": analysis.worst_response_us,
        "inversion_us": analysis.inversion_us,
        "episodes": len(analysis.inversions),
        "duration_us": analysis.duration_us,
    }


def _worst_by_thread(analysis: Analysis) -> dict[str, float]:
    worst: dict[str, float] = {}
    for job in analysis.jobs:
        worst[job.thread] = max(worst.get(job.thread, 0.0), job.response_us)
    return worst


def compare_context(before: Analysis, after: Analysis) -> dict:
    b_sum, a_sum = summary(before), summary(after)
    threads = sorted(set(_worst_by_thread(before)) | set(_worst_by_thread(after)))
    b_worst, a_worst = _worst_by_thread(before), _worst_by_thread(after)
    rows = [
        {
            "thread": thread,
            "before": b_worst.get(thread),
            "after": a_worst.get(thread),
            "delta": (a_worst.get(thread, 0.0) - b_worst.get(thread, 0.0))
            if thread in b_worst and thread in a_worst
            else None,
        }
        for thread in threads
    ]
    return {
        "before": b_sum,
        "after": a_sum,
        "misses_delta": a_sum["misses"] - b_sum["misses"],
        "worst_delta": a_sum["worst_us"] - b_sum["worst_us"],
        "inversion_delta": a_sum["inversion_us"] - b_sum["inversion_us"],
        "rows": rows,
        "before_path": before.trace_path,
        "after_path": after.trace_path,
    }


def _environment() -> jinja2.Environment:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=True,
    )
    env.filters["us"] = lambda value: f"{value:,.0f} us"
    env.filters["ms"] = lambda value: f"{value / 1000:,.2f} ms"
    return env


def render_report(
    analysis: Analysis,
    out_path: str | Path | None = None,
    compare: dict | None = None,
) -> str:
    env = _environment()
    template = env.get_template("report.html.j2")
    document = template.render(
        mode="compare" if compare else "single",
        analysis=analysis,
        summary=summary(analysis),
        gantt=Markup(gantt_svg(analysis)),
        misses=analysis.misses,
        inversions=analysis.inversions,
        recommendations=analysis.recommendations,
        warnings=analysis.warnings,
        compare=compare,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        version=__version__,
    )
    if out_path is not None:
        Path(out_path).write_text(document, encoding="utf-8")
    return document


def job_detail(job: Job) -> str:
    blocked = ", ".join(f"{reason} {value:,.0f} us" for reason, value in job.blocked_us.items())
    return (
        f"{job.thread} job '{job.name}' release={job.release_us:,.0f} us "
        f"response={job.response_us:,.0f} us deadline="
        f"{job.deadline_us:,.0f} us missed={job.missed}\n"
        f"  ready latency={job.ready_latency_us:,.0f} us exec={job.exec_us:,.0f} us "
        f"preempted={job.preempted_us:,.0f} us\n"
        f"  blocked: {blocked or 'none'}"
    )


def episode_detail(episode: InversionEpisode) -> str:
    interferers = ", ".join(f"{name} {value:,.0f} us" for name, value in episode.interferers_us.items())
    return (
        f"{episode.victim} blocked {episode.blocked_us:,.0f} us on "
        f"{episode.holder or 'unknown holder'} ({episode.classification})\n"
        f"  interferers: {interferers or 'none'}"
    )
