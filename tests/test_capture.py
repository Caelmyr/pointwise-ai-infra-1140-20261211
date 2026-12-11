from filmrack.contracts import Trouble
from filmrack.station import Station
from filmrack.workload import frame

from tests import Lab

ESCAPE_TAPE = bytes.fromhex(
    "7e465601007d5e0003007d5e010102f94f7e"
)


class TestCapture(Lab):
    def test_exact_retry_returns_original_progress(self):
        self.call("begin", capture="film")
        body = {"capture": "film", "request": "f1", "offset": 0, "hex": "7e"}
        first = self.call("feed", **body)
        self.call("feed", capture="film", request="f2", offset=1, hex="46")
        self.assertEqual(self.call("feed", **body), first)
        self.assertEqual(self.call("capture-state", capture="film")["offset"], 2)

    def test_changed_retry_does_not_replace_confirmed_byte(self):
        self.call("begin", capture="film")
        self.call("feed", capture="film", request="f1", offset=0, hex="7e")
        self.fails(
            "retry-changed", "feed", capture="film", request="f1", offset=0, hex="7d"
        )
        self.assertEqual(
            self.call("raw-range", capture="film", start=0, length=1)["hex"], "7e"
        )

    def test_wrong_offset_does_not_advance_cursor(self):
        self.call("begin", capture="film")
        self.fails(
            "capture-offset", "feed", capture="film", request="gap", offset=2, hex="7e"
        )
        self.assertEqual(self.call("capture-state", capture="film")["offset"], 0)
        self.assertEqual(self.call("tally", owner="film")["counts"], {"begun": 1})

    def test_raw_range_read_crosses_several_stored_blocks(self):
        tape = frame([126, 125, 126])
        self.input(tape, span=[3] * len(tape))
        result = self.call("raw-range", capture="film", start=2, length=12)
        self.assertEqual(result["hex"], tape[2:14].hex())
        self.assertEqual(result["range"], [2, 14])

    def test_unclosed_tail_becomes_stable_issue_on_seal(self):
        tape = frame([0, 0, 0])[:-1]
        one = self.input(tape)
        two = self.call("seal", capture="film")
        self.assertEqual(one, two)
        self.assertEqual(two["pending"]["span"], [0, len(tape)])
        self.assertEqual(
            self.call("report", capture="film", start=0)["issue"], "unclosed-frame"
        )

    def test_nonempty_feed_after_seal_is_rejected(self):
        closed = self.input(frame([126]))
        self.fails(
            "sealed",
            "feed",
            capture="film",
            request="after",
            offset=closed["offset"],
            hex="7e",
        )
        self.assertEqual(self.call("capture-state", capture="film"), closed)

    def test_segment_page_reports_exact_intervals_without_payload(self):
        tape = frame([126, 125, 5])
        self.input(tape, span=[4] * len(tape))
        first = self.call("transfer-page", capture="film", after=-1, limit=1)
        second = self.call(
            "transfer-page", capture="film", after=first["next"], limit=100
        )
        self.assertEqual(first["segments"][0]["span"], [0, 4])
        self.assertEqual(second["segments"][0]["span"], [4, 8])
        self.assertEqual(second["last_end"], len(tape))
        self.assertNotIn("hex", second["segments"][0])

    def test_failed_transport_has_no_receipt_and_keeps_original_request(self):
        self.call("begin", capture="film")
        self.fails(
            "capture-offset", "feed", capture="film", request="late", offset=3, hex="7e"
        )
        self.fails("no-transport", "feed-receipt", capture="film", request="late")
        row = self.call("feed", capture="film", request="first", offset=0, hex="7e")
        self.assertEqual(
            self.call("feed-receipt", capture="film", request="first"), row
        )

    def test_splitting_after_each_escape_byte_keeps_one_trusted_frame(self):
        reference = self._publish(ESCAPE_TAPE)
        escape_points = [i for i, value in enumerate(ESCAPE_TAPE) if value == 0x7D]
        self.assertEqual(escape_points, [5, 10])
        for cut in escape_points:
            with self.subTest(cut=cut):
                station = Station(":memory:")
                try:
                    call = station.dispatch
                    call("begin", {"capture": "film"})
                    call(
                        "feed",
                        {
                            "capture": "film",
                            "request": "head",
                            "offset": 0,
                            "hex": ESCAPE_TAPE[:cut].hex(),
                        },
                    )
                    call(
                        "feed",
                        {
                            "capture": "film",
                            "request": "tail",
                            "offset": cut,
                            "hex": ESCAPE_TAPE[cut:].hex(),
                        },
                    )
                    state = call("seal", {"capture": "film"})
                    self.assertEqual(state["offset"], len(ESCAPE_TAPE))
                    self.assertEqual(state["trusted"], 1)
                    tile = call("publish", {"capture": "film", "start": 0})
                    self.assertEqual(tile, reference)
                    raw = call(
                        "raw-range",
                        {
                            "capture": "film",
                            "start": 0,
                            "length": len(ESCAPE_TAPE),
                        },
                    )
                    self.assertEqual(raw["hex"], ESCAPE_TAPE.hex())
                finally:
                    station.close()

    def test_restarted_station_replays_receipts_and_same_trusted_frame(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            db = str(Path(folder) / "cabinet.sqlite")
            cut = ESCAPE_TAPE.index(0x7D)
            first = Station(db)
            try:
                first.dispatch("begin", {"capture": "film"})
                head = first.dispatch(
                    "feed",
                    {
                        "capture": "film",
                        "request": "head",
                        "offset": 0,
                        "hex": ESCAPE_TAPE[:cut].hex(),
                    },
                )
            finally:
                first.close()
            resumed = Station(db)
            try:
                progress = resumed.dispatch("capture-state", {"capture": "film"})
                self.assertEqual(progress["offset"], cut)
                tail = resumed.dispatch(
                    "feed",
                    {
                        "capture": "film",
                        "request": "tail",
                        "offset": cut,
                        "hex": ESCAPE_TAPE[cut:].hex(),
                    },
                )
                resumed.dispatch("seal", {"capture": "film"})
                tile = resumed.dispatch(
                    "publish", {"capture": "film", "start": 0}
                )
                self.assertEqual(tile["hex"], "7e7e7e")
                self.assertEqual(tile["frame"], [0, len(ESCAPE_TAPE)])
                # The original head receipt survives in a fresh process view.
                self.assertEqual(
                    resumed.dispatch(
                        "feed-receipt",
                        {"capture": "film", "request": "head"},
                    ),
                    head,
                )
                self.assertIsNotNone(tail)
                raw = resumed.dispatch(
                    "raw-range",
                    {
                        "capture": "film",
                        "start": 0,
                        "length": len(ESCAPE_TAPE),
                    },
                )
                self.assertEqual(raw["hex"], ESCAPE_TAPE.hex())
            finally:
                resumed.close()

    def _publish(self, tape):
        self.input(tape)
        return self.call("publish", capture="film", start=0)
