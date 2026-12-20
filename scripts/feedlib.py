"""Shared helpers for the content-studio pipeline."""
import json
import os
import re
import tempfile
from pathlib import Path

SITE = "https://deepakkondappa.codes"
LIVE_STATUSES = {"approved", "published"}   # shown on the website
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def load_posts(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON list of posts")
    return data


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def post_key(post):
    """Stable URL key, e.g. 'cms-handoff-lag'. Falls back to the post id."""
    raw = (post.get("website_slug") or "").strip().strip("/")
    key = raw.split("/")[-1] if raw else str(post.get("id", ""))
    key = re.sub(r"[^a-z0-9-]+", "-", key.lower()).strip("-")
    return key or re.sub(r"[^a-z0-9-]+", "-", str(post.get("id", "")).lower()).strip("-")


def post_path(post):
    """Canonical website path used in LinkedIn links AND for the generated page."""
    return f"/insights/{post_key(post)}"


def post_url(post):
    return f"{SITE}{post_path(post)}"


def article_of(post):
    art = post.get("companion_article") or {}
    return {
        "title": str(art.get("title") or "").strip(),
        "summary": str(art.get("summary") or "").strip(),
        "sections": [str(s).strip() for s in (art.get("sections") or []) if str(s).strip()],
    }


def has_content(post):
    art = article_of(post)
    return bool(art["title"] and art["summary"] and art["sections"]
                and str(post.get("linkedin_post") or "").strip())
