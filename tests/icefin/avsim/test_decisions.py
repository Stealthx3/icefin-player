#!/usr/bin/env python3
"""Self-test of decisions.py (no lab needed): python3 -I tests/icefin/avsim/test_decisions.py"""
import copy, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decisions as D  # noqa: E402

ELD = "ELD: Lab AVR, LPCM 8ch, AC-3 6ch, up to 192 kHz 8ch"
BIT = {"row": "icefin/avr-full/ac3", "ok": True, "decision": "bitstream", "line": f"Icefin audio: ac3  6 ch on alsa/x -> ac3 (AC-3 passthrough) {ELD}",
       "seg": 1, "rate": 48000, "channels": 2, "non_pcm": True, "hbr": False, "bursts": {"bursts": 250, "types": {"ac3": 250}}}
PCM = {"row": "icefin/avr-full/dts", "ok": True, "decision": "pcm", "line": f"Icefin audio: dts  6 ch on alsa/x -> PCM 2ch (receiver not ready (standby, off or unplugged): PCM) {ELD}",
       "seg": 2, "rate": 48000, "channels": 2, "non_pcm": False, "hbr": False, "bursts": {"bursts": 0, "types": {}}}
ROUTES = """routing_rows: ok   opengl HDR10: router -> capability prompt ('HDR10', 'capability prompt')
routing_rows: ok   opengl HDR10: prompt shown 
routing_rows: ok   opengl HDR10: plays, direct (DirectPlay) 
routing_rows: FAIL vulkan SDR: prompt not shown 
"""


class Decisions(unittest.TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as d:
            with open(f"{d}/avsim-icefin.log", "w") as f:
                f.write("\n".join(json.dumps(r) for r in (BIT, PCM)) + '\n{"summary": "2/2 rows pass"}\n')
            with open(f"{d}/routing_rows.log", "w") as f:
                f.write(ROUTES)
            self.base = D.read([d])

    def kinds(self, new, intended=()):
        diffs, stale = D.compare(self.base, new, intended)
        return [(k, f) for k, _, f, *_ in diffs], stale

    def changed(self, row, **kw):
        new = copy.deepcopy(self.base)
        new[row].update(kw)
        return new

    def test_rows(self):
        self.assertEqual(self.base["icefin/avr-full/ac3"]["out"], "ac3")
        self.assertEqual(self.base["icefin/avr-full/dts"]["out"], "PCM 2ch")
        self.assertEqual(self.base["icefin/avr-full/dts"]["reason"], "receiver not ready (standby, off or unplugged): PCM")
        self.assertEqual(self.base["picture/opengl/HDR10"], {"ok": True, "route": "capability prompt", "prompt": True, "method": "DirectPlay"})
        self.assertEqual(self.base["picture/vulkan/SDR"], {"ok": False, "prompt": True})

    def test_same(self):
        self.assertEqual(self.kinds(copy.deepcopy(self.base)), ([], []))

    def test_regressions(self):
        self.assertEqual(self.kinds(self.changed("icefin/avr-full/ac3", decision="pcm"))[0], [("REGRESSION", "decision")])
        stream = dict(self.base["icefin/avr-full/ac3"]["stream"], rate=192000)
        self.assertEqual(self.kinds(self.changed("icefin/avr-full/ac3", stream=stream))[0], [("REGRESSION", "stream.rate")])
        self.assertEqual(self.kinds(self.changed("picture/opengl/HDR10", route="SDR"))[0], [("REGRESSION", "route")])
        gone = {k: v for k, v in self.base.items() if k != "icefin/avr-full/ac3"}
        self.assertEqual(self.kinds(gone)[0], [("REGRESSION", "")])

    def test_wording(self):
        self.assertEqual(self.kinds(self.changed("icefin/avr-full/dts", reason="other words"))[0], [("wording", "reason")])

    def test_intended(self):
        e = {"row": "icefin/*/ac3", "field": "out", "from": "ac3", "to": "eac3", "reason": "r", "ref": "D99"}
        self.assertEqual(self.kinds(self.changed("icefin/avr-full/ac3", out="eac3"), [e]), ([("intended", "out")], []))
        # Another value than the one named is still a regression, and the entry is stale.
        self.assertEqual(self.kinds(self.changed("icefin/avr-full/ac3", out="PCM 2ch"), [e]), ([("REGRESSION", "out")], [e]))


if __name__ == "__main__":
    unittest.main()
