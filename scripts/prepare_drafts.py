"""Generate LinkedIn + website drafts for upcoming posts in queue/posts.json.

A post is drafted when:
  * status == "idea" and it is scheduled within the next 10 days (or overdue), or
  * status is "approved"/"draft_ready" but it has no content (this is what
    produced the blank "post-001" card), in which case it is sent back to
    "draft_ready" so you review it before it goes live.
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from feedlib import (SITE, atomic_write, has_content, load_posts, post_path,
                     post_url)

QUEUE_PATH = Path("queue/posts.json")
DRAFTS_DIR = Path("drafts")
SUMMARY_PATH = Path(os.environ.get("DRAFTS_SUMMARY", "drafts-summary.md"))
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
HORIZON_DAYS = 10
MAX_ATTEMPTS = 3
BANNED = ("delve", "game-changer", "game changer", "unlock", "leverage synergies")

SYSTEM_PROMPT = """
You are a sharp practitioner writing for Deepak Kondappa's personal brand ecosystem
(AEM architecture, workflow automation, content supply chains, MarTech systems, and
digital transformation).

Rules:
- Direct, grounded, and practical. No corporate buzzwords or filler ("delve", "game-changer", "unlock").
- No hashtags and no emojis.
- Lead with concrete operational friction and explicit trade-offs.
- LinkedIn post: 600-1,200 characters, crisp short paragraphs separated by blank lines, clear contrast,
  one natural closing question, and the exact website URL you are given on its own final line.
- First comment: 1-3 sentences that add a useful detail and invite replies. No link.
- Carousel: 5-7 short slides, one idea each.
- Companion article: exactly 4 sections, in this order, each one starting with its label:
  "Problem: ...", "AS-IS vs. TO-BE: ...", "Trade-offs: ...", "Checklist: 1. ... 2. ... 3. ... 4. ...".
  Each of the first three is a single focused paragraph. Never invent statistics or client names.
