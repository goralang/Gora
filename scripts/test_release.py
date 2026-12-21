import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import check_repo
from release_audit import pending
import version


class TestSelection(unittest.TestCase):
    def test_paths(self):
        self.assertFalse(check_repo.checks(["README.md", "docs/guides/http.md", ".github/ISSUE_TEMPLATE/config.yml"]))
        for path in ("VERSION", "toolchain/seed.ll.gz", "internal/llvm/runtime/ranges.inc",
                     "internal/llvm/windows.ll", "examples/gorac.gr", "scripts/standalone.py",
                     ".github/workflows/release.yml", "examples/assets/site.css", "new-file"):
            with self.subTest(path=path):
                self.assertTrue(check_repo.checks([path, "README.md"]))

    def test_links(self):
        text = """[local](../file.md#section) [web](https://example.org) `Ok[T](v)`
```gr
main()=>{print(1)}
```
[file](a%20b.md) [local](#发布前检查)"""
        self.assertEqual(list(check_repo.links(text)), [
            ("../file.md", "section"), ("a b.md", ""), ("", "发布前检查"),
        ])
        self.assertEqual(list(check_repo.headings("## 发布前检查\n### CLI usage")), ["发布前检查", "cli-usage"])


class TestVersion(unittest.TestCase):
    def test_base(self):
        with patch.object(version, "VERSION") as file:
            for value in ("1.2.3", "v01.2.3", "v1.02.3", "v1.2.03", "v1.2.3-rc.1", "v1.2", "v1.2.3+local"):
                file.read_text.return_value = value
                with self.assertRaises(ValueError, msg=value):
                    version.target_version()
            file.read_text.return_value = "v10.20.0\n"
            self.assertEqual(version.target_version(), "v10.20.0")

    def test_channels(self):
        args = ("v1.2.3", "0123456789abcdef")
        self.assertEqual(version.build_version(*args, False), "v1.2.3-dev+g0123456789ab")
        self.assertEqual(version.build_version(*args, True), "v1.2.3-dev+g0123456789ab.dirty")
        self.assertEqual(version.build_version(*args, False, rc="12"), "v1.2.3-rc.12")
        for rc in ("0", "01", "1.2", "-1", "", "a"):
            with self.assertRaises(ValueError):
                version.build_version(*args, False, rc=rc)
        for params in ({"tag": args[0]}, {"rc": "1"}):
            with self.assertRaises(ValueError):
                version.build_version(*args, True, **params)
        with self.assertRaises(ValueError):
            version.build_version(*args, False, tag="v1.2.4")
        with patch("version.subprocess.run") as git:
            git.return_value.returncode = 0
            git.return_value.stdout = args[1]
            self.assertEqual(version.build_version(*args, False, tag=args[0]), args[0])
            git.return_value.stdout = "different"
            with self.assertRaises(ValueError):
                version.build_version(*args, False, tag=args[0])


class TestCutover(unittest.TestCase):
    def test_rehearsal(self):
        # A disposable local Git repository and a separate, simulated
        # Release inventory. No remote, credentials or release API.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args, data=None):
                return subprocess.check_output(["git", *args], cwd=repo, input=data).strip()

            git("init", "--quiet")
            tags = ["v1.3.0", "v1.4.0-rc.1", "v1.8.0", "v2.0.0", "v2.1.0", "unclassified"]
            for tag in [*tags, "v1.5.0"]:
                oid = git("hash-object", "-w", "--stdin", data=tag.encode()).decode()
                git("update-ref", "refs/tags/" + tag, oid)
            before = git("show-ref", "--tags")
            snapshot = {i: {"tag_name": name, "draft": i == 2, "prerelease": i == 1,
                            "assets": [f"archive-{i}"]} for i, name in enumerate(tags)}
            current = deepcopy(snapshot)
            reviewed = {0, 1, 2}
            with self.assertRaises(ValueError):
                pending(snapshot, current, reviewed, verified=False)
            for protected in (3, 4, 5, 99):
                with self.assertRaises(ValueError):
                    pending(snapshot, current, reviewed | {protected}, verified=True)
            self.assertEqual(pending(snapshot, current, reviewed, verified=True), [0, 1, 2])
            del current[0]  # interrupt after the first simulated operation
            changed = deepcopy(current)
            changed[1]["assets"].append("new")
            with self.assertRaises(ValueError):
                pending(snapshot, changed, reviewed, verified=True)
            resume = pending(snapshot, current, reviewed, verified=True)
            self.assertEqual(resume, [1, 2])
            for key in resume:
                del current[key]
            self.assertEqual(pending(snapshot, current, reviewed, verified=True), [])
            self.assertEqual(current, {k: snapshot[k] for k in (3, 4, 5)})
            self.assertEqual(before, git("show-ref", "--tags"))


if __name__ == "__main__":
    unittest.main()
