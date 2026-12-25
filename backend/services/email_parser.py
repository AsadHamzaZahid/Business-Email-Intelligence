import base64
from html.parser import HTMLParser
from typing import Any
import unicodedata
import re


class HTMLTextExtractor(HTMLParser):
    """Extract readable text from an HTML email body."""

    def __init__(self):
        super().__init__()
        self.text_parts = []
        self.ignored_tags = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.ignored_tags.append(tag)

    def handle_endtag(self, tag):
        if tag in ("script", "style") and tag in self.ignored_tags:
            self.ignored_tags.remove(tag)

    def handle_data(self, data):
        if not self.ignored_tags and data.strip():
            self.text_parts.append(data.strip())

    def get_text(self):
        return " ".join(self.text_parts)


def decode_body(data: str) -> str:
    """Decode Gmail's Base64URL-encoded body data."""

    padding = "=" * (-len(data) % 4)
    decoded_bytes = base64.urlsafe_b64decode(data + padding)

    return decoded_bytes.decode("utf-8", errors="replace")


def extract_mime_bodies(
    payload: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """Recursively extract plain-text and HTML body parts."""

    plain_parts = []
    html_parts = []

    mime_type = payload.get("mimeType", "")
    filename = payload.get("filename", "")
    body = payload.get("body", {})
    data = body.get("data")

    if data and not filename and not body.get("attachmentId"):
        decoded = decode_body(data)

        if mime_type == "text/plain":
            plain_parts.append(decoded)

        elif mime_type == "text/html":
            html_parts.append(decoded)

    for part in payload.get("parts", []):
        child_plain, child_html = extract_mime_bodies(part)

        plain_parts.extend(child_plain)
        html_parts.extend(child_html)

    return plain_parts, html_parts


def html_to_text(html: str) -> str:
    """Convert HTML content into readable text."""

    extractor = HTMLTextExtractor()
    extractor.feed(html)

    return extractor.get_text()


def parse_gmail_message(
    message: dict[str, Any],
) -> dict[str, Any]:
    """Convert a raw Gmail API message into normalized data."""

    payload = message.get("payload", {})

    headers = {
        header["name"].lower(): header["value"]
        for header in payload.get("headers", [])
    }

    plain_parts, html_parts = extract_mime_bodies(payload)

    body_html = "\n".join(html_parts) or None

    body_text = "\n".join(plain_parts)

    if not body_text and body_html:
        body_text = html_to_text(body_html)
    body_text = normalize_email_text(body_text)
    return {
        "message_id": message.get("id"),
        "thread_id": message.get("threadId"),
        "sender": headers.get("from"),
        "recipient": headers.get("to"),
        "subject": headers.get("subject"),
        "date": headers.get("date"),
        "internal_date": message.get("internalDate"),
        "labels": message.get("labelIds", []),
        "body_text": body_text or None,
        "body_html": body_html,
    }


def normalize_email_text(text: str) -> str:
    """Remove invisible formatting noise while preserving email structure."""
    if not text:
        return ""

    text = unicodedata.normalize("NFKC", text)

    # Remove BOM and invisible formatting characters.
    for character in (
        "\ufeff", "\u200b", "\u200c", "\u200d",
        "\u200e", "\u200f",
    ):
        text = text.replace(character, "")

    # Normalize non-breaking spaces and line endings.
    text = text.replace("\xa0", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Normalize horizontal whitespace without flattening paragraphs.
    text = re.sub(r"[\t\f\v ]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()
