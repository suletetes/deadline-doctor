#!/usr/bin/env python3
"""Generate all video scenes as SVG (1280x720), 10 scenes for the final cut.

Brand assets are reused (title, inversion diagram, architecture, end card).
The diagnosis scene is rendered from a REAL analysis of samples/sem.trace.txt,
so every number on screen is measured, never invented.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

OUT = ROOT / "docs" / "video" / "scenes"

MONO = "ui-monospace, Consolas, 'Liberation Mono', monospace"
SANS = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"

BG = "#0b1220"
TEXT = "#e5e7eb"
MUTED = "#94a3b8"
DIM = "#64748b"
GREEN = "#34d399"
RED = "#f87171"
AMBER = "#fbbf24"
BLUE = "#38bdf8"
VIOLET = "#a78bfa"


def terminal(title: str, lines: list[tuple[str, str, bool]], caption: str) -> str:
    body = []
    y = 160
    for text, color, bold in lines:
        weight = "700" if bold else "400"
        body.append(
            f'<text x="80" y="{y}" font-family="{MONO}" font-size="16.5" '
            f'fill="{color}" font-weight="{weight}">{escape(text)}</text>'
        )
        y += 30
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" role="img" aria-label="{escape(title)}">
  <rect width="1280" height="720" fill="{BG}"/>
  <rect x="50" y="70" width="1180" height="580" rx="14" fill="#0d1117" stroke="#263041"/>
  <rect x="50" y="70" width="1180" height="46" rx="14" fill="#111827"/>
  <rect x="50" y="100" width="1180" height="16" fill="#111827"/>
  <circle cx="80" cy="93" r="7" fill="{RED}"/>
  <circle cx="104" cy="93" r="7" fill="{AMBER}"/>
  <circle cx="128" cy="93" r="7" fill="{GREEN}"/>
  <text x="640" y="99" text-anchor="middle" font-family="{MONO}" font-size="14" fill="#8b98a9">{escape(title)}</text>
  {''.join(body)}
  <text x="80" y="628" font-family="{MONO}" font-size="12" fill="{DIM}">{escape(caption)}</text>
</svg>
"""


def events_scene() -> str:
    return terminal(
        "kernel events - one thread's story",
        [
            ("t:12.301  THREADY    H  priority:30", AMBER, False),
            ("t:12.305  THRUNNING  H  priority:30", GREEN, False),
            ("t:12.352  THSEM      H  priority:30   <- blocks on the lock", RED, False),
            ("t:12.401  THRUNNING  L  priority:10", GREEN, False),
            ("t:13.120  THREADY    L  priority:10   <- preempted", AMBER, False),
            ("t:13.121  THRUNNING  M  priority:20", GREEN, False),
            ("t:23.118  THRUNNING  L  priority:30   <- inherited H's priority", BLUE, False),
        ],
        "traceprinter output - ready (amber), running (green), blocked (red)",
    )


def diagnosis_scene() -> str:
    """Real numbers from the committed semaphore trace."""
    from dd.analyzer import analyze
    from dd.parser import parse_file

    rules = json.loads((ROOT / "samples" / "rules.json").read_text(encoding="utf-8"))
    analysis = analyze(parse_file(ROOT / "samples" / "sem.trace.txt"), rules, "samples/sem.trace.txt")
    worst = max(analysis.misses, key=lambda job: job.response_us)
    episodes = [ep for ep in analysis.inversions if ep.victim == worst.thread and ep.holder]
    episode = max(episodes, key=lambda ep: ep.interference_us)
    top, top_us = max(episode.interferers_us.items(), key=lambda item: item[1])
    blocked = sum(worst.blocked_us.values())

    return terminal(
        "dd explain - the diagnosis",
        [
            ("$ python -m dd explain samples\\sem.trace.txt --job H", BLUE, True),
            (f"{worst.thread}  response={worst.response_us:,.0f} us  deadline={worst.deadline_us:,.0f} us", TEXT, False),
            (f"  blocked: {blocked:,.0f} us", RED, False),
            (f"  EPISODE  {episode.victim} blocked on {episode.holder}", RED, False),
            (f"    interferers: {top} {top_us:,.0f} us", AMBER, False),
            ("", TEXT, False),
            ("RECOMMEND  use PTHREAD_PRIO_INHERIT instead of a semaphore", GREEN, True),
            ("WHY        the holder inherits H's priority and cannot be preempted", MUTED, False),
        ],
        "real output - every number comes from the QNX trace",
    )


