import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/install_skill.py"
BEGIN = b"<!-- MAKER-SELLING-REGISTER:START -->"
END = b"<!-- MAKER-SELLING-REGISTER:END -->"


def snapshot(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class InstallerTests(unittest.TestCase):
    def __init__(self, methodName="runTest"):
        super().__init__(methodName)
        self.run_dir = Path()
        self.root = Path()
        self.source = Path()
        self.target = Path()
        self.backups = Path()
        self.routes = []
        self.calls = []
        self.observations = []
        self.original_routes = []

    def setUp(self):
        evidence = os.environ.get("INSTALLER_TEST_EVIDENCE_DIR")
        if evidence:
            Path(evidence).mkdir(parents=True, exist_ok=True)
            self.run_dir = Path(tempfile.mkdtemp(prefix=self._testMethodName + "-", dir=evidence))
        else:
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            self.run_dir = Path(temp.name)
        self.root = self.run_dir / "sandbox"
        self.source = self.root / "source"
        self.target = self.root / "installed/canonical"
        self.backups = self.root / "backups"
        self.routes = [self.root / name / "SKILL.md" for name in ("omo", "gjc", "aside")]
        self.calls = []
        self.observations = []
        files = {
            "SKILL.md": b"---\nname: maker-selling-register\n---\n"
                        b"scripts/maker_ui_extract.js scripts/build_registration_evidence.py\n"
                        b"scripts/collect_fixture.cjs references/contract.md tests/collector.test.cjs\n",
            "scripts/build_registration_evidence.py": b"print('adapter')\n",
            "scripts/maker_ui_extract.js": b"({source: 'maker_ui'})\n",
            "scripts/collect_fixture.cjs": b"require('./fixture_dom.cjs');\n",
            "scripts/fixture_dom.cjs": b"module.exports = {};\n",
            "scripts/fixture_tree.py": b"print('{}')\n",
            "references/contract.md": b"contract\n",
            "tests/collector.test.cjs": b"require('node:test');\n",
        }
        for name, data in files.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.original_routes = []
        for index, route in enumerate(self.routes):
            data = ("---\nname: naver-coupang-register\n---\n"
                    "F12 생략 금지. 모든 상품명·태그 확정 근거는 F12 다.\n"
                    "최종 승인과 쿠팡 자체 근거 필수.\n").encode("utf-8")
            if index == 1:
                data = b"\xef\xbb\xbf" + data.replace(b"\n", b"\r\n")
            route.parent.mkdir(parents=True)
            route.write_bytes(data)
            self.original_routes.append(data)
        (self.root / "unrelated.bin").write_bytes(bytes(range(256)))

    def tearDown(self):
        (self.run_dir / "evidence.json").write_text(json.dumps({
            "scenario": self._testMethodName, "invocations": self.calls,
            "observations": self.observations, "final_snapshot": snapshot(self.root),
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    def cli(self, *args, expected=0):
        command = [sys.executable, "-B", str(SCRIPT), "--source", str(self.source),
                   "--target", str(self.target), "--backup-dir", str(self.backups)]
        for route in self.routes:
            command += ["--route", str(route)]
        command += list(map(str, args))
        result = subprocess.run(command, capture_output=True, encoding="utf-8",
                                env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.calls.append({"command": command, "expected_exit": expected,
                           "exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr})
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        return json.loads(result.stdout if expected == 0 else result.stderr)

    def unchanged(self, before):
        after = snapshot(self.root)
        self.observations.append({"before": before, "after": after, "bytes_unchanged": before == after})
        self.assertEqual(before, after)

    def test_dry_run_and_missing_installed_validation_write_nothing(self):
        before = snapshot(self.root)
        self.assertEqual(self.cli()["status"], "dry_run")
        self.cli("--dry-run")
        self.cli("--validate", expected=1)
        self.unchanged(before)
        self.assertFalse(self.backups.exists())
        self.assertFalse(self.target.exists())

    def test_install_repeat_rollback_repeat_and_reinstall(self):
        self.target.mkdir(parents=True)
        (self.target / "SKILL.md").write_bytes(b"old\x00\xff\r\n")
        (self.target / "unrelated.txt").write_bytes(b"keep me")
        before = snapshot(self.root)
        result = self.cli("--install")
        manifest = Path(result["manifest"])
        for path in self.source.rglob("*"):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (self.target / path.relative_to(self.source)).read_bytes())
        for route, original in zip(self.routes, self.original_routes):
            data = route.read_bytes()
            self.assertEqual(data.count(BEGIN), 1)
            newline = b"\r\n" if b"\r\n" in original else b"\n"
            end = data.index(END) + len(END) + len(newline)
            self.assertEqual(data[:data.index(BEGIN)] + data[end:], original)
            block_start = data.index(BEGIN) + len(BEGIN)
            block_end = data.index(END)
            self.assertTrue(data[block_start:block_end].strip())
        installed = snapshot(self.root)
        self.assertEqual(self.cli("--install")["status"], "unchanged")
        self.assertEqual(self.cli("--validate")["status"], "validated")
        self.unchanged(installed)
        self.cli("--rollback", manifest)
        restored = {k: v for k, v in snapshot(self.root).items() if not k.startswith("backups/")}
        self.observations.append({"original": before, "restored": restored, "byte_exact": restored == before})
        self.assertEqual(restored, before)
        rolled_back = snapshot(self.root)
        self.assertEqual(self.cli("--rollback", manifest)["restored"], 0)
        self.unchanged(rolled_back)
        self.assertEqual(self.cli("--install")["status"], "installed")
        self.cli("--validate")

    def test_new_target_removed_on_rollback(self):
        manifest = self.cli("--install")["manifest"]
        self.cli("--rollback", manifest)
        self.assertFalse(self.target.parent.exists())
        self.observations.append({"created_target_parent_removed": not self.target.parent.exists()})

    def test_missing_source_and_required_links_fail_without_writes(self):
        for name in ("SKILL.md", "scripts/build_registration_evidence.py",
                     "scripts/maker_ui_extract.js", "scripts/collect_fixture.cjs",
                     "scripts/fixture_dom.cjs", "scripts/fixture_tree.py",
                     "references/contract.md", "tests/collector.test.cjs"):
            with self.subTest(name=name):
                path = self.source / name
                original = path.read_bytes()
                path.unlink()
                before = snapshot(self.root)
                self.cli("--install", expected=1)
                self.unchanged(before)
                path.write_bytes(original)

    def test_later_edits_prevent_any_rollback_mutation(self):
        manifest = self.cli("--install")["manifest"]
        self.routes[-1].write_bytes(b"later user edit")
        before = snapshot(self.root)
        self.assertIn("later edits", self.cli("--rollback", manifest, expected=1)["error"])
        self.unchanged(before)

    def test_corrupt_backup_prevents_any_rollback_mutation(self):
        manifest_path = Path(self.cli("--install")["manifest"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        entry = next(e for e in manifest["entries"] if e["backup"])
        (manifest_path.parent / entry["backup"]).write_bytes(b"corruption")
        before = snapshot(self.root)
        self.assertIn("checksum", self.cli("--rollback", manifest_path, expected=1)["error"])
        self.unchanged(before)

    def test_invalid_route_and_overlapping_paths_fail_without_writes(self):
        before = snapshot(self.root)
        self.cli("--install", "--target", self.source, expected=1)
        self.unchanged(before)
        self.routes[0].write_bytes(self.original_routes[0] + END + BEGIN)
        before = snapshot(self.root)
        self.cli("--install", expected=1)
        self.unchanged(before)

    def test_prepared_manifest_recovers_interrupted_install(self):
        path = Path(self.cli("--install")["manifest"])
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["status"] = "prepared"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        entry = manifest["entries"][0]
        Path(entry["path"]).unlink()
        self.cli("--rollback", path)
        self.assertFalse(self.target.exists())
        for route, original in zip(self.routes, self.original_routes):
            self.assertEqual(route.read_bytes(), original)
        self.observations.append({"partial_install_recovered": True})


if __name__ == "__main__":
    unittest.main(verbosity=2)
