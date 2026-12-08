import unittest

from dd.parser import parse_params, parse_text

HEADER = """TRACEPRINTER version 1.02
TRACEPARSER LIBRARY version 1.02
 -- HEADER FILE INFORMATION --
       TRACE_FILE_NAME:: unit.kev
  TRACE_CYCLES_PER_SEC:: 1000000
         TRACE_CPU_NUM:: 2
         TRACE_SYSNAME:: QNX
     TRACE_SYS_RELEASE:: 8.0.0
         TRACE_MACHINE:: x86pc
 -- KERNEL EVENTS --
"""


class ParserTest(unittest.TestCase):
    def test_header(self):
        parsed = parse_text(HEADER + "t:0x0 CPU:00 CONTROL :TIME msb:0x0 lsb(offset):0x0\n")
        self.assertEqual(parsed.header.cycles_per_sec, 1_000_000)
        self.assertEqual(parsed.header.cpu_num, 2)
        self.assertEqual(parsed.header.sysname, "QNX")
        self.assertEqual(parsed.header.release, "8.0.0")
        self.assertEqual(parsed.header.file_name, "unit.kev")

    def test_multiline_event_params(self):
        text = HEADER + (
            "t:0x0 CPU:00 PROCESS :PROCCREATE_NAME\n"
            "                      ppid:0\n"
            "                       pid:42\n"
            "                      name:proc/boot/procnto-smp-instr\n"
            "t:0x10 CPU:00 THREAD  :THCREATE      pid:42 tid:1\n"
        )
        parsed = parse_text(text)
        self.assertEqual(parsed.events[0].params["pid"], "42")
        self.assertEqual(parsed.events[0].params["name"], "proc/boot/procnto-smp-instr")
        self.assertEqual(parsed.events[1].pid, 42)
        self.assertEqual(parsed.events[1].tid, 1)

    def test_params_with_spaces(self):
        params = parse_params("pid:7 tid:3 str:JOB_BEGIN H priority:30")
        self.assertEqual(params["pid"], "7")
        self.assertEqual(params["str"], "JOB_BEGIN H")
        self.assertEqual(params["priority"], "30")

    def test_cycles_to_microseconds(self):
        text = HEADER + (
            "t:0x64 CPU:00 THREAD  :THREADY       pid:1 tid:1\n"
            "t:0xC8 CPU:00 THREAD  :THRUNNING     pid:1 tid:1\n"
        )
        parsed = parse_text(text)
        self.assertAlmostEqual(parsed.events[0].time_us, 0.0)
        self.assertAlmostEqual(parsed.events[1].time_us, 100.0)

    def test_32bit_wrap(self):
        text = HEADER + (
            "t:0xFFFFFF00 CPU:00 THREAD  :THREADY   pid:1 tid:1\n"
            "t:0x00000010 CPU:00 THREAD  :THRUNNING pid:1 tid:1\n"
        )
        parsed = parse_text(text)
        self.assertAlmostEqual(parsed.events[0].time_us, 0.0)
        self.assertAlmostEqual(parsed.events[1].time_us, 272.0)

    def test_msb_from_control_event(self):
        text = HEADER + (
            "t:0xFFFFFF00 CPU:00 CONTROL :TIME msb:0x1 lsb(offset):0x0\n"
            "t:0x00000010 CPU:00 THREAD  :THRUNNING pid:1 tid:1\n"
        )
        parsed = parse_text(text)
        self.assertAlmostEqual(parsed.events[1].time_us, 272.0)

    def test_empty_input_warns(self):
        parsed = parse_text("")
        self.assertEqual(parsed.events, [])
        self.assertTrue(parsed.warnings)


if __name__ == "__main__":
    unittest.main()
