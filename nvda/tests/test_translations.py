# SilkThread
# Copyright 2026 Leonard de Ruijter <alderuijter@gmail.com>
# License: GNU General Public License version 2.0 or later

"""Every module with translatable strings uses the catalogue of the add-on."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1] / "addon"
TRANSLATION_CALLS = {"_", "pgettext", "ngettext", "npgettext"}


def _callsTranslation(tree: ast.Module) -> bool:
	return any(
		isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in TRANSLATION_CALLS
		for node in ast.walk(tree)
	)


def _initialisesTranslation(tree: ast.Module | ast.FunctionDef) -> bool:
	# NVDA's global _ only knows NVDA's own catalogue; initTranslation binds the add-on's.
	return any(
		isinstance(node, ast.Expr)
		and isinstance(node.value, ast.Call)
		and isinstance(node.value.func, ast.Attribute)
		and node.value.func.attr == "initTranslation"
		for node in tree.body
	)


# Position of the message among the arguments of a translation call.
_MESSAGE_ARGUMENT = {"_": 0, "pgettext": 1}


def _sourceStrings() -> set[str]:
	return {
		node.args[_MESSAGE_ARGUMENT[node.func.id]].value
		for path in ADDON.rglob("*.py")
		for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
		if isinstance(node, ast.Call)
		and isinstance(node.func, ast.Name)
		and node.func.id in _MESSAGE_ARGUMENT
		and isinstance(node.args[_MESSAGE_ARGUMENT[node.func.id]], ast.Constant)
	}


def _catalogue(path: Path) -> dict[str, str]:
	entries: dict[str, str] = {}
	for block in path.read_text(encoding="utf-8").split("\n\n"):
		values = {"msgid": "", "msgstr": ""}
		key = None
		for line in block.splitlines():
			if line.startswith(("msgid ", "msgstr ")):
				key, line = line.split(" ", 1)
			if key and line.startswith('"'):
				values[key] += ast.literal_eval(line)
		entries[values["msgid"]] = values["msgstr"]
	return entries


class TestGermanCatalogue(unittest.TestCase):
	def test_every_string_of_the_sources_is_translated(self):
		catalogue = _catalogue(ADDON / "locale/de/LC_MESSAGES/nvda.po")
		missing = sorted(string for string in _sourceStrings() if not catalogue.get(string))
		self.assertEqual([], missing)


class TestTranslationSetup(unittest.TestCase):
	def test_modules_with_strings_initialise_the_add_on_translation(self):
		missing = [
			str(path.relative_to(ADDON))
			for path in sorted(ADDON.rglob("*.py"))
			if path.name != "installTasks.py"
			and _callsTranslation(tree := ast.parse(path.read_text(encoding="utf-8")))
			and not _initialisesTranslation(tree)
		]
		self.assertEqual([], missing)

	def test_removing_the_old_version_loads_no_catalogue(self):
		# Python keeps a catalogue by its path, which the old and the new version share.
		tree = ast.parse((ADDON / "installTasks.py").read_text(encoding="utf-8"))
		self.assertFalse(_initialisesTranslation(tree))
		tasks = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
		self.assertTrue(_initialisesTranslation(tasks["onInstall"]))
		self.assertFalse(_initialisesTranslation(tasks["onUninstall"]))
