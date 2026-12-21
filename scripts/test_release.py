import unittest
from unittest.mock import patch

import check_repo
import version


class TestSelection(unittest.TestCase):
    def test_paths(self):
        for paths, expected in [
            (["README.md", "docs/guides/http.md", ".github/ISSUE_TEMPLATE/config.yml"], (False, False)),
            (["internal/parser/parser.go", "README.md"], (True, False)),
            (["internal/llvm/values.ll"], (True, True)),
            (["internal/llvm/darwin.ll"], (True, True)),
            (["internal/llvm/runtime.ll"], (True, True)),
            (["internal/codegen/runtime.go.tmpl"], (True, True)),
            (["internal/value/containers.go"], (True, True)),
            (["internal/value/value.go"], (True, True)),
            (["go.mod"], (True, False)),
            (["scripts/package.py"], (True, True)),
            ([".github/workflows/release.yml"], (True, True)),
            (["examples/assets/site.css"], (True, True)),
            (["cmd/gorac/VERSION"], (True, True)),
            (["new-file"], (True, False)),
        ]:
            with self.subTest(paths=paths):
                self.assertEqual(check_repo.checks(paths), expected)

    def test_links(self):
        text = """[local](../file.md#section) [web](https://example.org) `Ok[T](v)`
```go
func f[T any](v T) {}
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


if __name__ == "__main__":
    unittest.main()
