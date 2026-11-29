#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit & integration tests for Sadeem AI Manager."""

import json
import os
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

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


if __name__ == "__main__":
    unittest.main()
