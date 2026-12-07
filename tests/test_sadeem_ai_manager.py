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


class TestPhase1AuditAIManagerFixes(unittest.TestCase):
    def test_model_path_traversal_and_url_scheme_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(engine, "MODELS_DIR", tmp):
            outside_file = os.path.join(tmp, "..", "outside_model.gguf")
            bad_models = [
                {"id": "bad1", "gguf_filename": "../../outside.gguf", "vision": False},
                {"id": "bad2", "gguf_filename": "/etc/passwd", "vision": False},
                {"id": "../../bad3", "vision": False},
                {"id": "ok", "gguf_filename": "ok.gguf", "vision": True, "mmproj_filename": "../evil.gguf"},
            ]
            for bm in bad_models[:3]:
                with self.assertRaises(ValueError):
                    engine.get_model_gguf_path(bm)
                self.assertFalse(engine.is_model_installed(bm))
                engine.delete_model_files(bm)
            with self.assertRaises(ValueError):
                engine.get_model_mmproj_path(bad_models[3])

            # Non-http/https schemes and unsafe hf_repo rejected
            dest = os.path.join(tmp, "m.gguf")
            with self.assertRaises(ValueError):
                engine._stream_download("file:///etc/passwd", dest, "Test", None, None)
            with self.assertRaises(ValueError):
                engine._stream_download("", dest, "Test", None, None)
            with self.assertRaises(ValueError):
                engine._resolve_hf_url("https://evil.invalid/repo", "m.gguf")
            self.assertIsNone(engine.refresh_catalog_remote({"remote_catalog_url": "file:///etc/passwd"}))
            self.assertFalse(os.path.exists(outside_file))

    def test_stream_download_removes_part_on_io_error_and_atomic_cuda_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "broken.gguf")

            class _ExplodingResp:
                headers = {"Content-Length": "100"}

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def read(self, _n):
                    raise OSError("Simulated disk/network failure")

            with mock.patch.object(engine, "ensure_dirs"), \
                 mock.patch("urllib.request.urlopen", return_value=_ExplodingResp()):
                with self.assertRaises(OSError):
                    engine._stream_download("https://example.invalid/m.gguf", dest, "Broken", None, None)
            self.assertFalse(os.path.exists(dest + ".part"))

            # ensure_llama_server prefers CUDA across older release when newest lacks CUDA,
            # and leaves BIN_DIR clean if cudart download is cancelled
            bin_dir = os.path.join(tmp, "bin")
            os.makedirs(bin_dir, exist_ok=True)
            tar_bytes_io = io.BytesIO()
            with tarfile.open(fileobj=tar_bytes_io, mode="w:gz") as tf:
                data = b"#!/bin/sh\necho ok\n"
                info = tarfile.TarInfo("llama-server")
                info.size = len(data)
                info.mode = 0o755
                tf.addfile(info, io.BytesIO(data))
            tar_payload = tar_bytes_io.getvalue()

            fake_releases = [
                {"assets": [{"name": "llama-b2-bin-ubuntu-x64.tar.gz", "browser_download_url": "https://ex/cpu.tar.gz"}]},
                {"assets": [
                    {"name": "llama-b1-bin-ubuntu-cuda-12.4-x64.tar.gz", "browser_download_url": "https://ex/cuda.tar.gz"},
                    {"name": "cudart-llama-b1-bin-ubuntu-cuda-12.4-x64.tar.gz", "browser_download_url": "https://ex/cudart.tar.gz"},
                ]},
            ]

            seen_urls = []
            def fake_stream(url, dst_p, _lbl, _cb, _ev, **_kw):
                seen_urls.append(url)
                if "cudart" in url:
                    raise engine.DownloadCancelled("cancelled cudart")
                with open(dst_p, "wb") as f:
                    f.write(tar_payload)

            class _RelResp:
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def read(self):
                    return json.dumps(fake_releases).encode("utf-8")

            with mock.patch.object(engine, "DATA_DIR", tmp), \
                 mock.patch.object(engine, "BIN_DIR", bin_dir), \
                 mock.patch.object(engine, "MODELS_DIR", os.path.join(tmp, "models")), \
                 mock.patch.object(engine, "CONFIG_DIR", os.path.join(tmp, "cfg")), \
                 mock.patch("urllib.request.urlopen", return_value=_RelResp()), \
                 mock.patch.object(engine, "_stream_download", side_effect=fake_stream):
                with self.assertRaises(engine.DownloadCancelled):
                    engine.ensure_llama_server({"has_cuda": True})
                self.assertEqual(seen_urls, ["https://ex/cuda.tar.gz", "https://ex/cudart.tar.gz"])
                self.assertFalse(engine.is_llama_server_installed())

    def test_loopback_proxy_bypass_http_error_detail_pdf_and_context_trim(self):
        mgr = engine.LlamaServerManager()
        mgr.proc = mock.MagicMock()
        mgr.proc.poll.return_value = None
        mgr.port = 18080
        mgr.active_model_id = "m1"

        # Loopback opener ignores HTTP_PROXY/ALL_PROXY and surfaces HTTP JSON error details
        http_err = engine.urllib.error.HTTPError(
            "http://127.0.0.1:18080/v1/chat/completions",
            400,
            "Bad Request",
            {},
            io.BytesIO(b'{"error":{"message":"exceed_context_size_error"}}'),
        )
        with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:9", "ALL_PROXY": "http://127.0.0.1:9"}), \
             mock.patch.object(engine, "_local_urlopen", side_effect=http_err) as open_mock:
            try:
                with self.assertRaises(RuntimeError) as ctx:
                    mgr.stream_chat([{"role": "user", "content": "hi"}], on_token=None)
            finally:
                http_err.close()
            open_mock.assert_called_once()
            self.assertIn("HTTP 400: exceed_context_size_error", str(ctx.exception))

        # Missing pdftotext and empty PDF give clear RuntimeError
        with mock.patch("subprocess.run", side_effect=FileNotFoundError("pdftotext")):
            with self.assertRaises(RuntimeError):
                engine.extract_document_text("/tmp/sample.pdf")
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess(["pdftotext"], 0, stdout="   \n", stderr="")):
            with self.assertRaises(RuntimeError):
                engine.extract_document_text("/tmp/blank.pdf")

        # Context trimming preserves system prompt and latest turn while dropping old ones
        msgs = [
            {"role": "system", "content": "SYS"},
            {"role": "user", "content": "old1-" + ("a" * 3000)},
            {"role": "assistant", "content": "old2-" + ("b" * 3000)},
            {"role": "user", "content": "latest question"},
        ]
        trimmed = engine.trim_messages_for_context(msgs, 2048)
        self.assertEqual(trimmed[0]["role"], "system")
        self.assertEqual(trimmed[-1]["content"], "latest question")
        self.assertLess(len(trimmed), len(msgs))

    def test_ui_chat_model_switch_cancels_stream_empty_cancel_history_and_destroy_guards(self):
        Adw.init()
        with mock.patch.object(engine, "load_settings", return_value={"onboarding_done": True, "last_model_id": ""}), \
             mock.patch.object(engine, "save_settings"), \
             mock.patch.object(ai_app.SadeemAIManagerWindow, "start_hardware_profile"), \
             mock.patch.object(ai_app.SadeemAIManagerWindow, "_refresh_catalog_worker"):
            win = ai_app.SadeemAIManagerWindow(None)
            try:
                m1 = {"id": "m1", "name": "Model 1", "vision": False, "context_window": 4096}
                m2 = {"id": "m2", "name": "Model 2", "vision": False, "context_window": 4096}
                win.current_chat_model = m1
                win.chat_streaming = True
                win.chat_cancel_event = threading.Event()
                gen_before = win.chat_generation

                with mock.patch.object(win, "_ensure_server_running_async"):
                    win._select_chat_model(m2, start_server=True)
                self.assertFalse(win.chat_streaming)
                self.assertEqual(win.chat_generation, gen_before + 1)

                # Cancelled empty reply does not append placeholder dash into chat_history
                hist_before = len(win.chat_history)
                body_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                win._on_chat_stream_done(win.chat_generation, body_box, "", "", cancelled=True)
                self.assertEqual(len(win.chat_history), hist_before)

                # Clearing all installed models resets chat history & sets idle status
                win.chat_history.append({"role": "user", "content": "hello"})
                with mock.patch.object(engine, "is_model_installed", return_value=False):
                    win._refresh_chat_model_selector(start_server=False)
                self.assertEqual(len(win.chat_history), 1)
                self.assertEqual(win.chat_stack.get_visible_child_name(), "empty")

                # Destroy guards make idle callbacks safe after window teardown
                win._on_destroy(win)
                self.assertTrue(win._destroyed)
                self.assertFalse(win._on_hardware_ready({"ram_total_gb": 8}))
                self.assertFalse(win._on_download_finished(m1, False, "err"))
                self.assertFalse(win._update_streaming_bubble(win.chat_generation, body_box, "hi"))
                self.assertFalse(win._on_chat_stream_done(win.chat_generation, body_box, "hi", ""))
            finally:
                win.destroy()


