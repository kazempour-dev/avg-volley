import json

from django import template
from django.utils.safestring import mark_safe

from club.panel import navigation
from club.presentation import status_label

register = template.Library()
register.filter("match_status", status_label)


@register.simple_tag(takes_context=True)
def panel_navigation(context):
    return navigation(context["request"].user)


@register.filter
def json_ld(data):
    """Serialise structured data; `<` is escaped so it cannot close the tag."""
    text = json.dumps(data, ensure_ascii=False)
    return mark_safe(text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))
