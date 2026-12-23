from __future__ import annotations

from urllib.parse import quote


def commons_file_url(file_name: str) -> str:
    """Return the Wikimedia Commons page that names the author and licence of a photograph."""

    return "https://commons.wikimedia.org/wiki/File:" + quote(file_name.replace(" ", "_"))
