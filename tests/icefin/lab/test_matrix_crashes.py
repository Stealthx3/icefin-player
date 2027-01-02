#!/usr/bin/env python3
"""lab-matrix.py's reading of the kernel log. The lines are real ones from the lab (Linux 6.12), of a program that
crashed in a named thread; only the program's name is changed."""
import importlib.util, os, unittest

spec = importlib.util.spec_from_file_location("lab_matrix", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts", "icefin", "lab-matrix.py"))
lm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lm)

LOG = """\
1798815730.504809 lab kernel: mpv core x[165099]: segfault at 4 ip 00007f646e51f599 sp 00007f646e0b17f8 error 4 in libc.so.6[165599,7f646e3e2000+163000] likely on CPU 11 (core 0, socket 11)
1798815730.508942 lab kernel: Code: 77 c3 66 2e 0f 1f 84 00 00 00 00 00 0f 1f 44 00 00 89 f8 48 89 fa c5 f9 ef c0 25 ff 0f 00 00 3d e0 0f 00 00
1798815730.513790 lab kernel: icefin-player: mpv core x: potentially unexpected fatal signal 11.
1798815730.513847 lab kernel: CPU: 11 UID: 1000 PID: 165099 Comm: mpv core x Not tainted 6.12.122+deb13-amd64 #1  Debian 6.12.122-1
1798815730.545658 lab kernel: QtWebEngineProc: Qt Pooled 1: potentially unexpected fatal signal 6.
1798815730.545755 lab kernel: CPU: 6 UID: 1000 PID: 165101 Comm: Qt Pooled 1 Not tainted 6.12.122+deb13-amd64 #1  Debian 6.12.122-1
1798815730.585190 lab kernel: kwin_wayland: ThreadPoolForeg: potentially unexpected fatal signal 11.
1798815730.633226 lab systemd-journald[489]: Received client request to sync journal.
"""


class Crashes(unittest.TestCase):
    def test_a_threads_crash_counts_for_its_program_once(self):
        self.assertEqual(lm.crash_lines(LOG, 1798815730.0), [("icefin-player", "mpv core x", 11), ("QtWebEngineProc", "Qt Pooled 1", 6)])

    def test_what_came_before_the_test_does_not_count(self):
        self.assertEqual(lm.crash_lines(LOG, 1798815730.54), [("QtWebEngineProc", "Qt Pooled 1", 6)])

    def test_an_unknown_program_counts(self):
        self.assertEqual(len(lm.crash_lines(LOG.replace("QtWebEngineProc", "something new"), 0)), 2)

    def test_a_known_crash_is_known_in_its_test_only(self):
        abort, segv = ("icefin-player", "icefin-player", 6), ("icefin-player", "QSGRenderThread", 11)
        self.assertIsNotNone(lm.known("gamescope_picture", abort))
        self.assertIsNone(lm.known("vulkan_video", abort))
        self.assertIsNone(lm.known("quit_state", abort))
        self.assertIsNotNone(lm.known("gamescope_picture", segv))
        self.assertIsNone(lm.known("gamescope_picture", ("QtWebEngineProc", "QtWebEngineProc", 6)))

    def test_every_exception_names_a_test(self):
        text = open(spec.origin).read()
        for _, _, tests in lm.KNOWN:
            for t in tests:
                self.assertGreater(text.count(f'"{t}"'), 1, t)


if __name__ == "__main__":
    unittest.main()
