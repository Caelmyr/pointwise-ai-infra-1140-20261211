from tests import Lab


class TestReaders(Lab):
    def setUp(self):
        super().setUp()
        self.declare()
        self.tile = self.prepare((6, 6, 8))
        self.attached = self.mount()

    def test_out_of_order_reads_leave_exact_middle_pending(self):
        self.pull(2, 1, "last")
        self.pull(0, 1, "first")
        status = self.call("reader-state", tray="preview", reader="gpu")
        self.assertEqual(status["done"], [[0, 1], [2, 3]])
        self.assertEqual(status["pending"], [[1, 2]])

    def test_partial_read_uses_mount_positions_and_source(self):
        got = self.pull(1, 2)
        self.assertEqual(got["hex"], "0608")
        self.assertEqual(got["bursts"], [[1, 3]])
        self.assertEqual(got["origin"], self.tile["origin"][1:])
        self.assertEqual(got["accumulator"], 14)

    def test_same_request_returns_original_read(self):
        first = self.pull(2, 1)
        self.assertEqual(self.pull(2, 1), first)
        self.assertEqual(
            self.call("pull-receipt", tray="preview", request="first"), first
        )
        self.assertEqual(self.call("tally", owner="preview")["counts"]["read"], 1)

    def test_partial_overlap_rejects_entire_new_read(self):
        self.pull(1, 1)
        self.fails(
            "already-read",
            "pull",
            tray="preview",
            reader="gpu",
            request="second",
            offset=0,
            length=2,
        )
        state = self.call("reader-state", tray="preview", reader="gpu")
        self.assertEqual(state["pending"], [[0, 1], [2, 3]])
        self.fails("no-pull", "pull-receipt", tray="preview", request="second")

    def test_request_cannot_move_to_other_reader(self):
        self.mount(reader="alternate")
        self.pull(0, 1)
        self.fails(
            "pull-changed",
            "pull",
            tray="preview",
            reader="alternate",
            request="first",
            offset=0,
            length=1,
        )
        self.assertEqual(
            self.call("reader-state", tray="preview", reader="alternate")["count"], 3
        )

    def test_wrap_consumption_emits_two_bursts(self):
        self.call("declare", tray="wrap", cells="00090000", editor=1, gather=True)
        self.call("mount", tray="wrap", reader="gpu", capture="film", start=0)
        result = self.call(
            "pull", tray="wrap", reader="gpu", request="both", offset=1, length=2
        )
        self.assertEqual(result["bursts"], [[3, 4], [0, 1]])
        self.assertEqual(result["hex"], "0608")

    def test_summary_uses_only_immutable_receipts_for_current_reader(self):
        self.mount(reader="alternate")
        self.pull(2, 1, "tail")
        self.pull(2, 1, "different-reader", "alternate")
        old = self.call("reader-summary", tray="preview", reader="gpu")
        self.assertEqual((old["bytes"], old["bursts"], old["accumulator"]), (1, 1, 8))
        self.assertFalse(old["complete"])
        self.pull(0, 2, "front")
        new = self.call("reader-summary", tray="preview", reader="gpu")
        self.assertEqual(new["requests"], ["front", "tail"])
        self.assertEqual(new["accumulator"], 20)
        self.assertTrue(new["complete"])

    def test_failed_range_never_updates_activity(self):
        self.pull(1, 1, "middle")
        self.fails(
            "reader-range",
            "pull",
            tray="preview",
            reader="gpu",
            request="big",
            offset=2,
            length=2,
        )
        cursor = self.call("read-activity", tray="preview", reader="gpu")
        self.assertEqual(cursor["delivered"], 1)
        self.assertEqual(cursor["pending"], 2)
        self.assertEqual(cursor["completed_ranges"], 1)
