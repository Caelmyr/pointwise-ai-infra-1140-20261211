from tests import Lab


class TestMapping(Lab):
    def test_direct_mount_preserves_equal_edited_byte(self):
        self.declare()
        material = self.prepare((6, 6, 9))
        mounted = self.mount()
        self.assertEqual(mounted["view"], [0, 1, 2])
        self.assertEqual(mounted["intervals"], [[0, 3]])
        self.assertEqual(mounted["tile"], material["stamp"])
        self.assertEqual(self.call("cells", tray="preview")["cells"], "06060900")

    def test_different_editor_value_requires_wrapped_mount(self):
        self.declare(cells="00090000")
        self.prepare((6, 6, 8))
        installed = self.mount()
        self.assertEqual(installed["view"], [2, 3, 0])
        self.assertEqual(installed["intervals"], [[2, 4], [0, 1]])
        self.assertEqual(installed["engine"], "gather")

    def test_no_gather_means_no_mount_when_editor_differs(self):
        self.declare(cells="00090000", gather=False)
        self.prepare((6, 6, 8))
        self.fails(
            "no-layout", "mount", tray="preview", reader="gpu", capture="film", start=0
        )
        self.assertEqual(self.call("all-views", tray="preview")["views"], [])

    def test_layout_query_does_not_change_ring(self):
        config = self.declare()
        self.prepare((6, 6, 8))
        report = self.call(
            "layouts", tray="preview", reader="gpu", capture="film", start=0
        )
        self.assertEqual(report["width"], 3)
        self.assertTrue(any(not row["editor_shared"] for row in report["candidates"]))
        self.assertEqual(self.call("cells", tray="preview")["cells"], config["initial"])

    def test_reader_mount_identity_cannot_change(self):
        self.declare()
        self.prepare()
        self.prepare(capture="other")
        first = self.mount()
        self.assertEqual(self.mount(), first)
        self.fails(
            "reader-changed",
            "mount",
            tray="preview",
            reader="gpu",
            capture="other",
            start=0,
        )

    def test_filter_wider_than_ring_has_no_candidate(self):
        self.declare()
        self.prepare((6, 6, 9, 8, 1))
        report = self.call(
            "layouts", tray="preview", reader="gpu", capture="film", start=0
        )
        self.assertEqual(report["candidates"], [])

    def test_occupancy_distinguishes_logical_reads_for_wrapped_slot(self):
        self.declare(cells="00090000")
        self.prepare()
        self.mount()
        self.pull(2, 1)
        item = self.call("occupancy", tray="preview", offset=0, length=2)
        self.assertTrue(item["editor_in_range"])
        self.assertEqual(
            item["views"][0]["aliases"],
            [{"logical": 2, "physical": 0, "delivered": True}],
        )

    def test_projected_window_uses_two_bursts_without_marking_delivery(self):
        self.declare(cells="00090000")
        self.prepare()
        installed = self.mount()
        result = self.call(
            "projected-window", tray="preview", reader="gpu", offset=1, length=2
        )
        self.assertEqual(result["bursts"], [[3, 4], [0, 1]])
        self.assertEqual(result["mount"], installed["stamp"])
        self.assertEqual(
            self.call("reader-state", tray="preview", reader="gpu")["count"], 3
        )
