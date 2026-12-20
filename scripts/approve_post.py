"""Approve one post by id: python scripts/approve_post.py post-001"""
import json
import sys
from pathlib import Path

from feedlib import atomic_write, has_content, load_posts

QUEUE_PATH = Path("queue/posts.json")


def main():
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print("usage: approve_post.py <post-id>", file=sys.stderr)
        return 2
    pid = sys.argv[1].strip()
    posts = load_posts(QUEUE_PATH)
    post = next((p for p in posts if p.get("id") == pid), None)
    if post is None:
        print(f"::error::No post with id '{pid}' in {QUEUE_PATH}")
        return 1
    if not has_content(post):
        print(f"::error::{pid} has no drafted content yet - run 'Prepare Content Drafts' first.")
        return 1
    if post.get("status") in ("approved", "published"):
        print(f"{pid} is already {post['status']}.")
        return 0
    post["status"] = "approved"
    atomic_write(QUEUE_PATH, json.dumps(posts, indent=2, ensure_ascii=False) + "\n")
    print(f"Approved {pid}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
