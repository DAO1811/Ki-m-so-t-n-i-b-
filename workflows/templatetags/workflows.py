import re

from django import template

register = template.Library()


@register.filter
def css_string(value):
    """Text safe inside a CSS string in a <style> block (document codes only)."""
    return re.sub(r"[^0-9A-Za-zĐđ .-]", "", str(value or ""))[:60]
