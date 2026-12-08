"""Command-line interface for Deadline Doctor."""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path

from . import __version__, synth
from .analyzer import analyze
from .model import Analysis
from .parser import parse_file, parse_text
from .report import compare_context, episode_detail, job_detail, render_report


def _load_rules(path: str | None) -> dict:
    if not path:
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _print_summary(analysis: Analysis) -> None:
    print(f"trace:      {analysis.trace_path}")
    print(f"threads:    {len(analysis.threads)}")
    print(f"jobs:       {len(analysis.jobs)}")
    print(f"misses:     {len(analysis.misses)}")
    print(f"worst:      {analysis.worst_response_us:,.0f} us")
    print(f"inversions: {len(analysis.inversions)} episode(s), {analysis.inversion_us:,.0f} us")
    for job in analysis.misses[:8]:
        print(f"  MISS {job.thread} '{job.name}': {job.response_us:,.0f} us > {job.deadline_us:,.0f} us")
    if len(analysis.misses) > 8:
        print(f"  ... {len(analysis.misses) - 8} more miss(es)")
    for episode in analysis.inversions[:5]:
        print(f"  EPISODE {episode.victim}: blocked {episode.blocked_us:,.0f} us "
              f"({episode.classification}, interference {episode.interference_us:,.0f} us)")
    if len(analysis.inversions) > 5:
        print(f"  ... {len(analysis.inversions) - 5} more episode(s)")


def _write_json(analysis: Analysis, path: str) -> None:
    Path(path).write_text(json.dumps(analysis.to_dict(), indent=2), encoding="utf-8")


def cmd_analyze(args: argparse.Namespace) -> int:
    rules = _load_rules(args.rules)
    analysis = analyze(parse_file(args.trace), rules, str(args.trace))
    render_report(analysis, args.out)
    if args.json:
        _write_json(analysis, args.json)
    _print_summary(analysis)
    print(f"report: {args.out}")
    if args.open:
        webbrowser.open(Path(args.out).resolve().as_uri())
    return 1 if analysis.misses else 0


def cmd_compare(args: argparse.Namespace) -> int:
    rules = _load_rules(args.rules)
    before = analyze(parse_file(args.before), rules, str(args.before))
    after = analyze(parse_file(args.after), rules, str(args.after))
    out = args.out or "deadline-compare.html"
    # The body shows the before trace: that is where the diagnosis and the
    # projected fix live. The header shows the before -> after delta.
    render_report(before, out, compare=compare_context(before, after))
    print(f"before: misses={len(before.misses)} worst={before.worst_response_us:,.0f} us "
          f"inversion={before.inversion_us:,.0f} us")
    print(f"after:  misses={len(after.misses)} worst={after.worst_response_us:,.0f} us "
          f"inversion={after.inversion_us:,.0f} us")
    print(f"report: {out}")
    if args.open:
        webbrowser.open(Path(out).resolve().as_uri())
    return 1 if after.misses else 0


def cmd_demo(args: argparse.Namespace) -> int:
    rules = synth.rules()
    before = analyze(parse_text(synth.generate("sem")), rules, "synthetic/semaphore")
    after = analyze(parse_text(synth.generate("pi")), rules, "synthetic/priority-inheritance")
    out = args.out or "deadline-demo.html"
    render_report(before, out, compare=compare_context(before, after))
    print("demo: semaphore variant vs priority-inheritance variant")
    print(f"  sem: misses={len(before.misses)} worst={before.worst_response_us:,.0f} us "
          f"inversion={before.inversion_us:,.0f} us")
    print(f"  pi:  misses={len(after.misses)} worst={after.worst_response_us:,.0f} us "
          f"inversion={after.inversion_us:,.0f} us")
    print(f"report: {out}")
    if args.open:
        webbrowser.open(Path(out).resolve().as_uri())
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    rules = _load_rules(args.rules)
    analysis = analyze(parse_file(args.trace), rules, str(args.trace))
    matches = [job for job in analysis.jobs if job.name == args.job or job.thread.endswith("/" + args.job)]
    if not matches:
        print(f"no job named '{args.job}' (found: {', '.join(sorted({job.name for job in analysis.jobs}))})")
        return 2
    for job in matches:
        print(job_detail(job))
        for episode in analysis.inversions:
            if episode.victim == job.thread and job.release_us <= episode.start_us <= job.end_us:
                print("  " + episode_detail(episode).replace("\n", "\n  "))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dd",
        description="Deadline Doctor: diagnose QNX real-time deadline misses from kernel traces.",
    )
    parser.add_argument("--version", action="version", version=f"deadline-doctor {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyze", help="analyze one trace and write an HTML report")
    p.add_argument("trace")
    p.add_argument("--rules", help="JSON rules file (deadlines per thread)")
    p.add_argument("--out", default="deadline-report.html")
    p.add_argument("--json", help="also write the analysis as JSON")
    p.add_argument("--open", action="store_true", help="open the report in a browser")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("compare", help="compare two traces (before/after)")
    p.add_argument("before")
    p.add_argument("after")
    p.add_argument("--rules")
    p.add_argument("--out")
    p.add_argument("--open", action="store_true")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("demo", help="run the full pipeline on synthetic traces (no QNX needed)")
    p.add_argument("--out")
    p.add_argument("--open", action="store_true")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("explain", help="print details for one job")
    p.add_argument("trace")
    p.add_argument("--job", required=True)
    p.add_argument("--rules")
    p.set_defaults(func=cmd_explain)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
