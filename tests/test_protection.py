import tempfile
from pathlib import Path

from filmrack.contracts import Trouble
from filmrack.station import Station

from tests import Lab


class CalibrationLab(Lab):
    def publish_repeat(self, capture="film", tray_cells="00060000"):
        tape = bytes.fromhex(
            "7e46560100090003000601010249ed7e"
        )
        self.input(tape, capture=capture)
        tile = self.call("publish", capture=capture, start=0)
        self.assertEqual(tile["hex"], "060606")
        return tile

    def declare_tray(self, tray="preview", cells="00060000", gather=True):
        return self.call(
            "declare",
            tray=tray,
            cells=cells,
            editor=1,
            gather=gather,
        )


class TestCalibrationStrategies(CalibrationLab):
    def test_shared_editor_cell_makes_calibration_wait_for_delivery(self):
        self.publish_repeat()
        self.declare_tray()
        mounted = self.call(
            "mount", tray="preview", reader="gpu", capture="film", start=0
        )
        # Strategy A: the mount shares editor cell 1 in one contiguous burst.
        self.assertEqual(mounted["view"], [0, 1, 2])
        self.assertEqual(mounted["engine"], "direct")
        self.assertEqual(self.call("cells", tray="preview")["cells"], "06060600")

        # Same-value edits stay legal while reads are outstanding.
        same = self.call("edit", tray="preview", request="hold", value=6)
        self.assertFalse(same["changed"])

        self.fails(
            "cell-busy", "edit", tray="preview", request="gain", value=9
        )
        middle = self.pull(1, 1, request="middle")
        self.assertEqual(middle["hex"], "06")
        self.assertEqual(middle["slots"], [1])

        changed = self.call("edit", tray="preview", request="gain", value=9)
        self.assertTrue(changed["changed"])
        self.assertEqual(changed["before"], 6)
        self.assertEqual(self.call("cells", tray="preview")["cells"], "06090600")

        # Delivered tickets keep their original bytes; later reads see live cells.
        self.assertEqual(
            self.call("pull-receipt", tray="preview", request="middle"), middle
        )
        self.assertEqual(self.pull(0, 1, "front")["hex"], "06")
        self.assertEqual(self.pull(2, 1, "back")["hex"], "06")

    def test_bypassing_editor_cell_lets_calibration_finish_with_two_bursts(self):
        self.declare_tray()
        # Calibration finishes first, before any filter is mounted.
        gain = self.call("edit", tray="preview", request="gain", value=9)
        self.assertEqual(gain["slot"], 1)
        self.assertEqual(self.call("cells", tray="preview")["cells"], "00090000")

        self.publish_repeat()
        # Strategy B: the only admissible layout wraps around the editor cell.
        mounted = self.call(
            "mount", tray="preview", reader="gpu", capture="film", start=0
        )
        self.assertEqual(mounted["view"], [2, 3, 0])
        self.assertEqual(mounted["engine"], "gather")
        self.assertEqual(mounted["intervals"], [[2, 4], [0, 1]])
        self.assertEqual(self.call("cells", tray="preview")["cells"], "06090606")

        # Another same-value calibration still succeeds while reads are pending.
        again = self.call("edit", tray="preview", request="hold", value=9)
        self.assertFalse(again["changed"])
        ticket = self.call(
            "pull",
            tray="preview",
            reader="gpu",
            request="whole",
            offset=0,
            length=3,
        )
        self.assertEqual(ticket["hex"], "060606")
        self.assertEqual(ticket["bursts"], [[2, 4], [0, 1]])

    def test_direct_only_device_rejects_layouts_that_need_gather(self):
        self.publish_repeat()
        self.declare_tray(gather=False)
        mounted = self.call(
            "mount", tray="preview", reader="gpu", capture="film", start=0
        )
        self.assertEqual(mounted["engine"], "direct")
        self.assertEqual(mounted["view"], [0, 1, 2])

        self.call("declare", tray="strict", cells="00090000", editor=1, gather=False)
        self.fails(
            "no-layout",
            "mount",
            tray="strict",
            reader="gpu",
            capture="film",
            start=0,
        )
        report = self.call(
            "layouts", tray="strict", reader="gpu", capture="film", start=0
        )
        # Gather stays off: only direct windows are offered, none admissible.
        self.assertTrue(report["candidates"])
        self.assertTrue(all(len(row["intervals"]) == 1 for row in report["candidates"]))
        self.assertTrue(all(row["blocked"] or row["editor_shared"] for row in report["candidates"]))


