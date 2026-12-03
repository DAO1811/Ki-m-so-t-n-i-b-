from django import template

from ..money import vnd as format_vnd

register = template.Library()


@register.filter
def vnd(amount):
    """1.234.567 đ"""
    return format_vnd(amount)
