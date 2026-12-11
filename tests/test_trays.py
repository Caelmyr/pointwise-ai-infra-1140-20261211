from tests import Lab


class TestTrays(Lab):
    def test_declare_checks_editor_address(self):
        self.fails(
            "number", "declare", tray="preview", cells="010203", editor=3, gather=True
        )
        self.fails("no-tray", "cells", tray="preview")

    def test_repeating_same_config_keeps_current_material(self):
        original = self.declare()
        self.call("edit", tray="preview", request="gain", value=9)
        self.assertEqual(self.declare(), original)
        self.assertEqual(self.call("cells", tray="preview")["cells"], "00090000")

    def test_edit_is_idempotent_by_request(self):
        self.declare()
        original = self.call("edit", tray="preview", request="gain", value=10)
        self.assertEqual(
            self.call("edit", tray="preview", request="gain", value=10), original
        )
        self.assertEqual(self.call("cells", tray="preview")["write_count"], 1)

    def test_edit_uses_preexisting_value_for_receipt(self):
        self.declare()
        first = self.call("edit", tray="preview", request="first", value=11)
        second = self.call("edit", tray="preview", request="second", value=8)
        self.assertEqual(second["before"], 11)
        self.assertEqual(
            self.call("edit-receipt", tray="preview", request="first"), first
        )

    def test_attempt_to_repurpose_edit_id_leaves_physical_cell(self):
        self.declare()
        self.call("edit", tray="preview", request="same", value=8)
        self.fails("edit-changed", "edit", tray="preview", request="same", value=11)
        self.assertEqual(
            self.call("physical-slice", tray="preview", offset=1, length=1)["hex"], "08"
        )

    def test_physical_range_does_not_wrap_implicitly(self):
        self.declare()
        self.fails("range", "physical-slice", tray="preview", offset=3, length=2)

    def test_editor_cell_and_history_distinguish_initial_and_latest_value(self):
        self.declare()
        first = self.call("edit", tray="preview", request="a", value=8)
        second = self.call("edit", tray="preview", request="b", value=6)
        page = self.call("edit-page", tray="preview", after="", limit=1)
        following = self.call("edit-page", tray="preview", after=page["next"], limit=1)
        self.assertEqual(page["edits"], [first])
        self.assertEqual(following["edits"], [second])
        current = self.call("editor-cell", tray="preview")
        self.assertEqual(
            (current["first"], current["value"], current["write_count"]), (6, 6, 2)
        )

    def test_editor_waits_for_undelivered_mount_byte_then_accepts_change(self):
        self.declare()
        self.prepare((6, 6, 8))
        self.mount()
        self.fails("cell-busy", "edit", tray="preview", request="gain", value=9)
        # Same-value calibration remains available while reads are outstanding.
        hold = self.call("edit", tray="preview", request="hold", value=6)
        self.assertFalse(hold["changed"])
        self.pull(1, 1, request="middle")
        gain = self.call("edit", tray="preview", request="gain", value=9)
        self.assertTrue(gain["changed"])
        self.assertEqual(self.call("cells", tray="preview")["cells"], "06090800")