class TestTwoReaderProtection(CalibrationLab):
    def _shared_tray(self, db=None):
        station = Station(db or ":memory:")
        self.addCleanup(station.close)
        call = station.dispatch
        tape = bytes.fromhex("7e46560100090003000601010249ed7e")
        call("begin", {"capture": "film"})
        call(
            "feed",
            {
                "capture": "film",
                "request": "upload",
                "offset": 0,
                "hex": tape.hex(),
            },
        )
        call("seal", {"capture": "film"})
        call("publish", {"capture": "film", "start": 0})
        call(
            "declare",
            {"tray": "solo", "cells": "00060000", "editor": 1, "gather": False},
        )
        for reader in ("alpha", "beta"):
            view = call(
                "mount",
                {
                    "tray": "solo",
                    "reader": reader,
                    "capture": "film",
                    "start": 0,
                },
            )
            self.assertEqual(view["view"], [0, 1, 2])
        return station

    def test_cell_stays_locked_until_every_reader_releases_it(self):
        with tempfile.TemporaryDirectory() as folder:
            db = str(Path(folder) / "solo.sqlite")
            station = self._shared_tray(db)
            call = station.dispatch
            first = call(
                "pull",
                {
                    "tray": "solo",
                    "reader": "alpha",
                    "request": "a-middle",
                    "offset": 1,
                    "length": 1,
                },
            )
            self.assertEqual(first["hex"], "06")
            with self.assertRaises(Trouble) as busy:
                call("edit", {"tray": "solo", "request": "gain", "value": 9})
            self.assertEqual(busy.exception.code, "cell-busy")
            station.close()

            # A fresh process reaches the same explainable rejection.
            resumed = Station(db)
            self.addCleanup(resumed.close)
            call = resumed.dispatch
            with self.assertRaises(Trouble) as busy:
                call("edit", {"tray": "solo", "request": "gain", "value": 9})
            self.assertEqual(busy.exception.code, "cell-busy")

            second = call(
                "pull",
                {
                    "tray": "solo",
                    "reader": "beta",
                    "request": "b-middle",
                    "offset": 1,
                    "length": 1,
                },
            )
            # Both readers still hold other ranges, but cell 1 is now free.
            gain = call("edit", {"tray": "solo", "request": "gain", "value": 9})
            self.assertTrue(gain["changed"])
            self.assertEqual(
                call("cells", {"tray": "solo"})["cells"], "06090600"
            )

            # Old tickets replay byte-identically after the restart.
            self.assertEqual(
                call("pull-receipt", {"tray": "solo", "request": "a-middle"}),
                first,
            )
            self.assertEqual(
                call("pull-receipt", {"tray": "solo", "request": "b-middle"}),
                second,
            )

            # Remaining bytes keep flowing from untouched physical cells.
            front = call(
                "pull",
                {
                    "tray": "solo",
                    "reader": "alpha",
                    "request": "a-front",
                    "offset": 0,
                    "length": 1,
                },
            )
            back = call(
                "pull",
                {
                    "tray": "solo",
                    "reader": "beta",
                    "request": "b-back",
                    "offset": 2,
                    "length": 1,
                },
            )
            self.assertEqual(front["hex"], "06")
            self.assertEqual(back["hex"], "06")
            status = call("reader-state", {"tray": "solo", "reader": "alpha"})
            self.assertEqual(status["pending"], [[2, 3]])

    def test_end_first_reads_keep_the_middle_cell_protected(self):
        station = self._shared_tray()
        call = station.dispatch
        call(
            "pull",
            {
                "tray": "solo",
                "reader": "alpha",
                "request": "a-front",
                "offset": 0,
                "length": 1,
            },
        )
        call(
            "pull",
            {
                "tray": "solo",
                "reader": "beta",
                "request": "b-back",
                "offset": 2,
                "length": 1,
            },
        )
        window = call(
            "occupancy", {"tray": "solo", "offset": 0, "length": 4}
        )
        self.assertTrue(
            any(
                alias["physical"] == 1 and not alias["delivered"]
                for view in window["views"]
                for alias in view["aliases"]
            )
        )
        with self.assertRaises(Trouble) as busy:
            call("edit", {"tray": "solo", "request": "gain", "value": 9})
        self.assertEqual(busy.exception.code, "cell-busy")

        for reader, request in (("alpha", "a-middle"), ("beta", "b-middle")):
            call(
                "pull",
                {
                    "tray": "solo",
                    "reader": reader,
                    "request": request,
                    "offset": 1,
                    "length": 1,
                },
            )
        gain = call("edit", {"tray": "solo", "request": "gain", "value": 9})
        self.assertEqual(gain["value"], 9)


    def test_receipts_and_edits_replay_from_a_fresh_process(self):
        with tempfile.TemporaryDirectory() as folder:
            db = str(Path(folder) / "cabinet.sqlite")
            first = Station(db)
            try:
                call = first.dispatch
                tape = bytes.fromhex("7e46560100090003000601010249ed7e")
                call("begin", {"capture": "film"})
                call(
                    "feed",
                    {
                        "capture": "film",
                        "request": "upload",
                        "offset": 0,
                        "hex": tape.hex(),
                    },
                )
                call("seal", {"capture": "film"})
                call("publish", {"capture": "film", "start": 0})
                call(
                    "declare",
                    {
                        "tray": "preview",
                        "cells": "00060000",
                        "editor": 1,
                        "gather": True,
                    },
                )
                call(
                    "mount",
                    {
                        "tray": "preview",
                        "reader": "gpu",
                        "capture": "film",
                        "start": 0,
                    },
                )
                ticket = call(
                    "pull",
                    {
                        "tray": "preview",
                        "reader": "gpu",
                        "request": "middle",
                        "offset": 1,
                        "length": 1,
                    },
                )
            finally:
                first.close()

            resumed = Station(db)
            try:
                call = resumed.dispatch
                self.assertEqual(
                    call("pull-receipt", {"tray": "preview", "request": "middle"}),
                    ticket,
                )
                # Cell 1 was delivered before the restart, so calibration can
                # proceed even though the two edge bytes are still pending.
                gain = call("edit", {"tray": "preview", "request": "gain", "value": 9})
                self.assertTrue(gain["changed"])
                self.assertEqual(
                    call("cells", {"tray": "preview"})["cells"], "06090600"
                )
                self.assertEqual(
                    call("edit-receipt", {"tray": "preview", "request": "gain"}),
                    gain,
                )
                call(
                    "pull",
                    {
                        "tray": "preview",
                        "reader": "gpu",
                        "request": "front",
                        "offset": 0,
                        "length": 1,
                    },
                )
                call(
                    "pull",
                    {
                        "tray": "preview",
                        "reader": "gpu",
                        "request": "back",
                        "offset": 2,
                        "length": 1,
                    },
                )
                # The delivered ticket keeps its original byte after restart.
                replay = call(
                    "pull",
                    {
                        "tray": "preview",
                        "reader": "gpu",
                        "request": "middle",
                        "offset": 1,
                        "length": 1,
                    },
                )
                self.assertEqual(replay, ticket)
            finally:
                resumed.close()


