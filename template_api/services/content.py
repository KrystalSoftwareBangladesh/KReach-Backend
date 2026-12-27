"""
What may be saved and how it is filled in. Templates and campaigns use the
same rules. Email HTML is sanitised here, on the server, before it is stored.
"""
import html
import re
from html.parser import HTMLParser

import nh3
from rest_framework.exceptions import ValidationError

from brand_api.models import Channel

PLACEHOLDER = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")
PLACEHOLDERS = ("first_name", "full_name", "brand")
MAX_SMS = 1600
MAX_EMAIL = 200_000
NO_NAME = "Customer"

TAGS = {
    "a", "abbr", "b", "blockquote", "br", "caption", "center", "code", "col",
    "colgroup", "div", "em", "font", "h1", "h2", "h3", "h4", "h5", "h6", "hr",
    "i", "img", "li", "ol", "p", "pre", "s", "small", "span", "strong",
    "style", "sub", "sup", "table", "tbody", "td", "tfoot", "th", "thead",
    "tr", "u", "ul",
}
COMMON = {
    "align", "bgcolor", "border", "cellpadding", "cellspacing", "class",
    "dir", "height", "id", "lang", "role", "style", "title", "valign",
    "width",
}
ATTRIBUTES = {
    "*": COMMON,
    "a": COMMON | {"href", "target", "name"},
    "img": COMMON | {"src", "alt"},
    "td": COMMON | {"colspan", "rowspan"},
    "th": COMMON | {"colspan", "rowspan"},
    "font": COMMON | {"color", "face", "size"},
    "style": {"media", "type"},
}
# `behavior` must not match `scroll-behavior`.
UNSAFE_CSS = re.compile(
    r"@import|expression\(|javascript:|vbscript:|-moz-binding"
    r"|(?<![a-z-])behavior:")


def _decode_css(css):
    """Undo escapes and comments that could hide a forbidden word."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(
        r"\\([0-9a-fA-F]{1,6})\s?",
        lambda m: chr(min(int(m[1], 16), 0x10FFFF)), css)
    return re.sub(r"\s+", "", css.replace("\\", "")).lower()


class _Inspector(HTMLParser):
    """Collects CSS, and placeholders in places they must not be."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.css, self.in_style, self.misplaced = [], False, False

    def handle_starttag(self, tag, attrs):
        self.in_style = tag == "style"
        for name, value in attrs:
            if name == "style":
                self.css.append(value or "")
            if name in ("href", "src", "style") and PLACEHOLDER.search(
                    value or ""):
                self.misplaced = True

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            self.css.append(data)
            if PLACEHOLDER.search(data):
                self.misplaced = True


def _check_placeholders(field, text, errors):
    unknown = sorted(
        {name for name in PLACEHOLDER.findall(text)} - set(PLACEHOLDERS))
    if unknown:
        names = ", ".join("{{%s}}" % name for name in unknown)
        errors[field] = [f"Unknown placeholder: {names}."]


def sanitise_html(body):
    return nh3.clean(
        body, tags=TAGS, attributes=ATTRIBUTES,
        clean_content_tags={"script", "title", "iframe", "object", "noscript"},
        url_schemes={"http", "https", "mailto", "tel"}, strip_comments=True,
    ).strip()


def clean_content(channel, subject, body):
    """Return (subject, body) safe to store, or raise ValidationError."""
    errors = {}
    subject = " ".join(subject.split()) if channel == Channel.EMAIL else ""
    body = body.replace("\r\n", "\n").strip()
    limit = MAX_EMAIL if channel == Channel.EMAIL else MAX_SMS
    if len(body) > limit:
        raise ValidationError(
            {"body": [f"Use at most {limit} characters."]})
    if channel == Channel.EMAIL:
        if not subject:
            errors["subject"] = ["Enter a subject."]
        inspector = _Inspector()
        inspector.feed(body)
        inspector.close()
        if any(UNSAFE_CSS.search(_decode_css(css)) for css in inspector.css):
            errors["body"] = ["The styles contain something not allowed."]
        elif inspector.misplaced:
            errors["body"] = [
                "Placeholders cannot be used in links or styles."]
        body = sanitise_html(body)
        _check_placeholders("subject", subject, errors)
    if not body:
        errors.setdefault("body", ["Enter the message."])
    _check_placeholders("body", body, errors)
    if errors:
        raise ValidationError(errors)
    return subject, body


def values_for(name, brand):
    words = name.split()
    return {
        "first_name": words[0] if words else NO_NAME,
        "full_name": " ".join(words) or NO_NAME,
        "brand": brand.name,
    }


def fill(text, values, *, escape=False):
    """One pass, so a name containing `{{brand}}` stays as typed."""
    def replace(match):
        value = values.get(match[1], match[0])
        return html.escape(value) if escape else value
    return PLACEHOLDER.sub(replace, text)


def render(channel, subject, body, *, name, brand):
    """Return (subject, body) for one recipient."""
    values = values_for(name, brand)
    return (
        " ".join(fill(subject, values).split()),
        fill(body, values, escape=channel == Channel.EMAIL))


def html_to_text(body):
    """The plain-text part of an email."""
    body = re.sub(r"<style[^>]*>.*?</style>", "", body, flags=re.S | re.I)
    body = re.sub(
        r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"\2 (\1)", body,
        flags=re.S | re.I)
    body = re.sub(r"<(br|/p|/div|/tr|/h[1-6]|/li)\b[^>]*>", "\n", body,
                  flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", body))
    lines = (" ".join(line.split()) for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