class TestPhase2AuditAIManagerFixes(unittest.TestCase):
    def test_strings_and_engine_strings_key_parity_and_user_agent(self):
        self.assertEqual(set(ai_app.STRINGS["ar"].keys()), set(ai_app.STRINGS["en"].keys()))
        for lang_code in ("ar", "en"):
            for k, v in ai_app.STRINGS[lang_code].items():
                self.assertTrue(isinstance(v, str) and len(v.strip()) > 0, f"Empty STRINGS[{lang_code}][{k}]")

        self.assertEqual(set(engine.ENGINE_STRINGS["ar"].keys()), set(engine.ENGINE_STRINGS["en"].keys()))
        for lang_code in ("ar", "en"):
            for k, v in engine.ENGINE_STRINGS[lang_code].items():
                self.assertTrue(isinstance(v, str) and len(v.strip()) > 0, f"Empty ENGINE_STRINGS[{lang_code}][{k}]")

        self.assertIn("saifdiv432/sadeem-ai-manager", engine.USER_AGENT)

    def test_real_window_onboarding_rtl_xalign_and_escape(self):
        Adw.init()
        from gi.repository import Gdk
        hw_sample = {
            "ram_total_gb": 16.0,
            "ram_avail_gb": 12.0,
            "cpu_model": "Ryzen",
            "cpu_cores": 8,
            "has_avx2": True,
            "gpu_name": "AMD",
            "vram_gb": 0.0,
            "has_cuda": False,
            "recommended_tier": "medium",
            "recommended_range_ar": "4B-9B",
            "recommended_range_en": "4B-9B",
        }
        with mock.patch.object(engine, "load_settings", return_value={"onboarding_done": True, "last_model_id": ""}), \
             mock.patch.object(engine, "save_settings"), \
             mock.patch.object(ai_app.SadeemAIManagerWindow, "start_hardware_profile"), \
             mock.patch.object(ai_app.SadeemAIManagerWindow, "_refresh_catalog_worker"), \
             mock.patch.object(ai_app, "LANG", "ar"):
            win = ai_app.SadeemAIManagerWindow(None)
            ob = ai_app.OnboardingWindow(win, lambda: None)
            try:
                self.assertEqual(ai_app._text_xalign(), 1.0)
                with mock.patch.object(ob, "close") as ob_close:
                    self.assertTrue(ob._on_key_pressed(None, Gdk.KEY_Escape, 0, 0))
                    ob_close.assert_called_once()

                win.hw = hw_sample
                win._render_hw_card()
                win._render_catalog()
                win._render_comparison_matrix()

                # Verify Arabic table header & cell use xalign=1.0
                grid = win.cmp_grid_holder.get_first_child()
                self.assertIsNotNone(grid)
                hdr0 = grid.get_child_at(0, 0)
                self.assertEqual(hdr0.get_xalign(), 1.0)
                cell2 = grid.get_child_at(2, 1)
                self.assertEqual(cell2.get_xalign(), 1.0)

                # Confirm delete delegates to _present_alert_dialog cleanly
                m = win.catalog["models"][0]
                with mock.patch.object(win, "_present_alert_dialog") as dlg_mock:
                    win._confirm_delete_model(m)
                    dlg_mock.assert_called_once()
                    resps = dlg_mock.call_args.args[2]
                    self.assertEqual(resps[0][0], "cancel")
                    self.assertEqual(resps[1][0], "delete")
            finally:
                ob.destroy()
                win.destroy()

        # Verify concurrent hardware scan guard
        with mock.patch.object(engine, "load_settings", return_value={"onboarding_done": True, "last_model_id": ""}), \
             mock.patch.object(ai_app.SadeemAIManagerWindow, "_refresh_catalog_worker"), \
             mock.patch("threading.Thread") as th_mock:
            win = ai_app.SadeemAIManagerWindow(None)
            try:
                self.assertTrue(win._hw_scanning)
                count_before = th_mock.call_count
                win.start_hardware_profile()
                self.assertEqual(th_mock.call_count, count_before)
                win._on_hardware_ready(hw_sample, win._hw_scan_gen)
                self.assertFalse(win._hw_scanning)
            finally:
                win.destroy()

    def test_streaming_bubble_updates_in_place_and_download_progress_restore(self):
        Adw.init()
        with mock.patch.object(engine, "load_settings", return_value={"onboarding_done": True, "last_model_id": ""}), \
             mock.patch.object(ai_app.SadeemAIManagerWindow, "start_hardware_profile"), \
             mock.patch.object(ai_app.SadeemAIManagerWindow, "_refresh_catalog_worker"):
            win = ai_app.SadeemAIManagerWindow(None)
            try:
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
                win._populate_rich_text_box(box, "Hello")
                first_lbl = box.get_first_child()
                self.assertIsNotNone(first_lbl)

                # Growing plain text updates the exact same Gtk.Label widget in place
                win._populate_rich_text_box(box, "Hello world!")
                second_lbl = box.get_first_child()
                self.assertIs(first_lbl, second_lbl)
                self.assertEqual(second_lbl.get_text(), "Hello world!")

                # Fenced code block rebuilds cleanly and keeps code block LTR/xalign=0.0
                with mock.patch.object(ai_app, "LANG", "ar"):
                    win._populate_rich_text_box(box, "مرحبا\n```python\nprint(1)\n```")
                txt_lbl = box.get_first_child()
                code_lbl = txt_lbl.get_next_sibling()
                self.assertEqual(txt_lbl.get_xalign(), 1.0)
                self.assertEqual(code_lbl.get_xalign(), 0.0)
                self.assertEqual(code_lbl.get_direction(), Gtk.TextDirection.LTR)

                # Download progress caching across catalog rebuild + cancel button disable
                win.hw = {"ram_total_gb": 16.0, "ram_avail_gb": 12.0, "vram_gb": 0.0, "has_cuda": False}
                m = win.catalog["models"][0]
                mid = m["id"]
                ev = threading.Event()
                win.active_downloads[mid] = {
                    "cancel": ev,
                    "last_info": {"label": m["name"], "fraction": 0.42, "downloaded_mb": 420.0, "total_mb": 1000.0, "speed_mb": 10.0},
                }
                win._render_catalog()
                mw = win.model_widgets[mid]
                self.assertAlmostEqual(mw["prog_bar"].get_fraction(), 0.42, places=2)
                self.assertEqual(mw["prog_bar"].get_text(), "42%")
                self.assertTrue(mw["btn_cancel"].get_sensitive())

                with mock.patch.object(engine, "abort_download") as ab_mock:
                    win._cancel_download(mid)
                    ab_mock.assert_called_once_with(ev)
                self.assertFalse(mw["btn_cancel"].get_sensitive())
            finally:
                win.destroy()

    def test_fast_stream_download_abort_closes_socket(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "fast_abort.gguf")
            aborted = threading.Event()
            read_started = threading.Event()

            class _BlockingResp:
                headers = {"Content-Length": "1000000"}

                def __init__(self):
                    self.closed = False

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    self.close()

                def read(self, _n):
                    read_started.set()
                    aborted.wait(timeout=5.0)
                    return b""

                def close(self):
                    self.closed = True
                    aborted.set()

            cancel_ev = threading.Event()

            def _trigger_abort():
                read_started.wait(timeout=2.0)
                engine.abort_download(cancel_ev)

            t = threading.Thread(target=_trigger_abort, daemon=True)
            t.start()
            t0 = time.monotonic()
            with mock.patch.object(engine, "ensure_dirs"), \
                 mock.patch("urllib.request.urlopen", return_value=_BlockingResp()):
                with self.assertRaises(engine.DownloadCancelled):
                    engine._stream_download("https://example.invalid/m.gguf", dest, "FastAbort", None, cancel_ev)
            elapsed = time.monotonic() - t0
            t.join(timeout=2.0)
            self.assertLess(elapsed, 2.0)
            self.assertFalse(os.path.exists(dest + ".part"))


if __name__ == "__main__":
    unittest.main()
