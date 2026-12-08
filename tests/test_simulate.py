import unittest

from dd.model import Interval, InversionEpisode, Job
from dd.simulate import project_priority_inheritance, project_sporadic_cap, remaining_critical_work_us

L = (4097, 3)


class SimulateTest(unittest.TestCase):
    def setUp(self):
        self.intervals = {
            L: [
                Interval(L, "inversion/L", "RUN", None, 100.0, 1100.0, 10),
                Interval(L, "inversion/L", "RDY", None, 1100.0, 4000.0, 10),
                Interval(L, "inversion/L", "RUN", None, 4000.0, 4500.0, 10),
            ]
        }
        self.lock = (L, 100.0, 4500.0)
        self.episode = InversionEpisode(
            victim="inversion/H",
            victim_priority=30,
            holder="inversion/L",
            holder_priority=10,
            start_us=1050.0,
            end_us=4500.0,
            blocked_us=3450.0,
            interferers_us={"inversion/M": 2900.0},
        )
        self.job = Job(
            thread="inversion/H",
            name="H",
            release_us=1000.0,
            end_us=4700.0,
            start_us=1000.0,
            response_us=3700.0,
            ready_latency_us=0.0,
            exec_us=250.0,
            blocked_us={"sem": 3450.0},
            preempted_us=0.0,
            deadline_us=3000.0,
            missed=True,
        )

    def test_remaining_critical_work(self):
        # L ran 1000 us before H blocked at 1050 (950 us) and 500 us after.
        self.assertAlmostEqual(
            remaining_critical_work_us(self.lock, 1050.0, self.intervals), 550.0
        )

    def test_projected_pi_gain(self):
        gain = project_priority_inheritance(self.episode, self.job, self.lock, self.intervals)
        self.assertAlmostEqual(gain, 2900.0, delta=1.0)

    def test_sporadic_cap(self):
        gain = project_sporadic_cap("inversion/M", [self.episode])
        self.assertAlmostEqual(gain, 2175.0, delta=1.0)


if __name__ == "__main__":
    unittest.main()
