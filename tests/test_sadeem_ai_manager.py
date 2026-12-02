#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit & integration tests for Sadeem AI Manager."""

import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest import mock
import xml.etree.ElementTree as ET
import zipfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP_DIR = os.path.join(REPO_ROOT, "usr/share/sadeem-ai-manager")
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

import engine
import hardware
import app as ai_app


class TestSadeemAIManager(unittest.TestCase):
    def test_catalog_loads_valid_models(self):
        cat = engine.load_catalog()
        self.assertIsInstance(cat, dict)
        self.assertTrue(len(cat.get("models", [])) > 0)
        self.assertTrue(len(cat.get("tiers", [])) > 0)
        for m in cat["models"]:
            self.assertIn("id", m)

    def test_hardware_profiler_and_compatibility_grading(self):
        hw = hardware.profile_hardware()
        self.assertIn("ram_total_gb", hw)
        self.assertIn("cpu_cores", hw)
        small = hardware.evaluate_model_compatibility({"ram_required_gb": 1.5}, {"ram_total_gb": 16, "ram_avail_gb": 12, "vram_gb": 0, "has_cuda": False})
        heavy = hardware.evaluate_model_compatibility({"ram_required_gb": 64.0}, {"ram_total_gb": 8, "ram_avail_gb": 6, "vram_gb": 0, "has_cuda": False})
        self.assertEqual(small["level"], "excellent")
        self.assertEqual(heavy["level"], "too_heavy")

    def test_app_instantiation_and_ui_window(self):
        Adw.init()
        self.assertEqual(ai_app.APP_ID, "org.sadeem.AIManager")
        self.assertIn("ar", ai_app.STRINGS)
        self.assertIn("en", ai_app.STRINGS)

    def test_packaging_launcher_desktop_icons_spec_and_license(self):
        launcher = os.path.join(REPO_ROOT, "usr/bin/sadeem-ai-manager")
        self.assertTrue(os.access(launcher, os.X_OK))
        res = subprocess.run(["bash", "-n", launcher], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

        with open(os.path.join(REPO_ROOT, "usr/share/applications/sadeem-ai-manager.desktop"), "r", encoding="utf-8") as fp:
            desk = fp.read()
        self.assertIn("Exec=/usr/bin/sadeem-ai-manager", desk)
        self.assertIn("StartupWMClass=org.sadeem.AIManager", desk)

        svg = os.path.join(REPO_ROOT, "usr/share/icons/hicolor/scalable/apps/sadeem-ai-manager.svg")
        self.assertTrue(ET.parse(svg).getroot().tag.endswith("svg"))
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "usr/share/icons/hicolor/scalable/apps/org.sadeem.AIManager.svg")))

        with open(os.path.join(REPO_ROOT, "sadeem-ai-manager.spec"), "r", encoding="utf-8") as fp:
            spec = fp.read()
        for tok in ("GPL-3.0-or-later", "BuildArch:      noarch", "pciutils", "%license LICENSE"):
            self.assertIn(tok, spec)
        with open(os.path.join(REPO_ROOT, "LICENSE"), "r", encoding="utf-8") as fp:
            self.assertIn("Version 3, 29 June 2007", fp.read())

    def test_stream_download_rejects_truncated_and_bad_sha256(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "model.gguf")
            payload = b"GGUF" + b"x" * 100

            class _FakeResp(io.BytesIO):
                def __init__(self, data, content_length):
                    super().__init__(data)
                    self.headers = {"Content-Length": str(content_length)}

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    self.close()

            with mock.patch.object(engine, "ensure_dirs"), \
                 mock.patch("urllib.request.urlopen", return_value=_FakeResp(payload[:50], len(payload))):
                with self.assertRaises(RuntimeError):
                    engine._stream_download("https://example.invalid/m.gguf", dest, "Test", None, None)
            self.assertFalse(os.path.exists(dest))
            self.assertFalse(os.path.exists(dest + ".part"))

            # Bad SHA-256 must also reject before replacing dest
            with mock.patch.object(engine, "ensure_dirs"), \
                 mock.patch("urllib.request.urlopen", return_value=_FakeResp(payload, len(payload))):
                with self.assertRaises(RuntimeError):
                    engine._stream_download(
                        "https://example.invalid/m.gguf",
                        dest,
                        "Test",
                        None,
                        None,
                        expected_sha256="0" * 64,
                    )
            self.assertFalse(os.path.exists(dest))
            self.assertFalse(os.path.exists(dest + ".part"))

            # Matching SHA-256 and Content-Length succeeds
            good_sha = hashlib.sha256(payload).hexdigest()
            with mock.patch.object(engine, "ensure_dirs"), \
                 mock.patch("urllib.request.urlopen", return_value=_FakeResp(payload, len(payload))):
                engine._stream_download(
                    "https://example.invalid/m.gguf",
                    dest,
                    "Test",
                    None,
                    None,
                    expected_sha256=good_sha,
                )
            self.assertTrue(os.path.isfile(dest))
            with open(dest, "rb") as f:
                self.assertEqual(f.read(), payload)

    def test_is_model_installed_requires_gguf_magic(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(engine, "MODELS_DIR", tmp):
            model = {"id": "m1", "gguf_filename": "m1.gguf", "vision": False}
            gguf_path = engine.get_model_gguf_path(model)

            # Large enough file (>50MB) with invalid header should fail
            with open(gguf_path, "wb") as f:
                f.seek(51 * 1024 * 1024)
                f.write(b"\x00")
            self.assertFalse(engine.is_model_installed(model))

            # Valid GGUF magic header should pass
            with open(gguf_path, "r+b") as f:
                f.seek(0)
                f.write(b"GGUF")
            self.assertTrue(engine.is_model_installed(model))

    def test_stderr_drain_does_not_block_and_keeps_tail(self):
        mgr = engine.LlamaServerManager()
        # Spawn a python subprocess that writes >100KB (>64KB pipe buffer) to stderr then stays alive
        script = (
            "import sys, time\n"
            "for i in range(1500):\n"
            "    sys.stderr.write(f'line-{i:04d}-' + ('x' * 80) + '\\n')\n"
            "sys.stderr.flush()\n"
            "time.sleep(5)\n"
        )
        proc = subprocess.Popen(
            [sys.executable, "-c", script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        with mgr._lock:
            mgr.proc = proc
            mgr._stderr_lines.clear()
            mgr._stderr_thread = threading.Thread(
                target=mgr._drain_stderr,
                args=(proc.stderr,),
                daemon=True,
            )
            mgr._stderr_thread.start()

        # Wait until drain thread captures the final lines (meaning pipe did not stall at 64KB)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if any(line.startswith("line-1499-") for line in list(mgr._stderr_lines)):
                break
            time.sleep(0.05)

        lines = list(mgr._stderr_lines)
        self.assertEqual(len(lines), 100)
        self.assertTrue(any(line.startswith("line-1499-") for line in lines))
        mgr.stop()
        self.assertIsNone(mgr.proc)
        self.assertTrue(proc.stderr.closed)

    def test_archive_extraction_blocks_tar_and_zip_slip(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = os.path.join(tmp, "bin")
            with mock.patch.object(engine, "DATA_DIR", tmp), \
                 mock.patch.object(engine, "BIN_DIR", bin_dir), \
                 mock.patch.object(engine, "MODELS_DIR", os.path.join(tmp, "models")), \
                 mock.patch.object(engine, "CONFIG_DIR", os.path.join(tmp, "cfg")):

                # Malicious tar with path traversal
                bad_tar = os.path.join(tmp, "bad.tar.gz")
                with tarfile.open(bad_tar, "w:gz") as tf:
                    data = b"pwned"
                    info = tarfile.TarInfo("../evil")
                    info.size = len(data)
                    tf.addfile(info, io.BytesIO(data))
                with self.assertRaises(RuntimeError):
                    engine._extract_llama_archive(bad_tar)

                # Malicious tar with escaping symlink
                bad_sym_tar = os.path.join(tmp, "badsym.tar.gz")
                with tarfile.open(bad_sym_tar, "w:gz") as tf:
                    info = tarfile.TarInfo("llama-server")
                    info.type = tarfile.SYMTYPE
                    info.linkname = "../../etc/passwd"
                    tf.addfile(info)
                with self.assertRaises(RuntimeError):
                    engine._extract_llama_archive(bad_sym_tar)

                # Malicious zip with path traversal
                bad_zip = os.path.join(tmp, "bad.zip")
                with zipfile.ZipFile(bad_zip, "w") as zf:
                    zf.writestr("../evil.txt", "pwned")
                with self.assertRaises(RuntimeError):
                    engine._extract_llama_archive(bad_zip)

                # Valid archive extracts llama-server
                good_tar = os.path.join(tmp, "good.tar.gz")
                with tarfile.open(good_tar, "w:gz") as tf:
                    data = b"#!/bin/sh\necho ok\n"
                    info = tarfile.TarInfo("build/bin/llama-server")
                    info.size = len(data)
                    info.mode = 0o755
                    tf.addfile(info, io.BytesIO(data))
                self.assertTrue(engine._extract_llama_archive(good_tar))
                self.assertTrue(os.path.isfile(os.path.join(bin_dir, "llama-server")))

    def test_llama_server_manager_locking_and_concurrent_stop_start(self):
        mgr = engine.LlamaServerManager()
        self.assertIsInstance(mgr._lock, type(threading.Lock()))

        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = os.path.join(tmp, "bin")
            models_dir = os.path.join(tmp, "models")
            os.makedirs(bin_dir)
            os.makedirs(models_dir)
            srv_path = os.path.join(bin_dir, "llama-server")
            with open(srv_path, "w") as f:
                f.write("#!/bin/sh\nsleep 10\n")
            os.chmod(srv_path, 0o755)
            model = {"id": "m1", "gguf_filename": "m1.gguf", "context_window": 4096}
            with open(os.path.join(models_dir, "m1.gguf"), "wb") as f:
                f.write(b"GGUF")

            with mock.patch.object(engine, "BIN_DIR", bin_dir), \
                 mock.patch.object(engine, "MODELS_DIR", models_dir):
                errors = []

                def _run_start():
                    try:
                        mgr.start(model, {"cpu_cores": 4, "ram_total_gb": 16.0})
                    except Exception as exc:
                        errors.append(exc)

                t = threading.Thread(target=_run_start, daemon=True)
                t.start()
                time.sleep(0.15)
                mgr.stop()
                t.join(timeout=3.0)
                self.assertFalse(t.is_alive())
                self.assertIsNone(mgr.proc)
                # Ensure no AttributeError occurred; superseded error is expected
                for e in errors:
                    self.assertNotIsInstance(e, AttributeError)

    def test_bundled_catalog_priority_over_older_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundled = os.path.join(tmp, "bundled.json")
            cached = os.path.join(tmp, "cached.json")

            with open(bundled, "w", encoding="utf-8") as f:
                json.dump({
                    "schema_version": 1,
                    "updated_at": "2026-11-18",
                    "models": [{"id": "bundled-new"}],
                    "tiers": [{"id": "light"}],
                }, f)

            # Older cache must NOT override newer bundled catalog
            with open(cached, "w", encoding="utf-8") as f:
                json.dump({
                    "schema_version": 1,
                    "updated_at": "2026-10-01",
                    "models": [{"id": "cached-old"}],
                    "tiers": [{"id": "light"}],
                }, f)

            with mock.patch.object(engine, "BUNDLED_CATALOG_FILE", bundled), \
                 mock.patch.object(engine, "CACHED_CATALOG_FILE", cached):
                cat = engine.load_catalog()
                self.assertEqual(cat["models"][0]["id"], "bundled-new")

            # Strictly newer cache MUST win
            with open(cached, "w", encoding="utf-8") as f:
                json.dump({
                    "schema_version": 2,
                    "updated_at": "2026-12-01",
                    "models": [{"id": "cached-newer"}],
                    "tiers": [{"id": "light"}],
                }, f)

            with mock.patch.object(engine, "BUNDLED_CATALOG_FILE", bundled), \
                 mock.patch.object(engine, "CACHED_CATALOG_FILE", cached):
                cat = engine.load_catalog()
                self.assertEqual(cat["models"][0]["id"], "cached-newer")

        # Verify remote_catalog_url points to the standalone repo
        real_cat = engine.load_catalog()
        self.assertIn("saifdiv432/sadeem-ai-manager", real_cat.get("remote_catalog_url", ""))
        self.assertNotIn("saifdiv432/sadeem/main", real_cat.get("remote_catalog_url", ""))


if __name__ == "__main__":
    unittest.main()
