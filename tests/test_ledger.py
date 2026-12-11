import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import Request, urlopen

from filmrack.httpd import PreviewHTTP
from filmrack.station import Station
from filmrack.workload import frame

from tests import Lab


class TestLedger(Lab):
    def test_transaction_aborts_item_and_log_together(self):
        with self.assertRaises(ValueError):
            with self.station.vault.work(True) as tx:
                tx.put("sample", "film", "r", {"x": 1})
                tx.record("film", "sample", {})
                raise ValueError("abort")
        with self.station.vault.work(False) as tx:
            self.assertIsNone(tx.get("sample", "film", "r"))
            self.assertEqual(tx.tally("film"), {})

    def test_cursor_is_owner_scoped_and_resumable(self):
        self.prepare()
        self.declare()
        self.mount()
        page = self.call("timeline", owner="preview", after=0, limit=1)
        second = self.call("timeline", owner="preview", after=page["next"], limit=9)
        self.assertEqual([event["action"] for event in page["events"]], ["declared"])
        self.assertEqual([event["action"] for event in second["events"]], ["mounted"])

    def test_no_write_on_empty_timeline_read(self):
        for _ in range(2):
            page = self.call("timeline", owner="empty", after=12, limit=2)
            self.assertEqual(page, {"owner": "empty", "next": 12, "events": []})
        self.assertEqual(self.call("tally", owner="empty")["total"], 0)

    def test_process_resumes_split_inside_escape_byte(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "station.sqlite"
            station = Station(path)
            tape = frame([126, 125], 3)
            cut = tape.index(125) + 1
            station.dispatch("begin", {"capture": "film"})
            station.dispatch(
                "feed",
                dict(capture="film", request="before", offset=0, hex=tape[:cut].hex()),
            )
            station.close()
            command = [sys.executable, "-m", "filmrack", "--db", str(path)]
            body = dict(
                capture="film", request="after", offset=cut, hex=tape[cut:].hex()
            )
            second = subprocess.check_output(
                command + ["feed", json.dumps(body)], text=True
            )
            self.assertEqual(json.loads(second)["trusted"], 1)
            result = Station(path)
            self.assertEqual(
                result.dispatch("decode", {"capture": "film", "start": 0})["hex"],
                "7e7d",
            )
            result.close()

    def test_real_http_routes_and_persistent_writes(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "station.sqlite"
            station = Station(path)
            with PreviewHTTP("127.0.0.1", 0, station) as server:
                worker = Thread(
                    target=server.serve_forever, kwargs={"poll_interval": 0.02}
                )
                worker.start()
                root = f"http://127.0.0.1:{server.server_port}"
                try:
                    with urlopen(root + "/routes", timeout=2) as response:
                        self.assertIn("/actions/pull", json.load(response)["POST"])
                    request = Request(
                        root + "/actions/begin", data=b'{"capture":"film"}'
                    )
                    with urlopen(request, timeout=2) as response:
                        self.assertEqual(json.load(response)["offset"], 0)
                finally:
                    server.shutdown()
                    worker.join()
            station.close()
            reopened = Station(path)
            self.assertEqual(reopened.dispatch("tally", {"owner": "film"})["total"], 1)
            reopened.close()

    def test_read_only_disk_connection_can_open_under_writer(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "station.sqlite"
            station = Station(path)
            with station.vault.work(True):
                recovery = Station(path)
                self.assertEqual(
                    recovery.dispatch("tally", {"owner": "film"})["total"], 0
                )
                recovery.close()
            station.close()
