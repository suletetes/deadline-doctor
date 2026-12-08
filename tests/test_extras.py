import tempfile
import unittest
from pathlib import Path

from dd import synth
from dd.analyzer import analyze
from dd.cli import main
from dd.parser import parse_text
from dd.report import compare_context, render_report


def run(variant: str):
    return analyze(parse_text(synth.generate(variant)), synth.rules(), f"synthetic/{variant}")


class ExtrasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sem = run("sem")
        cls.pi = run("pi")

    def test_ready_wait_detected(self):
        waits = self.sem.ready_waits
        self.assertTrue(waits)
        self.assertEqual(waits[0].thread, "inversion/L")
        self.assertAlmostEqual(waits[0].duration_us, 2900.0, delta=1.0)

    def test_fallback_jobs_without_markers(self):
        trace = (
            "TRACEPRINTER version 1.02\n"
            "  TRACE_CYCLES_PER_SEC:: 1000000\n"
            " -- KERNEL EVENTS --\n"
            "t:0x0 CPU:00 PROCESS :PROCCREATE_NAME\n"
            "                       pid:7\n"
            "                      name:./fallback\n"
            "t:0x0 CPU:00 PROCESS :PROCTHREAD_NAME\n"
            "                       pid:7\n"
            "                       tid:1\n"
            "                      name:W\n"
            "t:0x0 CPU:00 THREAD  :THCREATE      pid:7 tid:1\n"
            "t:0x0 CPU:00 THREAD  :THRUNNING     pid:7 tid:1\n"
            "t:0x64 CPU:00 THREAD  :THNANOSLEEP   pid:7 tid:1\n"
            "t:0x3E8 CPU:00 THREAD  :THREADY       pid:7 tid:1\n"
            "t:0x3E8 CPU:00 THREAD  :THRUNNING     pid:7 tid:1\n"
            "t:0x44C CPU:00 THREAD  :THNANOSLEEP   pid:7 tid:1\n"
        )
        analysis = analyze(parse_text(trace), {}, "fallback")
        self.assertTrue(analysis.jobs)
        self.assertTrue(all(job.end_us > job.release_us for job in analysis.jobs))
        self.assertTrue(any("heuristic" in warning for warning in analysis.warnings))

    def test_report_single_and_compare(self):
        with tempfile.TemporaryDirectory() as tmp:
            single = Path(tmp) / "single.html"
            render_report(self.sem, single)
            html = single.read_text(encoding="utf-8")
            self.assertIn("<svg", html)
            self.assertIn("Deadline misses detected", html)

            compare = Path(tmp) / "compare.html"
            render_report(self.sem, compare, compare=compare_context(self.sem, self.pi))
            html = compare.read_text(encoding="utf-8")
            self.assertIn("Before / after diagnosis", html)
            self.assertIn("Priority inversion:", html)

    def test_cli_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "demo.html"
            self.assertEqual(main(["demo", "--out", str(out)]), 0)
            self.assertTrue(out.exists())

    def test_cli_exit_code_on_miss(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp) / "sem.trace.txt"
            rules = Path(tmp) / "rules.json"
            trace.write_text(synth.generate("sem"), encoding="utf-8")
            import json

            rules.write_text(json.dumps(synth.rules()), encoding="utf-8")
            code = main(
                ["analyze", str(trace), "--rules", str(rules), "--out", str(Path(tmp) / "r.html")]
            )
            self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
