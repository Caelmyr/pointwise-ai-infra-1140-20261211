from filmrack.frames.contracts import tile_frame
from filmrack.workload import frame

from tests import Lab


class TestExpansion(Lab):
    def test_nonoverlap_copy_preserves_literal_origin(self):
        tape = tile_frame(3, 4, bytes([0, 126, 0, 125, 1, 2, 2]))
        self.input(tape, span=[1] * len(tape))
        result = self.call("publish", capture="film", start=0)
        self.assertEqual(result["hex"], "7e7d7e7d")
        self.assertEqual(result["origin"][2], {"literal": [8, 11], "wire": [14, 17]})
        self.assertEqual(result["origin"][3]["literal"], [11, 14])

    def test_reference_cannot_escape_this_frame(self):
        same_tape = frame([9]) + tile_frame(8, 2, bytes([1, 1, 2]))
        self.input(same_tape)
        self.fails("invalid-copy", "publish", capture="film", start=len(frame([9])))
        self.assertEqual(self.call("tile-list", capture="film")["material"], [])

    def test_truncated_command_never_becomes_material(self):
        self.input(tile_frame(1, 2, bytes([0, 126, 1, 1])))
        self.fails("short-command", "publish", capture="film", start=0)
        self.assertEqual(self.call("tile-list", capture="film")["material"], [])

    def test_oversize_command_is_transactional(self):
        self.input(tile_frame(0, 2, bytes([0, 8, 1, 1, 3])))
        self.fails("tile-width", "publish", capture="film", start=0)
        self.assertEqual(
            self.call("tally", owner="film")["counts"].get("published"), None
        )

    def test_unknown_opcode_does_not_use_neighboring_frame(self):
        self.input(tile_frame(0, 1, bytes([23])) + frame([8]))
        self.fails("opcode", "decode", capture="film", start=0)
        later_start = len(tile_frame(0, 1, bytes([23])))
        self.assertEqual(
            self.call("publish", capture="film", start=later_start)["hex"], "08"
        )

    def test_tile_slice_preserves_original_wire_addresses(self):
        full = self.prepare([5, 125, 126])
        got = self.call("tile-slice", capture="film", start=0, first=1, length=2)
        self.assertEqual(got["origin"], full["origin"][1:])
        self.assertEqual(got["hex"], "7d7e")

    def test_source_trace_reads_single_escaped_literal(self):
        self.prepare([6, 125, 8])
        item = self.call("source-trace", capture="film", start=0, index=1)
        self.assertEqual(item["byte"], 125)
        self.assertEqual(item["origin"]["literal"], [10, 13])
        self.fails("number", "source-trace", capture="film", start=0, index=3)
