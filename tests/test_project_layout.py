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
    def test_readme_matches_tabs_and_strategy_catalog(self):
        from quantlab.strategies import catalog

        guide = (ROOT / "README.md").read_text("utf8")
        html = (ROOT / "src/quantlab/ui/index.html").read_text("utf8")
        tabs = re.findall(r'<button data-tab="[^"]+"[^>]*>([^<]+)', html)
        self.assertTrue(tabs)
        for label in tabs:
            self.assertIn(f"| {label.strip()} |", guide)
        self.assertIn(f"lists {len(catalog())} research entries", guide)
        self.assertIn("\n| Module | Idea | Data |\n", guide)
        for module in re.findall(r"`([a-z0-9_]+\.py)`", guide.split("## Strategy library")[1].split("## ")[0]):
            self.assertTrue((ROOT / "src/quantlab/strategies" / module).is_file(), module)

    def test_dashboard_collectors_exist(self):
        for _, name, _ in COLLECTORS:
            path = ROOT / "scripts" / f"collect_{name}.py"
            self.assertTrue(path.is_file(), str(path))

    def test_sample_sweep_only_selects_regular_session_strategies(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            from verify_sample import sample_plan
        finally:
            sys.path.pop(0)
        from quantlab.strategies import catalog

        selected, excluded = sample_plan()
        ids = {s["id"] for s in selected}
        self.assertTrue(ids.isdisjoint(excluded))
        self.assertEqual(ids | set(excluded), {s["id"] for s in catalog()})
        self.assertEqual(set(excluded), {"highest_volume_day", "sip_night_momentum", "sip_night_reversal"})
        self.assertTrue({"overnight", "overnight_weekend"} <= ids)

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

    def test_dependency_check_rejects_unpinned_tampered_and_flagged_releases(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            from check_dependencies import pins, verify
        finally:
            sys.path.pop(0)
        with self.assertRaises(ValueError):
            list(pins("package>=1"))
        for file in ("requirements.txt", "requirements-dev.txt"):
            self.assertTrue(list(pins((ROOT / file).read_text("utf8"))))
        release = {"urls": [{"packagetype": "bdist_wheel", "yanked": False,
                             "digests": {"sha256": "a" * 64}}], "vulnerabilities": []}
        verify(release, {"a" * 64})
        with self.assertRaises(ValueError):
            verify(release, {"b" * 64})
        release["vulnerabilities"].append({"id": "test-advisory"})
        with self.assertRaisesRegex(ValueError, "test-advisory"):
            verify(release, {"a" * 64})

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
