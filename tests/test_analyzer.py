import unittest

from dd import synth
from dd.analyzer import analyze
from dd.parser import parse_text


def run(variant: str):
    return analyze(parse_text(synth.generate(variant)), synth.rules(), f"synthetic/{variant}")


class AnalyzerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sem = run("sem")
        cls.pi = run("pi")

    def test_threads_named(self):
        self.assertIn("inversion/H", self.sem.threads)
        self.assertIn("inversion/M", self.sem.threads)
        self.assertIn("inversion/L", self.sem.threads)

    def test_three_h_jobs(self):
        jobs = [job for job in self.sem.jobs if job.thread == "inversion/H"]
        self.assertEqual(len(jobs), 3)

    def test_sem_variant_misses_deadline(self):
        self.assertEqual(len(self.sem.misses), 1)
        miss = self.sem.misses[0]
        self.assertEqual(miss.thread, "inversion/H")
        self.assertAlmostEqual(miss.response_us, 3700.0, delta=1.0)
        self.assertAlmostEqual(miss.deadline_us, 3000.0)

    def test_sem_variant_has_inversion(self):
        episodes = [ep for ep in self.sem.inversions if ep.classification == "inversion"]
        self.assertTrue(episodes)
        episode = episodes[0]
        self.assertEqual(episode.victim, "inversion/H")
        self.assertEqual(episode.holder, "inversion/L")
        self.assertEqual(episode.top_interferer, "inversion/M")
        self.assertAlmostEqual(episode.interference_us, 2900.0, delta=1.0)

    def test_pi_variant_passes(self):
        self.assertEqual(len(self.pi.misses), 0)
        self.assertAlmostEqual(self.pi.worst_response_us, 800.0, delta=1.0)

    def test_pi_variant_marked_prevented(self):
        classifications = {ep.classification for ep in self.pi.inversions}
        self.assertIn("prevented-by-pi", classifications)

    def test_recommendations(self):
        recs = self.sem.recommendations
        self.assertTrue(recs)
        self.assertTrue(any(rec.severity == "high" for rec in recs))
        self.assertTrue(any(rec.projected_gain_us for rec in recs))

    def test_json_serializable(self):
        data = self.sem.to_dict()
        self.assertEqual(data["summary"]["deadline_misses"], 1)
        self.assertAlmostEqual(data["summary"]["inversion_us"], 2900.0, delta=1.0)

    def test_server_inheritance_scenario(self):
        rules = {
            "threads": [{"match": r"server_demo/C$", "deadline_ms": 2.5}],
            "thresholds": {"inversion_ms": 0.1, "starvation_ms": 0.5},
        }
        bad = analyze(parse_text(synth.generate("server")), rules, "server/fixed-priority")
        good = analyze(parse_text(synth.generate("server-fixed")), rules, "server/inheriting")

        bad_episodes = [ep for ep in bad.inversions if ep.classification == "inversion"]
        self.assertTrue(bad_episodes)
        self.assertEqual(bad_episodes[0].holder, "server_demo/S")
        self.assertEqual(bad_episodes[0].top_interferer, "server_demo/M")
        self.assertAlmostEqual(bad_episodes[0].interference_us, 2700.0, delta=1.0)
        self.assertEqual(len(bad.misses), 1)

        self.assertTrue(any(ep.classification == "prevented-by-pi" for ep in good.inversions))
        self.assertEqual(len(good.misses), 0)


if __name__ == "__main__":
    unittest.main()
