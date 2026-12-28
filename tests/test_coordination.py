"""Two disposable clones and a local bare remote. No GitHub, API keys or worker."""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir, redirect_stdout
from functools import partial
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import coordinate as c


def command(*args):
    with patch.object(sys, "argv", ["coordinate", *args]), redirect_stdout(io.StringIO()) as out:
        c.main()
        return out.getvalue()


def claim(number, *files, pc="desktop", study=False):
    return command(
        "start", "--issue", str(number), "--pc", pc, "--slug", "work",
        "--title", "Test work", "--files", *files,
        *(["--hypothesis", f"Question {number}", "--datasets", "data-v1",
           "--assumptions", "2026, costs included"] if study else []),
    )


class ScopeTests(unittest.TestCase):
    def test_bad_paths_and_private_data(self):
        for p in ("/app", "C:\\keys", "a/../b", ".", "a//b", "src/*", "VAR/data",
                  "foo/.env", "private.db", ".git/config", ".quantlab-mode", "test\nfile"):
            with self.subTest(p=p), self.assertRaises(c.Stop):
                c.paths([p])
        self.assertEqual(c.paths(["tests\\test_{cycle}.py"], "033"), ["tests/test_033.py"])

    def test_case_insensitive_directory_claims_and_duplicate_research(self):
        task = dict(issue=9, state="blocked", pc="desktop", files=["src/Foo/file.py"],
                    hypothesis="Pressure at the close")
        mine = dict(issue=1, files=["src/food"])
        c.conflicts({"9": task}, mine)
        for p in ["src", "SRC/foo/file.py", "src/foo/file.py/a"]:
            with self.assertRaises(c.Stop):
                c.conflicts({"9": task}, dict(mine, files=[p]))
        with self.assertRaisesRegex(c.Stop, "hypothesis"):
            c.conflicts({"9": task}, dict(mine, hypothesis="pressure at the CLOSE"))

    def test_failed_checks_block_publication(self):
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1)):
            with self.assertRaisesRegex(c.Stop, "Checks failed"):
                c.tests()


class CloneTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.pc = self.home / "desktop"
        self.other = self.home / "laptop"
        self.remote = self.home / "remote.git"
        self.pc.mkdir()
        self.enterContext(chdir(self.pc))
        env = dict(os.environ)
        env.update({
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
            "GIT_ALLOW_PROTOCOL": "file",
        })
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                  "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
            env.pop(k, None)
        # Keep test-only Git settings in children, preserving the caller's environment.
        self.enterContext(patch.object(c.subprocess, "run", partial(subprocess.run, env=env)))
        c.git("init", "--bare", "-b", "dev", str(self.remote))
        c.git("init", "-b", "dev")
        Path("docs").mkdir()
        Path(c.LOG).write_text("## 032 Previous study\n")
        c.git("add", ".")
        c.git("commit", "-m", "baseline")
        self.base = c.head()
        c.git("remote", "add", "origin", str(self.remote))
        c.git("push", "-u", "origin", "dev")
        c.git("push", "origin", "HEAD:main")
        c.save(None, {}, "Initialize board")
        c.git("clone", str(self.remote), str(self.other))
        for location in (self.pc, self.other):
            with chdir(location):
                c.git("config", "--local", "quantlab.machineRole", "development")

    def denied(self, text, callback, *args, **kwargs):
        with patch("sys.stderr", new_callable=io.StringIO) as stderr:
            with self.assertRaises(SystemExit) as exc:
                callback(*args, **kwargs)
        self.assertEqual(exc.exception.code, 1)
        self.assertIn(text, stderr.getvalue())

    def test_paper_checkout_and_unset_role_are_rejected(self):
        c.git("switch", "main")
        self.denied("paper checkout", command, "board")
        c.git("switch", "dev")
        Path(".quantlab-mode").write_text("paper:example")
        self.denied("permission", command, "board")
        Path(".quantlab-mode").unlink()
        c.git("config", "--unset", "quantlab.machineRole")
        self.denied("development clone", command, "board")

    def test_stale_board_cannot_replace_winner_or_partially_publish(self):
        claim(11, "docs")
        first, old = c.fetch()
        with chdir(self.other):
            self.denied("Reserved by #11", claim, 12, "DOCS/new.md", pc="laptop")
            self.assertEqual(c.branch(), "dev")
            claim(12, "src", pc="laptop")
        Path("docs/a").write_text("first")
        c.git("add", ".")
        c.git("commit", "-m", "work")
        with self.assertRaises(c.Stop):
            c.save(first, old, "Stale publish", c.head())
        _, tasks = c.fetch()
        self.assertEqual(set(tasks), {"11", "12"})
        self.assertEqual(c.git("rev-parse", c.DEV), self.base)
        self.assertFalse(c.git("ls-remote", "origin", "refs/heads/" + c.branch()))
        with patch("time.sleep", side_effect=KeyboardInterrupt), patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit) as stop:
                command("check", "--watch", "60")
            self.assertEqual(stop.exception.code, 130)
        self.denied("Wrong issue", command, "cancel", "--issue", "12", "--note", "wrong")
        command("cancel", "--issue", "11", "--note", "abandoned")
        with chdir(self.other):
            command("reserve", "docs")
            self.assertIn("abandoned", command("board"))

    def test_parallel_research_and_safe_integration(self):
        claim(21, "study_{cycle}.py", study=True)
        Path("study_033.py").write_text("# study\n")
        Path("extra.py").write_text("# new\n")
        self.denied("Unreserved", command, "check")
        command("reserve", "extra.py", c.LOG)
        with chdir(self.other):
            claim(22, "study_{cycle}.py", pc="laptop", study=True)
            self.assertIn("study_034.py", command("board"))
            self.denied("Reserved by #21", command, "reserve", c.LOG)
            Path("study_034.py").write_text("# parallel\n")
            c.git("add", ".")
            c.git("commit", "-m", "parallel work")
        c.git("add", ".")
        c.git("commit", "-m", "study")
        self.denied("Append", command, "publish", "--note", "no evidence")
        with Path(c.LOG).open("a") as log:
            log.write("\n## 033 Evidence and rejection\n")
        c.git("commit", "-am", "evidence")
        command("update", "testing", "--note", "testing")
        with patch.object(c, "tests", side_effect=c.Stop("Checks failed")):
            self.denied("Checks failed", command, "publish", "--note", "failed")
        self.assertEqual(c.owned(c.fetch()[1])["state"], "testing")
        with patch.object(c, "tests") as checks:
            command("publish", "--note", "negative net, rejected, stop")
            checks.assert_called_once()
        self.assertEqual(c.branch(), "dev")
        with chdir(self.other):
            self.denied("dev advanced", command, "publish", "--note", "review")
            c.git("merge", "--no-edit", "origin/dev")
            command("reserve", c.LOG)
            with Path(c.LOG).open("a") as log:
                log.write("\n## 034 Parallel evidence\n")
            c.git("commit", "-am", "other evidence")
            with patch.object(c, "tests"):
                command("publish", "--note", "inconclusive, hold")
            self.assertEqual(c.branch(), "dev")
            self.assertTrue(Path("study_033.py").is_file())
            self.assertTrue(Path("study_034.py").is_file())
            self.assertEqual(c.git("rev-parse", "origin/main"), self.base)
            tasks = c.fetch()[1]
            self.assertTrue(all(t["state"] == "done" for t in tasks.values()))
            self.assertEqual(c.next_cycle(tasks), "035")
