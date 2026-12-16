"""Guard the paths used by the dashboard, scheduled scripts and local guides."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from quantlab.research_refresh import COLLECTORS


class ProjectLayoutTests(unittest.TestCase):
    def test_dashboard_collectors_exist(self):
        for _, name, _ in COLLECTORS:
            path = ROOT / "scripts" / f"collect_{name}.py"
            self.assertTrue(path.is_file(), str(path))

    def test_paper_commands_load_in_fresh_processes(self):
        # --help exercises the imports before any data collection or plan writes.
        for script in (
            "collect_portfolio_insiders",
            "prepare_insider_portfolio",
            "insider_shadows",
            "seed_weekly_adaptive",
        ):
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, "-B", f"scripts/{script}.py", "--help"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=45,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("--help", result.stdout)

    def test_local_guide_links(self):
        guides = [
            ROOT / "README.md",
            ROOT / "AGENTS.md",
            *(ROOT / "docs").rglob("*.md"),
            *(ROOT / "archive").rglob("*.md"),
        ]
        for guide in guides:
            for link in re.findall(r"\]\(([^)]+)\)", guide.read_text(encoding="utf-8")):
                target = link.strip("<>").split("#")[0]
                if not target or ":" in target:
                    continue
                path = (guide.parent / target).resolve()
                # Reports and screenshots are local artifacts, absent on a clean checkout.
                if path.is_relative_to(ROOT / "var") or path.is_relative_to(
                    ROOT / "docs" / "screenshots"
                ):
                    continue
                with self.subTest(guide=guide.name, link=link):
                    self.assertTrue(path.exists(), str(path))
