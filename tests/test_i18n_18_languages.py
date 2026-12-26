# -*- coding: utf-8 -*-
"""Comprehensive 18-language localization parity tests for sadeem-ai-manager."""

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_DIR = str(REPO_ROOT / "usr/share/sadeem-ai-manager")
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw

import app as ai_app
import engine
import i18n

OFFICIAL_18_LANGS = {
    "en", "ar", "fr", "es", "de", "tr", "ru", "pt", "it", "zh",
    "hi", "ur", "ms", "id", "fa", "ps", "uz", "tk",
}
DESKTOP_NON_EN_LOCALES = [
    "ar", "fr", "es", "de", "tr", "ru", "pt", "it", "zh_CN",
    "hi", "ur", "ms", "id", "fa", "ps", "uz", "tk",
]
REQUIRED_RTL_LANGS = {"ar", "ur", "fa", "ps"}
PLACEHOLDER_RE = re.compile(r"\{[a-zA-Z0-9_]+(?::[^}]*)?\}")


class TestAIManager18LanguageParity(unittest.TestCase):
    def _assert_table_parity(self, table: dict, name: str):
        self.assertEqual(set(table.keys()), OFFICIAL_18_LANGS, f"{name}: language set mismatch")
        en_map = table["en"]
        en_keys = set(en_map.keys())
        self.assertTrue(len(en_keys) > 0)
        for lang in sorted(OFFICIAL_18_LANGS):
            lang_map = table[lang]
            self.assertEqual(set(lang_map.keys()), en_keys, f"{name}[{lang}]: key parity mismatch")
            for k, en_val in en_map.items():
                val = lang_map[k]
                self.assertIsInstance(val, str, f"{name}[{lang}][{k}] must be str")
                self.assertTrue(val.strip(), f"{name}[{lang}][{k}] must be non-empty")
                en_ph = sorted(PLACEHOLDER_RE.findall(en_val))
                val_ph = sorted(PLACEHOLDER_RE.findall(val))
                self.assertEqual(
                    val_ph,
                    en_ph,
                    f"{name}[{lang}][{k}]: placeholder mismatch ({val_ph} != {en_ph})",
                )
                if lang != "en" and k not in ("dl_progress", "hw_gpu_vram", "hw_gpu_novram") and len(en_val) > 35:
                    self.assertNotEqual(
                        val.strip(),
                        en_val.strip(),
                        f"{name}[{lang}][{k}] appears untranslated",
                    )
        # Also verify every non-English language translates >= 95% of keys
        for lang in sorted(OFFICIAL_18_LANGS - {"en"}):
            distinct = sum(1 for k, en_v in en_map.items() if table[lang][k].strip() != en_v.strip())
            ratio = distinct / len(en_map)
            self.assertGreaterEqual(ratio, 0.95, f"{name}[{lang}] translation ratio too low: {ratio:.2%}")

    def test_app_and_engine_strings_18_language_parity(self):
        self._assert_table_parity(ai_app.STRINGS, "app.STRINGS")
        self._assert_table_parity(engine.ENGINE_STRINGS, "engine.ENGINE_STRINGS")
        self.assertIs(ai_app.STRINGS, i18n.STRINGS)
        self.assertIs(engine.ENGINE_STRINGS, i18n.ENGINE_STRINGS)

    def test_locale_detection_aliases_and_rtl_layout(self):
        self.assertTrue(REQUIRED_RTL_LANGS.issubset(set(i18n.RTL_LANGS)))
        for env_val, expected in (
            ("prs_AF.UTF-8", "fa"),
            ("fa_AF.UTF-8", "fa"),
            ("fa_IR.UTF-8", "fa"),
            ("ps_AF.UTF-8", "ps"),
            ("ur_PK.UTF-8", "ur"),
            ("hi_IN.UTF-8", "hi"),
            ("ms_MY.UTF-8", "ms"),
            ("id_ID.UTF-8", "id"),
            ("uz_UZ.UTF-8", "uz"),
            ("tk_TM.UTF-8", "tk"),
            ("zh_CN.UTF-8", "zh"),
            ("ar_EG.UTF-8", "ar"),
        ):
            clean_env = {"LC_ALL": env_val, "LC_MESSAGES": "", "LANGUAGE": "", "LANG": ""}
            with mock.patch.dict(os.environ, clean_env, clear=False):
                self.assertEqual(i18n.detect_lang(), expected)
                self.assertEqual(ai_app.detect_lang(), expected)
                self.assertEqual(engine._detect_lang(), expected)

        for rtl_lang in ("ar", "ur", "fa", "ps"):
            self.assertTrue(i18n.is_rtl(rtl_lang), f"{rtl_lang} should be RTL")
            with mock.patch.object(ai_app, "LANG", rtl_lang):
                self.assertEqual(ai_app._text_xalign(), 1.0)

        for ltr_lang in ("en", "fr", "es", "de", "tr", "ru", "pt", "it", "zh", "hi", "ms", "id", "uz", "tk"):
            self.assertFalse(i18n.is_rtl(ltr_lang), f"{ltr_lang} should be LTR")
            with mock.patch.object(ai_app, "LANG", ltr_lang):
                self.assertEqual(ai_app._text_xalign(), 0.0)

    def test_models_catalog_18_language_coverage(self):
        cat_path = REPO_ROOT / "usr/share/sadeem-ai-manager/models_catalog.json"
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        self.assertEqual(len(cat["tiers"]), 3)
        self.assertEqual(len(cat["models"]), 7)

        for tier in cat["tiers"]:
            for lang in sorted(OFFICIAL_18_LANGS):
                self.assertTrue(tier.get(f"name_{lang}", "").strip(), f"Tier {tier['id']} missing name_{lang}")
                self.assertTrue(tier.get(f"desc_{lang}", "").strip(), f"Tier {tier['id']} missing desc_{lang}")

        for model in cat["models"]:
            ratings = model.get("ratings", {})
            for lang in sorted(OFFICIAL_18_LANGS):
                self.assertTrue(model.get(f"desc_{lang}", "").strip(), f"Model {model['id']} missing desc_{lang}")
                for field in ("speed", "coding", "accuracy", "files", "vision", "arabic"):
                    self.assertTrue(
                        ratings.get(f"{field}_{lang}", "").strip(),
                        f"Model {model['id']} ratings missing {field}_{lang}",
                    )

        # Ensure non-Arabic RTL languages render their own native strings (not Arabic or English fallback)
        tier0 = cat["tiers"][0]
        for rtl_lang in ("ur", "fa", "ps"):
            picked = i18n.pick_localized(tier0, "name", rtl_lang)
            self.assertEqual(picked, tier0[f"name_{rtl_lang}"])
            self.assertNotEqual(picked, tier0["name_en"])
            self.assertNotEqual(picked, tier0["name_ar"])

    def test_desktop_file_18_languages_and_validate(self):
        fpath = REPO_ROOT / "usr/share/applications/sadeem-ai-manager.desktop"
        self.assertTrue(fpath.is_file())
        lines = fpath.read_text(encoding="utf-8").splitlines()
        keys = {ln.split("=", 1)[0].strip(): ln.split("=", 1)[1].strip() for ln in lines if "=" in ln and not ln.strip().startswith("#")}
        for field in ("Name", "GenericName", "Comment"):
            self.assertTrue(keys.get(field), f"Missing default {field}=")
            for loc in DESKTOP_NON_EN_LOCALES:
                lkey = f"{field}[{loc}]"
                self.assertTrue(keys.get(lkey), f"Missing {lkey}")
        validator = shutil.which("desktop-file-validate")
        if validator:
            res = subprocess.run([validator, str(fpath)], capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 0, f"{res.stdout}\n{res.stderr}")


if __name__ == "__main__":
    unittest.main()
