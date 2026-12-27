"""Use disposable permissions, a separate ledger and no account credentials."""

import io
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from test_research import temporary

from quantlab import cli, machine
from quantlab.errors import PublicError
from quantlab.paper_basket import Broker, PaperBasket
from quantlab.storage import Store


class DevelopmentModeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(temporary()))
        self.mode = self.root / ".quantlab-mode"
        self.enterContext(patch.object(machine, "MODE_FILE", self.mode))
        self.enterContext(patch("quantlab.machine.socket.gethostname", return_value="lab-laptop"))

    def test_only_explicit_permission_for_this_host_works(self):
        self.assertFalse(machine.paper_enabled())
        for value in (b"", b"development", b"paper", b"paper:other", b"paper:*",
                      b"paper:lab-laptop\nextra", b"\xff"):
            self.mode.write_bytes(value)
            self.assertFalse(machine.paper_enabled())
        self.mode.write_text("paper:LAB-LAPTOP\n", encoding="utf-8-sig")
        self.assertTrue(machine.paper_enabled())
        with patch.object(Path, "read_text", side_effect=PermissionError):
            self.assertFalse(machine.paper_enabled())

    def test_block_before_broker_thread_or_budget_changes(self):
        store = Store(self.root / "state")
        broker = Mock()
        basket = PaperBasket(store, broker=broker)
        with patch("quantlab.paper_basket.Thread") as thread:
            with self.assertRaisesRegex(PublicError, "Development mode"):
                basket.command({"action": "start", "reserve": 85})
            with self.assertRaisesRegex(PublicError, "Development mode"):
                basket.one_share("SPY", "sample", submit=True)
            thread.assert_not_called()
        broker.assert_not_called()
        with store.connect() as db:
            self.assertEqual(db.execute("SELECT reserve FROM paper_budget").fetchone()[0], 10)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM paper_basket_orders").fetchone()[0], 0)
        basket.command({"action": "stop"})
        self.assertTrue(basket.stop.is_set())

    def test_live_transport_rechecks_permission_and_preserves_reads(self):
        self.mode.write_text("paper:lab-laptop")
        with patch("quantlab.data.providers.credentials", return_value={
            "ALPACA_API_KEY": "test", "ALPACA_API_SECRET": "test",
        }):
            broker = Broker()
        self.mode.write_text("development")
        with patch("quantlab.paper_basket.urllib.request.build_opener") as opener:
            for side in ("buy", "sell"):
                with self.assertRaisesRegex(PublicError, "Development mode"):
                    broker.order({"side": side})
            with self.assertRaisesRegex(PublicError, "Development mode"):
                broker.cancel("test")
            opener.assert_not_called()
        with patch("quantlab.paper_basket.request_json", return_value=[]) as get:
            with self.assertRaisesRegex(PublicError, "Development mode"):
                PaperBasket(Store(self.root / "state")).cycle(broker)
            get.assert_not_called()
            self.assertEqual(broker.get("/positions"), [])
            get.assert_called_once()

    def test_cli_denies_submission_and_observation_before_opening_store(self):
        for args in (["paper-share", "SPY", "--submit", "--request-id", "test"],
                     ["paper-worker", "--once", "--state-dir", str(self.root)]):
            with patch.object(sys, "argv", ["run.py", *args]), patch.object(cli, "Store") as store:
                with patch("sys.stderr", new_callable=io.StringIO) as stderr:
                    with self.assertRaises(SystemExit) as exc:
                        cli.main()
                self.assertEqual(exc.exception.code, 1)
                self.assertIn("Development mode", stderr.getvalue())
                store.assert_not_called()

    def test_laptop_can_still_start_with_explicit_local_permission(self):
        self.mode.write_text("paper:lab-laptop")
        basket = PaperBasket(Store(self.root / "state"), broker=Mock())
        with patch("quantlab.paper_basket.Thread") as thread:
            basket.command({"action": "start"})
            thread.return_value.start.assert_called_once()
            basket.command({"action": "stop"})
        self.assertTrue(basket.stop.is_set())