"""

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "linkedin_post": {"type": "STRING"},
        "first_comment": {"type": "STRING"},
        "carousel_slides": {"type": "ARRAY", "items": {"type": "STRING"}},
        "companion_title": {"type": "STRING"},
        "companion_summary": {"type": "STRING"},
        "companion_sections": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["linkedin_post", "first_comment", "carousel_slides",
                 "companion_title", "companion_summary", "companion_sections"],
}


def needs_draft(post, horizon):
    status = post.get("status")
    if status == "idea":
        try:
            sched = datetime.strptime(post["scheduled_date"], "%Y-%m-%d").date()
        except (KeyError, ValueError):
            print(f"  {post.get('id')}: missing/invalid scheduled_date (use YYYY-MM-DD) - skipped")
            return False
        print(f"Checking {post['id']} (scheduled {sched}, horizon {horizon})")
        return sched <= horizon
    if status in ("approved", "draft_ready") and not has_content(post):
        print(f"{post.get('id')}: status '{status}' but content is empty - will draft it")
        return True
    return False


def check_generated(d, url):
    problems = []
    for k in ("linkedin_post", "first_comment", "companion_title", "companion_summary"):
        if not str(d.get(k) or "").strip():
            problems.append(f"{k} is empty")
    if len(d.get("carousel_slides") or []) < 4:
        problems.append("carousel needs at least 4 slides")
    if len(d.get("companion_sections") or []) < 3:
        problems.append("companion article needs at least 3 sections")
    if len(str(d.get("linkedin_post") or "")) > 2800:
        problems.append("linkedin_post is too long (max ~1,200 characters)")
    blob = json.dumps(d).lower()
    hits = [w for w in BANNED if w in blob]
    if hits:
        problems.append("remove banned words: " + ", ".join(hits))
    return problems


def generate(client, types, post, url, feedback=""):
    prompt = f"""
    Pillar: {post.get('pillar', 'Systems & Operations')}
    Scheduled Date: {post.get('scheduled_date', '')}
    Website URL: {url}
    Raw Note: {post['raw_note']}
    """
    if feedback:
        prompt += f"\nYour previous attempt was rejected. Fix this: {feedback}\n"
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=SCHEMA,
        ),
    )
    return json.loads(response.text)


def draft_one(client, types, post):
    url = post_url(post)
    feedback = ""
    last_error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            data = generate(client, types, post, url, feedback)
            problems = check_generated(data, url)
            if not problems:
                return data
            feedback = "; ".join(problems)
            last_error = f"quality check failed: {feedback}"
            print(f"  attempt {attempt}: {last_error}")
        except Exception as exc:  # network, quota, bad JSON ...
            last_error = f"{type(exc).__name__}: {exc}"
            print(f"  attempt {attempt}: {last_error}")
            time.sleep(min(2 ** attempt, 20))
    raise RuntimeError(last_error or "unknown error")


def apply_draft(post, data):
    url = post_url(post)
    text = data["linkedin_post"].strip()
    if url not in text:                       # the link is what routes LinkedIn readers to the site
        text += f"\n\nRead the full note: {url}"
    post["website_slug"] = post_path(post)
    post["linkedin_post"] = text
    post["first_comment"] = data["first_comment"].strip()
    post["carousel_outline"] = [s.strip() for s in data["carousel_slides"]]
    post["companion_article"] = {
        "title": data["companion_title"].strip(),
        "summary": data["companion_summary"].strip(),
        "sections": [s.strip() for s in data["companion_sections"]],
    }
    post["status"] = "draft_ready"


def draft_markdown(post, data):
    return (
        f"# {data['companion_title']}\n\n"
        f"**Scheduled:** {post.get('scheduled_date', '')} | **URL:** {post_url(post)}\n\n"
        f"## LinkedIn Post\n\n{post['linkedin_post']}\n\n"
        f"## First Comment\n\n{post['first_comment']}\n\n"
        f"## Carousel Outline\n" + "\n".join(f"- {s}" for s in post["carousel_outline"]) + "\n\n"
        f"## Website Companion Draft\n\n{data['companion_summary']}\n\n"
        + "\n\n".join(data["companion_sections"]) + "\n"
    )


def main():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("ERROR: GEMINI_API_KEY secret is missing or empty.", file=sys.stderr)
        return 1
    if not QUEUE_PATH.exists():
        print(f"ERROR: {QUEUE_PATH} not found.", file=sys.stderr)
        return 1

    from google import genai            # imported late so tests can stub it
    from google.genai import types

    posts = load_posts(QUEUE_PATH)
    horizon = datetime.now(timezone.utc).date() + timedelta(days=HORIZON_DAYS)
    client = genai.Client(api_key=api_key)
    DRAFTS_DIR.mkdir(exist_ok=True)

    done, failed = [], []
    for post in posts:
        if not needs_draft(post, horizon):
            continue
        print(f"Generating draft for {post['id']}...")
        try:
            data = draft_one(client, types, post)
        except Exception as exc:
            print(f"::error::Draft for {post['id']} failed: {exc}")
            failed.append((post["id"], str(exc)))
            continue
        apply_draft(post, data)
        atomic_write(DRAFTS_DIR / f"{post['id']}.md", draft_markdown(post, data))
        atomic_write(QUEUE_PATH, json.dumps(posts, indent=2, ensure_ascii=False) + "\n")
        done.append(post)
        print(f"Saved drafts/{post['id']}.md and updated {QUEUE_PATH}")

    if done:
        repo = os.environ.get("GITHUB_REPOSITORY", "Deepak-2026hb33016/content-studio")
        lines = ["Drafts are ready for your review.\n"]
        for p in done:
            lines.append(f"- **{p['id']}** ({p.get('scheduled_date', '')}): {p['companion_article']['title']}\n"
                         f"  - Review: https://github.com/{repo}/blob/main/drafts/{p['id']}.md")
        lines.append("\n**To approve:** Actions tab > *Auto-Publish Blog Pages & LinkedIn Kit* > "
                     "Run workflow > enter the post id in **approve_id**. "
                     "(Or edit `queue/posts.json` and set `\"status\": \"approved\"`.)")
        atomic_write(SUMMARY_PATH, "\n".join(lines) + "\n")
    else:
        print("No posts needed drafting.")

    if failed:
        print(f"{len(failed)} draft(s) failed: " + ", ".join(i for i, _ in failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
