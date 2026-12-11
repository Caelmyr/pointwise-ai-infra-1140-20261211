from filmrack.frames.contracts import MAX_WIRE, tile_frame
from filmrack.workload import frame, signature

from tests import Lab


class TestFrames(Lab):
    def test_all_one_byte_cuts_match_full_input(self):
        tape = frame([125, 126, 3], 125) + frame([8, 9], 10)
        self.assertEqual(signature(tape, [1] * len(tape)), signature(tape, [len(tape)]))

    def test_crc_failure_does_not_supply_frame_identity(self):
        first = frame([2, 3], 5)
        changed = bytearray(first)
        changed[9] ^= 1
        self.input(bytes(changed) + frame([4], 6))
        bad = self.call("report", capture="film", start=0)
        self.assertEqual(bad, {"issue": "crc", "span": [0, len(first)]})
        self.assertEqual(
            self.call("report", capture="film", start=len(first))["ordinal"], 6
        )

    def test_bad_escape_resynchronizes_at_shared_boundary(self):
        damaged = b"\x7e\x7d\x00\x7e"
        self.input(damaged + frame([5], 9)[1:])
        reports = self.call("frame-page", capture="film", after=-1, limit=5)["frames"]
        self.assertEqual(
            [(row["span"][0], row["issue"]) for row in reports],
            [(0, "bad-escape"), (3, None)],
        )

    def test_dangling_escape_reported_without_ordinal(self):
        self.input(b"\x7e\x46\x7d\x7e")
        row = self.call("report", capture="film", start=0)
        self.assertEqual(row, {"issue": "dangling-escape", "span": [0, 4]})

    def test_over_budget_waits_for_next_boundary_and_recovers(self):
        tape = b"\x7e" + b"x" * (MAX_WIRE + 2) + frame([6])
        self.input(tape)
        results = self.call("frame-summary", capture="film")
        self.assertEqual(results["problems"], {"frame-budget": 1})
        self.assertEqual(results["trusted"][0]["start"], MAX_WIRE + 3)

    def test_width_invalid_after_checked_checksum(self):
        self.input(tile_frame(9, 0, b""))
        self.assertEqual(self.call("report", capture="film", start=0)["issue"], "width")

    def test_empty_idle_flags_do_not_create_frames(self):
        tape = b"garbage\x7e\x7e" + frame([6])
        self.input(tape)
        summary = self.call("frame-summary", capture="film")
        self.assertEqual(summary["packets"], 1)
        self.assertEqual(summary["trusted"][0]["start"], 9)
