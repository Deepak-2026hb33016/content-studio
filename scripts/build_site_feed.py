"""Build site-data/insights/*.json from approved posts in queue/posts.json.

Only posts that are approved/published AND fully drafted are published.
Also writes a ready-to-paste LinkedIn kit for posts that are new since the last run.
"""
import json
import os
import sys
from pathlib import Path

from feedlib import (KEY_RE, LIVE_STATUSES, article_of, atomic_write,
                     has_content, load_posts, post_key, post_path, post_url)

QUEUE_PATH = Path("queue/posts.json")
OUT_DIR = Path("site-data/insights")
LINKEDIN_OUT = Path(os.environ.get("LINKEDIN_OUT", "linkedin-ready.md"))
FORCE_ID = os.environ.get("LINKEDIN_POST_ID", "").strip()


def previous_ids():
    """Ids already live with real content. Old blank stubs (no summary) do not count,
    so a post that was published empty by mistake still gets its LinkedIn kit later."""
    try:
        data = json.loads((OUT_DIR / "index.json").read_text(encoding="utf-8"))
        return {str(e.get("id")) for e in data
                if isinstance(e, dict) and str(e.get("summary") or "").strip()}
    except (OSError, ValueError):
        return set()   # first run: everything live is new


def linkedin_kit(post, entry):
    lines = [
        f"## {entry['title']}",
        f"Scheduled: {entry['date']}  |  Link in post: {entry['url']}",
        "",
        "### Post (copy & paste into LinkedIn)",
        "",
        str(post.get("linkedin_post", "")).strip(),
        "",
        "### First comment (post this right after publishing)",
        "",
        str(post.get("first_comment", "")).strip(),
    ]
    slides = post.get("carousel_outline") or []
    if slides:
        lines += ["", "### Carousel outline", ""] + [f"{i}. {s}" for i, s in enumerate(slides, 1)]
    return "\n".join(lines).strip() + "\n"


def main():
    posts = load_posts(QUEUE_PATH)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    before = previous_ids()

    entries, seen_keys, kits = [], {}, []
    for post in posts:
        pid = post.get("id")
        if post.get("status") not in LIVE_STATUSES:
            continue
        if not has_content(post):
            print(f"::warning::{pid} is '{post.get('status')}' but has no drafted content - "
                  f"not published. Run 'Prepare Content Drafts' to generate it.")
            continue
        key = post_key(post)
        if not KEY_RE.match(key):
            print(f"::error::{pid}: cannot derive a valid URL key from website_slug.")
            return 1
        if key in seen_keys:
            print(f"::error::{pid} and {seen_keys[key]} share the URL key '{key}'. Make website_slug unique.")
            return 1
        seen_keys[key] = pid

        art = article_of(post)
        entry = {
            "id": pid,
            "slug": key,
            "route": post_path(post) + "/",
            "url": post_url(post),
            "status": post["status"],
            "title": art["title"],
            "summary": art["summary"],
            "tag": post.get("pillar") or "Field Note",
            "pillar": post.get("pillar", ""),
            "date": post.get("scheduled_date", ""),
            "scheduled_date": post.get("scheduled_date", ""),
        }
        article = dict(entry, sections=art["sections"], source_hook=post.get("raw_note", ""))
        atomic_write(OUT_DIR / f"{key}.json", json.dumps(article, indent=2, ensure_ascii=False) + "\n")
        entries.append(entry)

        is_new = pid not in before
        if is_new or (FORCE_ID and FORCE_ID == pid):
            kits.append(linkedin_kit(post, entry))

    entries.sort(key=lambda e: (e["date"], e["id"]), reverse=True)

    keep = {f"{e['slug']}.json" for e in entries} | {"index.json"}
    for stale in OUT_DIR.glob("*.json"):
        if stale.name not in keep:
            stale.unlink()
            print(f"Removed stale {stale}")

    atomic_write(OUT_DIR / "index.json", json.dumps(entries, indent=2, ensure_ascii=False) + "\n")

    if kits:
        atomic_write(LINKEDIN_OUT, "# LinkedIn kit\n\n" + "\n---\n\n".join(kits))
        print(f"LinkedIn kit written for {len(kits)} post(s).")
    elif LINKEDIN_OUT.exists():
        LINKEDIN_OUT.unlink()

    print(f"Built {len(entries)} companion insight feed(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