def breadth() -> str:
    cards = [
        ("SCHED_SPORADIC", "cap a CPU hog without killing its bursts", AMBER),
        ("PRIORITY INHERITANCE", "bounded blocking, across server chains", BLUE),
        ("CODELAB", "from raw trace to verified fix, step by step", GREEN),
    ]
    parts = []
    for index, (head, sub, color) in enumerate(cards):
        x = 70 + index * 390
        parts.append(f'<rect x="{x}" y="300" width="350" height="200" rx="14" fill="#111827" stroke="#1f2937"/>')
        parts.append(f'<rect x="{x}" y="300" width="350" height="5" rx="2" fill="{color}"/>')
        parts.append(f'<text x="{x + 26}" y="360" font-family="{MONO}" font-size="17" font-weight="700" fill="{color}">{escape(head)}</text>')
        words = sub.split()
        line1, line2 = " ".join(words[:4]), " ".join(words[4:])
        parts.append(f'<text x="{x + 26}" y="400" font-family="{SANS}" font-size="18" fill="{TEXT}">{escape(line1)}</text>')
        if line2:
            parts.append(f'<text x="{x + 26}" y="426" font-family="{SANS}" font-size="18" fill="{TEXT}">{escape(line2)}</text>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" role="img" aria-label="What else the tool covers">
  <rect width="1280" height="720" fill="{BG}"/>
  <rect x="0" y="0" width="1280" height="6" fill="{VIOLET}"/>
  <text x="70" y="150" font-family="{SANS}" font-size="24" fill="{MUTED}">Beyond the semaphore demo</text>
  <text x="70" y="220" font-family="{SANS}" font-size="52" font-weight="800" fill="{TEXT}">One trace, many failure modes</text>
  {''.join(parts)}
  <text x="70" y="590" font-family="{MONO}" font-size="18" fill="{DIM}">github.com/suletetes/deadline-doctor</text>
  <text x="70" y="622" font-family="{MONO}" font-size="16" fill="{DIM}">codelab: docs/CODELAB.md</text>
</svg>
"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    scenes = {
        "03_events": events_scene(),
        "05_capture": terminal(
            "QNX target - capture (wide-mode trace)",
            [
                ("$ .\\scripts\\demo-session.ps1 -Variant sem", BLUE, True),
                ("=== capture 'sem' on QNX ===", DIM, False),
                ("build OK", MUTED, False),
                ("inversion: lock=sem seconds=4", TEXT, False),
                ("RESULT lock=sem jobs=799 misses=44 worst_us=11709", RED, True),
                ("-> samples\\sem.kev pulled back to the host", GREEN, False),
            ],
            "real output - QNX 8.0 in QEMU - 2026-12-08",
        ),
        "06_compare": terminal(
            "dd compare - semaphore vs priority inheritance",
            [
                ("$ python -m dd compare samples\\sem.trace.txt samples\\mutex-pi.trace.txt", BLUE, True),
                ("before: misses=44 worst=11,709 us inversion=367,374 us", RED, True),
                ("after:  misses=2  worst=6,799 us  inversion=0 us", GREEN, True),
                ("report: compare.html", DIM, False),
            ],
            "real output - the only change is the mutex protocol",
        ),
        "07_pi": terminal(
            "priority-inheritance run",
            [
                ("$ .\\scripts\\demo-session.ps1 -Variant mutex-pi", BLUE, True),
                ("inversion: lock=mutex-pi seconds=4", TEXT, False),
                ("RESULT lock=mutex-pi jobs=799 misses=2 worst_us=6798", GREEN, True),
                ("after: misses=2 worst=6,799 us inversion=0 us", GREEN, False),
            ],
            "inheritance bounds the wait by the critical section - not zero, but bounded",
        ),
        "08_chain": diagnosis_scene(),
        "09_breadth": breadth(),
    }
    for name, svg in scenes.items():
        (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")
        print("wrote", OUT / f"{name}.svg")


if __name__ == "__main__":
    main()
