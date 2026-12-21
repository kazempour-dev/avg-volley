import json

from django import template
from django.utils.safestring import mark_safe

from club.panel import describe, menu
from club.presentation import status_label

register = template.Library()
register.filter("match_status", status_label)


@register.simple_tag(takes_context=True)
def panel_menu(context):
    request = context["request"]
    user = getattr(request, "user", None)
    return menu(user, request.path) if user and user.is_authenticated and user.is_verified() else {}


register.filter("describe", describe)


@register.simple_tag
def form_groups(form):
    """Main fields first; the other languages of a text go behind one click."""
    fields = form.visible_fields()
    others = [field for field in fields if field.name.endswith(("_en", "_de", "_fa"))]
    return {"main": [field for field in fields if field not in others], "others": others,
            "open": any(field.errors for field in others)}


@register.filter
def json_ld(data):
    """Serialise structured data; `<` is escaped so it cannot close the tag."""
    text = json.dumps(data, ensure_ascii=False)
    return mark_safe(text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))
