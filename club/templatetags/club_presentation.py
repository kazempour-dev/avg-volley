from django import template
from club.presentation import status_label

register = template.Library()


@register.filter
def match_status(value):
    return status_label(value)
