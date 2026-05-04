from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PackageSmokeTests(unittest.TestCase):
    def test_help_commands_work(self):
        for script in ["xhs_download.py", "xhs_author.py", "xhs_profile_covers.py", "validate_manifest.py"]:
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / script), "--help"],
                text=True,
                capture_output=True,
            )
            self.assertIn(proc.returncode, {0, 2})
            self.assertTrue(proc.stdout or proc.stderr)

    def test_no_private_absolute_paths(self):
        forbidden = [
            "/" + "Users/bigcongcong/" + "Synology" + "Drive",
            "/" + "Users/bigcongcong/.codex",
            "/" + "private/tmp",
        ]
        for path in ROOT.rglob("*"):
            if path.is_dir() or ".git" in path.parts or path.suffix in {".pyc", ".webp", ".jpg", ".png"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for needle in forbidden:
                self.assertNotIn(needle, text, f"{needle} leaked in {path}")

    def test_manifest_validator_accepts_good_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img = root / "001.webp"
            img.write_bytes(b"RIFFxxxxWEBP")
            manifest = root / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "collectedCount": 1,
                        "downloadedCount": 1,
                        "failedCount": 0,
                        "items": [{"file": str(img), "bytes": img.stat().st_size}],
                    }
                ),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "validate_manifest.py"), str(manifest)],
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("PASS", proc.stdout)


if __name__ == "__main__":
    unittest.main()
