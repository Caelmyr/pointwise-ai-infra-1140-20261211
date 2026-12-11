from filmrack.contracts import Trouble
from filmrack.expansion.decoder import expand, legacy_copy, overlap_copy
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

    def test_overlap_copy_reuses_bytes_emitted_by_same_command(self):
        tape = tile_frame(1, 4, bytes([0, 7, 1, 1, 3]))
        self.input(tape)
        tile = self.call("publish", capture="film", start=0)
        self.assertEqual(tile["hex"], "07070707")
        span = [10, 13]
        self.assertEqual(
            tile["origin"],
            [
                {"wire": [8, 10], "literal": [8, 10]},
                {"wire": span, "literal": [8, 10]},
                {"wire": span, "literal": [8, 10]},
                {"wire": span, "literal": [8, 10]},
            ],
        )

    def test_overlap_and_legacy_agree_on_nonoverlapping_references(self):
        tape = tile_frame(3, 4, bytes([0, 126, 0, 125, 1, 2, 2]))
        self.input(tape)
        frame_row = self.call("report", capture="film", start=0)
        material, origins = expand(frame_row, copy=overlap_copy)
        legacy_material, legacy_origins = expand(frame_row, copy=legacy_copy)
        self.assertEqual(material, legacy_material)
        self.assertEqual(origins, legacy_origins)
        self.assertEqual(material.hex(), "7e7d7e7d")

    def test_legacy_expansion_under_emits_overlapping_command(self):
        tape = tile_frame(1, 3, bytes([0, 6, 1, 1, 2]))
        self.input(tape)
        frame_row = self.call("report", capture="film", start=0)
        with self.assertRaises(Trouble):
            expand(frame_row, copy=legacy_copy)
        material, _ = expand(frame_row, copy=overlap_copy)
        self.assertEqual(material, b"\x06\x06\x06")

    def test_repeat_feed_fixture_publishes_three_byte_filter(self):
        tape = bytes.fromhex(
            "7e46560100090003000601010249ed7e"
        )
        self.input(tape)
        tile = self.call("publish", capture="film", start=0)
        self.assertEqual(tile["width"], 3)
        self.assertEqual(tile["hex"], "060606")
        self.assertEqual(
            self.call("opcode-summary", capture="film", start=0)["copy_commands"], 1
        )

    def test_escape_feed_fixture_expands_with_wire_and_literal_ranges(self):
        tape = bytes.fromhex(
            "7e465601007d5e0003007d5e010102f94f7e"
        )
        self.input(tape)
        tile = self.call("publish", capture="film", start=0)
        self.assertEqual(tile["hex"], "7e7e7e")
        self.assertEqual(tile["frame"], [0, 18])
        # The literal 7e lives behind a 7d 5e escape at wire 9..12; the copy
        # command occupies wire 12..15. Both provenance ranges stay on the tape.
        self.assertEqual(
            tile["origin"][0], {"wire": [9, 12], "literal": [9, 12]}
        )
        self.assertEqual(
            tile["origin"][1], {"wire": [12, 15], "literal": [9, 12]}
        )
        self.assertEqual(
            tile["origin"][2], {"wire": [12, 15], "literal": [9, 12]}
        )
        trace = self.call("source-trace", capture="film", start=0, index=2)
        self.assertEqual(trace["byte"], 126)
        self.assertEqual(trace["origin"]["literal"], [9, 12])

    def test_bad_frame_cannot_publish_but_next_frame_keeps_feeding(self):
        bad = bytes.fromhex("7e4656010006000200020003a4007e")
        good = frame([6, 7, 8])
        self.input(bad + good)
        report = self.call("report", capture="film", start=0)
        self.assertEqual(report["issue"], "crc")
        self.fails("bad-frame", "publish", capture="film", start=0)
        tile = self.call("publish", capture="film", start=len(bad))
        self.assertEqual(tile["hex"], "060708")