class TestWrappedProtection(CalibrationLab):
    def test_wrapped_mount_protection_uses_physical_addresses(self):
        self.declare_tray(tray="ring", cells="00090000")
        self.publish_repeat()
        mounted = self.call(
            "mount", tray="ring", reader="alpha", capture="film", start=0
        )
        self.assertEqual(mounted["view"], [2, 3, 0])

        # Editor cell 1 is outside the wrapped view, so calibration is immediate.
        gain = self.call("edit", tray="ring", request="gain", value=7)
        self.assertTrue(gain["changed"])
        self.assertEqual(self.call("cells", tray="ring")["cells"], "06070606")

        # A different filter would rewrite aliased cells while bytes are pending.
        tape = self.workload_frame([7, 7, 7])
        self.input(tape, capture="other")
        self.call("publish", capture="other", start=0)
        self.fails(
            "no-layout",
            "mount",
            tray="ring",
            reader="beta",
            capture="other",
            start=0,
        )
        report = self.call(
            "layouts", tray="ring", reader="beta", capture="other", start=0
        )
        self.assertEqual(report["protected"], [0, 2, 3])
        self.assertTrue(
            any(row["blocked"] for row in report["candidates"])
        )

        for offset in range(3):
            self.call(
                "pull",
                tray="ring",
                reader="alpha",
                request=f"p{offset}",
                offset=offset,
                length=1,
            )
        second = self.call(
            "mount", tray="ring", reader="beta", capture="other", start=0
        )
        self.assertEqual(second["view"], [0, 1, 2])
        # Cell 3 belongs only to the completed first mount and is left untouched.
        self.assertEqual(self.call("cells", tray="ring")["cells"], "07070706")

    def workload_frame(self, values):
        from filmrack.workload import frame

        return frame(values)
