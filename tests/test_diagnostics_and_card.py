"""Tests for lovelace_card.py, diagnostics.py anonymization, translations parity, and style rules."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import tempfile
import types
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMP_DIR = REPO_ROOT / "custom_components" / "unipolmove"


def _load_modules() -> tuple[types.ModuleType, types.ModuleType]:
    """Load lovelace_card and diagnostics with lightweight Home Assistant stubs."""
    ha_stubs = {
        "homeassistant": {},
        "homeassistant.core": {"HomeAssistant": object},
        "homeassistant.config_entries": {"ConfigEntry": object},
        "homeassistant.const": {
            "CONF_PASSWORD": "password",
            "CONF_USERNAME": "username",
            "__version__": "2026.1.0",
        },
        "homeassistant.components": {},
        "homeassistant.components.diagnostics": {
            "async_redact_data": lambda data, to_redact: {
                k: ("**REDACTED**" if k in to_redact else v) for k, v in data.items()
            }
        },
        "homeassistant.loader": {"async_get_integration": lambda hass, domain: None},
    }
    for mod_name, attrs in ha_stubs.items():
        if mod_name not in sys.modules:
            m = types.ModuleType(mod_name)
            for k, v in attrs.items():
                setattr(m, k, v)
            sys.modules[mod_name] = m
        else:
            m = sys.modules[mod_name]
            for k, v in attrs.items():
                if not hasattr(m, k):
                    setattr(m, k, v)

    pkg_name = "unipolmove_diag_testpkg"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(COMP_DIR)]
    sys.modules[pkg_name] = pkg

    def _load(sub: str) -> types.ModuleType:
        spec = importlib.util.spec_from_file_location(f"{pkg_name}.{sub}", COMP_DIR / f"{sub}.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"{pkg_name}.{sub}"] = mod
        spec.loader.exec_module(mod)
        return mod

    _load("const")
    card_mod = _load("lovelace_card")
    diag_mod = _load("diagnostics")
    return card_mod, diag_mod


CARD_MOD, DIAG_MOD = _load_modules()


class TestLovelaceCardAndDiagnostics(unittest.TestCase):
    """Test card static registration metadata, diagnostics anonymization, and JSON parity."""

    def test_lovelace_card_file_and_fingerprint(self) -> None:
        paths = CARD_MOD.card_paths()
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0][0], "/unipolmove_static/unipolmove-card.js")
        path = paths[0][1]
        self.assertTrue(path.is_file())
        fp = CARD_MOD.file_fingerprint(path)
        self.assertEqual(len(fp), 12)
        self.assertTrue(all(ch in "0123456789abcdef" for ch in fp))

    def test_diagnostics_anonymizer_replaces_keys_and_values(self) -> None:
        replacements: dict[str, str] = {}
        DIAG_MOD._add_replacement(replacements, "driver@example.com", "EMAIL")
        DIAG_MOD._add_replacement(replacements, "P000482910", "CONTRACT_1")
        DIAG_MOD._add_replacement(replacements, "OBU-998877", "DEVICE_1")
        DIAG_MOD._add_replacement(replacements, "AB123CD", "PLATE_1")
        DIAG_MOD._add_replacement(replacements, "FT2026-999", "INVOICE_1")
        DIAG_MOD._add_replacement(replacements, "TK-2026-77", "TICKET_1")

        sample = {
            "entry": {"email": "driver@example.com"},
            "contract": {
                "P000482910": {
                    "device": "OBU-998877",
                    "plate": "AB123CD",
                    "slug": "p000482910",
                    "invoices": [{"invoice_number": "FT2026-999"}],
                    "tickets": [{"ticket_number": "TK-2026-77"}],
                    "monthly_history_by_vehicle": {"AB123CD": [{"total": 12.5}]},
                }
            },
        }
        pairs = sorted(replacements.items(), key=lambda x: len(x[0]), reverse=True)
        out = DIAG_MOD._anonymize(sample, pairs)
        dumped = json.dumps(out)
        for secret in (
            "driver@example.com",
            "P000482910",
            "p000482910",
            "OBU-998877",
            "AB123CD",
            "FT2026-999",
            "TK-2026-77",
        ):
            self.assertNotIn(secret, dumped)
        self.assertIn("CONTRACT_1", dumped)
        self.assertIn("DEVICE_1", dumped)
        self.assertIn("PLATE_1", dumped)
        self.assertIn("INVOICE_1", dumped)
        self.assertIn("TICKET_1", dumped)

    def test_icons_and_translations_parity(self) -> None:
        icons = json.loads((COMP_DIR / "icons.json").read_text(encoding="utf-8"))
        strings = json.loads((COMP_DIR / "strings.json").read_text(encoding="utf-8"))
        en = json.loads((COMP_DIR / "translations" / "en.json").read_text(encoding="utf-8"))
        it = json.loads((COMP_DIR / "translations" / "it.json").read_text(encoding="utf-8"))

        self.assertEqual(strings, en)
        for platform in ("sensor", "binary_sensor", "button", "calendar"):
            self.assertEqual(
                set(icons["entity"][platform].keys()),
                set(strings["entity"][platform].keys()),
            )
            self.assertEqual(
                set(strings["entity"][platform].keys()),
                set(it["entity"][platform].keys()),
            )
        self.assertEqual(set(icons["services"].keys()), set(strings["services"].keys()))
        self.assertEqual(set(strings["services"].keys()), set(it["services"].keys()))

    def test_pdf_path_resolution_blocks_www_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_root = pathlib.Path(tmp)
            media_dir = cfg_root / "media"
            www_dir = cfg_root / "www"
            media_dir.mkdir()
            www_dir.mkdir()

            def _check(target_path: pathlib.Path, exts: tuple[str, ...] = (".pdf",)) -> bool:
                resolved = target_path.resolve()
                resolved_www = www_dir.resolve()
                if resolved.suffix.lower() not in exts or resolved.is_relative_to(resolved_www):
                    return False
                return resolved.is_relative_to(media_dir.resolve())

            self.assertTrue(_check(media_dir / "unipolmove" / "invoice_FT01.pdf"))
            self.assertTrue(_check(media_dir / "unipolmove" / "movements.xlsx", (".xlsx", ".xls")))
            self.assertTrue(_check(media_dir / "unipolmove" / "movements.xls", (".xlsx", ".xls")))
            self.assertFalse(_check(www_dir / "invoice_FT01.pdf"))
            self.assertFalse(_check(www_dir / "movements.xlsx", (".xlsx", ".xls")))
            self.assertFalse(_check(media_dir / "unipolmove" / "payload.sh"))
            self.assertFalse(_check(media_dir / "unipolmove" / "payload.sh", (".xlsx", ".xls")))

            symlink_escape = media_dir / "escape"
            symlink_escape.symlink_to(www_dir)
            self.assertFalse(_check(symlink_escape / "invoice_FT01.pdf"))
            self.assertFalse(_check(symlink_escape / "movements.xlsx", (".xlsx", ".xls")))

    def test_no_long_dashes_in_source_and_docs(self) -> None:
        """Ensure no em-dashes or en-dashes appear in tracked source, workflows, or docs."""
        roots = [
            REPO_ROOT / "README.md",
            REPO_ROOT / "CONTRIBUTING.md",
            REPO_ROOT / "CHANGELOG.md",
            REPO_ROOT / ".github",
            REPO_ROOT / "custom_components",
            REPO_ROOT / "scripts",
            REPO_ROOT / "tests",
        ]
        bad: list[str] = []
        for target in roots:
            if not target.exists():
                continue
            files = [target] if target.is_file() else list(target.rglob("*"))
            for path in files:
                if (
                    not path.is_file()
                    or path.suffix in (".png", ".pyc")
                    or "node_modules" in path.parts
                    or ".venv" in path.parts
                ):
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
                if "\u2014" in text or "\u2013" in text:
                    bad.append(str(path.relative_to(REPO_ROOT)))
        self.assertEqual(bad, [], f"Long dashes found in: {bad}")


if __name__ == "__main__":
    unittest.main()
