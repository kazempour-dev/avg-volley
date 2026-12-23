"""Every interface text must exist in all four languages."""
import re
from pathlib import Path

import polib
from django.conf import settings
from django.test import SimpleTestCase

BASE = Path(settings.BASE_DIR)
TEMPLATE = re.compile(r"""{%\s*translate\s+(?:"([^"]+)"|'([^']+)')""")
BLOCK = re.compile(r"{%\s*blocktranslate\b[^%]*%}(.*?){%\s*endblocktranslate\s*%}", re.S)
VARIABLE = re.compile(r"{{\s*(\w+)\s*}}")
PYTHON = re.compile(r"""\b(?:_|gettext)\(\s*"([^"]+)"\s*\)""")


def used_messages():
    found = set()
    for path in (BASE / "templates").rglob("*.html"):
        text = path.read_text()
        found |= {a or b for a, b in TEMPLATE.findall(text)}
        found |= {VARIABLE.sub(r"%(\1)s", block) for block in BLOCK.findall(text)}
    for path in (BASE / "club").rglob("*.py"):
        if "tests" not in path.parts and "migrations" not in path.parts:
            found |= set(PYTHON.findall(path.read_text()))
    return found


class TranslationTests(SimpleTestCase):
    def test_catalogs_are_complete_and_compiled(self):
        used = used_messages()
        self.assertGreater(len(used), 150)
        for language, _name in settings.LANGUAGES:
            folder = BASE / "locale" / language / "LC_MESSAGES"
            source = {entry.msgid: entry.msgstr for entry in polib.pofile(str(folder / "django.po"))}
            self.assertEqual(sorted(used - {key for key, value in source.items() if value}), [], language)
            compiled = {entry.msgid: entry.msgstr for entry in polib.mofile(str(folder / "django.mo"))}
            self.assertEqual(source, compiled, f"{language}: run manage.py compile_locales")
            self.assertEqual(sorted(set(source) - used), [], f"{language}: unused messages")
            for msgid, text in source.items():
                self.assertEqual(sorted(re.findall(r"%\(\w+\)s", msgid)), sorted(re.findall(r"%\(\w+\)s", text)), msgid)
