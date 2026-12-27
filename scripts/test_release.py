import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import check_repo
import installers
from standalone import TARGETS, inputs
from release_audit import pending
import version


class TestSelection(unittest.TestCase):
    def test_packaged_examples_keep_their_bytes(self):
        # Archives are checked against a second checkout on a different OS.
        # A text=auto sample can acquire CRLF on Windows and change the
        # bootstrap manifest even if the program accepts both spellings.
        files = inputs("linux/amd64", version.target_version(), "0" * 40)
        examples = sorted(name for name in files if name.startswith("examples/"))
        self.assertIn("examples/readings/sample.json", examples)
        self.assertIn("examples/inventory/sample.json", examples)
        self.assertIn("examples/inventory/valid.json", examples)
        self.assertIn("examples/receiving/sample.json", examples)
        self.assertIn("examples/receiving/valid.json", examples)
        self.assertIn("examples/receiving/rank.json", examples)
        self.assertIn("examples/receiving/rank-valid.json", examples)
        raw = subprocess.check_output(["git", "check-attr", "-z", "text", "eol", "--", *examples],
                                      cwd=check_repo.ROOT)
        attrs = raw.decode().split("\0")[2::3]
        self.assertEqual(len(attrs), 2 * len(examples))
        for name, text, eol in zip(examples, attrs[::2], attrs[1::2]):
            with self.subTest(name=name):
                self.assertTrue(text == "unset" or eol == "lf", (name, text, eol))

    def test_language_overrides(self):
        paths = ["examples/gorac.gr", "examples/views/article.html",
                 "examples/views/components/nav.html", "internal/llvm/runtime/ranges.inc"]
        output = subprocess.check_output(["git", "check-attr", "-z", "linguist-language",
                                          "linguist-detectable", "--", *paths], cwd=check_repo.ROOT)
        values = output.decode().split("\0")[2::3]
        self.assertEqual(values, ["Text", "false", "HTML", "unspecified",
                                  "HTML", "unspecified", "C", "unspecified"])

    def test_native_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, content in [("toolchain/bootstrap.py", ""), ("internal/llvm/server.PY", ""),
                                  ("examples/editor.gr", 'main()=>print("GORA_PYTHON")'),
                                  ("toolchain/build.sh", "exec python3 helper"),
                                  ("internal/llvm/host.c", '#include "Python.h"')]:
                path = root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text(content)
                with self.subTest(name=name), self.assertRaises(SystemExit):
                    check_repo.check_boundary(root, [name])
            (root / "scripts").mkdir()
            (root / "scripts/check.py").write_text("print(42)")
            check_repo.check_boundary(root, ["scripts/check.py"])

    def test_paths(self):
        self.assertFalse(check_repo.checks(["README.md", "docs/guides/http.md", ".github/ISSUE_TEMPLATE/config.yml"]))
        for path in ("VERSION", "docs/SYNTAX.md", "docs/LANGUAGE.md",
                     "toolchain/seed.ll.gz", "internal/llvm/runtime/ranges.inc",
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


class TestInstallers(unittest.TestCase):
    def test_platforms(self):
        names = [n for host in TARGETS for n in installers.names("v2.0.1", host)]
        self.assertEqual(len(set(names)), 8)
        for arch in ("amd64", "arm64"):
            for os_name, ext in [("linux", "deb"), ("linux", "rpm"), ("windows", "exe"), ("darwin", "pkg")]:
                self.assertIn(f"gorac_v2.0.1_{os_name}_{arch}.{ext}", names)

    def test_macos_paths_and_uninstaller(self):
        with tempfile.TemporaryDirectory() as tmp:
            sdk = Path(tmp) / "sdk"
            sdk.mkdir()
            (sdk / "gorac").touch()
            (sdk / "a user's file.gr").touch()
            root = Path(tmp) / "package"
            entry, script = installers.macos_tree(root, sdk)
            self.assertEqual(entry.read_bytes(), b"/usr/local/bin\n")
            self.assertEqual((root / "usr/local/bin/gorac").resolve(), root / "usr/local/lib/gora/gorac")
            subprocess.run(["sh", "-n", script], check=True)
            self.assertNotIn("rm -r", script.read_text())
            self.assertIn("rm -f ./gorac", script.read_text())

    def test_versions(self):
        self.assertEqual(installers.package_version("v2.0.1-dev+gabcdef.dirty"), "2.0.1~dev.gabcdef.dirty")
        self.assertEqual(installers.package_version("v2.0.1-rc.12"), "2.0.1~rc.12")
        self.assertEqual(installers.package_version("v2.0.1"), "2.0.1")

    def test_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            args = folder, "v2.0.1", "linux/arm64"
            a, b = installers.names(*args[1:])
            for name in (a, b):
                (folder / name).write_bytes(name.encode())
            receipt = {n: installers.digest(folder / n) for n in (a, b)}
            self.assertEqual(installers.verify(*args, receipt), [f"{receipt[n]}  {n}\n" for n in (a, b)])
            for invalid in (None, {}, {a: receipt[a]}, {**receipt, "other": "bad"}, {**receipt, b: receipt[a]}):
                with self.assertRaises(SystemExit):
                    installers.verify(*args, invalid)
            (folder / a).write_bytes(b"changed")
            with self.assertRaises(SystemExit):
                installers.verify(*args, receipt)
            (folder / a).unlink()
            with self.assertRaises(SystemExit):
                installers.verify(*args, receipt)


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
