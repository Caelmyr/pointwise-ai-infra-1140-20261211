from filmrack.capture import service as capture
from filmrack.contracts import Trouble
from filmrack.expansion import service as expansion
from filmrack.frames import service as frames
from filmrack.ledger import service as ledger
from filmrack.ledger.store import Vault
from filmrack.mapping import service as mapping
from filmrack.readers import service as readers
from filmrack.trays import service as trays

ACTIONS = {
    action.__name__.replace("_", "-"): action
    for action in (
        capture.begin,
        capture.feed,
        capture.capture_state,
        capture.seal,
        capture.raw_range,
        capture.transfer_page,
        capture.feed_receipt,
        expansion.decode,
        expansion.publish,
        expansion.tile_slice,
        expansion.opcode_summary,
        expansion.tile_list,
        expansion.source_trace,
        frames.report,
        frames.frame_page,
        frames.frame_summary,
        ledger.timeline,
        ledger.tally,
        mapping.mount,
        mapping.mounting,
        mapping.layouts,
        mapping.all_views,
        mapping.occupancy,
        mapping.projected_window,
        readers.pull,
        readers.reader_state,
        readers.pull_receipt,
        readers.pull_page,
        readers.reader_summary,
        readers.read_activity,
        trays.declare,
        trays.edit,
        trays.cells,
        trays.physical_slice,
        trays.edit_receipt,
        trays.edit_page,
        trays.editor_cell,
    )
}
CHANGE = frozenset(
    ("begin", "feed", "seal", "publish", "mount", "pull", "declare", "edit")
)


class Station:
    def __init__(self, db):
        self.vault = Vault(db)

    def dispatch(self, action, data):
        handler = ACTIONS.get(action)
        if handler is None:
            raise Trouble("action", "Unknown preview operation", 404)
        with self.vault.work(action in CHANGE) as tx:
            return handler(tx, data)

    def close(self):
        self.vault.close()
