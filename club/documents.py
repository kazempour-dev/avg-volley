"""Club documents: Markdown text, translations and the rules for publishing."""
import re

import markdown
from django.utils.html import escape
from django.utils.safestring import mark_safe

# "[date]" still has to be filled in; "[text](address)" is a link.
PLACEHOLDER = re.compile(r"\[[^\]\n]+\](?!\()")
LIST_START = re.compile(r"^(?!\s*(?:[-*]|\d+\.)\s)(.*\S.*)\n(?=(?:[-*]|\d+\.)\s)", re.M)
PHONE = re.compile(r"\+\d[\d ]{7,}\d")


def placeholders(text):
    return PLACEHOLDER.findall(text)


def title_of(text):
    """The first heading of the document."""
    found = re.search(r"^# (.+)$", text, re.M)
    return found[1].strip() if found else ""


def render(text):
    """Markdown to HTML. HTML typed into the text is shown, never executed."""
    text = re.sub(r"^# .+\n", "", text, count=1, flags=re.M)
    text = LIST_START.sub(r"\1\n\n", escape(text).replace("&gt;", ">").replace("&#x27;", "'").replace("&quot;", '"'))
    html = markdown.markdown(text, extensions=["tables", "nl2br", "sane_lists"])
    html = PLACEHOLDER.sub(lambda found: f"<mark>{found[0]}</mark>", html)
    html = html.replace("<table>", '<div class="table-scroll"><table>').replace("</table>", "</table></div>")
    # Keeps the plus sign in front of the number in Persian.
    return mark_safe(PHONE.sub(lambda found: f'<bdi dir="ltr">{found[0]}</bdi>', html))
