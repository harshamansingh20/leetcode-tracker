#!/usr/bin/env python3
"""
LeetCode tracker for Claude's nag notifications.

Runs on GitHub Actions. Each run:
  1. Reads your recent accepted submissions from LeetCode.
  2. Adds them to data/solved.json (a growing list of everything you've solved,
     because LeetCode only shows the last 20 publicly).
  3. On the first run of a new day, picks that day's 2 questions: unsolved
     questions from the previous day carry over, the rest are new ones you
     have never solved, in a beginner-friendly order.
  4. Writes data/status.json, which Claude reads before every nag.

"Day" = LeetCode's streak day (UTC), which starts at 5:30 AM IST.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USERNAME = os.environ.get("LEETCODE_USERNAME", "PCfvKlT0Rc")
PER_DAY = 2
DATA = Path(__file__).parent / "data"
SOLVED_FILE = DATA / "solved.json"
STATUS_FILE = DATA / "status.json"

# Beginner-friendly order (NeetCode / Blind 75 style). Picks go top to bottom,
# skipping anything you've solved. Edit freely.
PROBLEMS = [
    "two-sum", "contains-duplicate", "valid-anagram", "valid-palindrome",
    "best-time-to-buy-and-sell-stock", "valid-parentheses", "binary-search",
    "reverse-linked-list", "merge-two-sorted-lists", "linked-list-cycle",
    "maximum-depth-of-binary-tree", "invert-binary-tree", "same-tree",
    "climbing-stairs", "majority-element", "move-zeroes", "missing-number",
    "single-number", "merge-sorted-array", "remove-duplicates-from-sorted-array",
    "longest-common-prefix", "plus-one", "is-subsequence", "ransom-note",
    "first-unique-character-in-a-string", "squares-of-a-sorted-array",
    "middle-of-the-linked-list", "palindrome-linked-list",
    "diameter-of-binary-tree", "balanced-binary-tree",
    "subtree-of-another-tree", "lowest-common-ancestor-of-a-binary-search-tree",
    "maximum-subarray", "group-anagrams", "top-k-frequent-elements",
    "product-of-array-except-self", "valid-sudoku",
    "longest-consecutive-sequence", "two-sum-ii-input-array-is-sorted",
    "3sum", "container-with-most-water",
    "longest-substring-without-repeating-characters",
    "longest-repeating-character-replacement", "min-stack",
    "evaluate-reverse-polish-notation", "daily-temperatures",
    "search-a-2d-matrix", "koko-eating-bananas",
    "find-minimum-in-rotated-sorted-array", "search-in-rotated-sorted-array",
    "time-based-key-value-store", "reorder-list",
    "remove-nth-node-from-end-of-list", "copy-list-with-random-pointer",
    "add-two-numbers", "find-the-duplicate-number", "lru-cache",
    "binary-tree-level-order-traversal", "binary-tree-right-side-view",
    "count-good-nodes-in-binary-tree", "validate-binary-search-tree",
    "kth-smallest-element-in-a-bst",
    "construct-binary-tree-from-preorder-and-inorder-traversal",
    "kth-largest-element-in-an-array", "last-stone-weight",
    "k-closest-points-to-origin", "subsets", "combination-sum",
    "permutations", "number-of-islands", "max-area-of-island",
    "clone-graph", "rotting-oranges", "course-schedule", "house-robber",
    "house-robber-ii", "coin-change", "longest-increasing-subsequence",
    "unique-paths", "jump-game",
]


def gql(query, variables):
    req = urllib.request.Request(
        "https://leetcode.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Content-Type": "application/json",
            "Referer": f"https://leetcode.com/u/{USERNAME}/",
            "User-Agent": "Mozilla/5.0 (leetcode-tracker)",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    if data.get("errors"):
        raise RuntimeError(data["errors"])
    return data["data"]


def fetch_recent_ac():
    q = "query($u:String!){recentAcSubmissionList(username:$u,limit:20){titleSlug title timestamp}}"
    return gql(q, {"u": USERNAME})["recentAcSubmissionList"] or []


def fetch_stats():
    q = """query($u:String!){matchedUser(username:$u){
      submitStatsGlobal{acSubmissionNum{difficulty count}}
      userCalendar{streak totalActiveDays}}}"""
    try:
        u = gql(q, {"u": USERNAME})["matchedUser"]
        counts = {c["difficulty"].lower(): c["count"]
                  for c in u["submitStatsGlobal"]["acSubmissionNum"]}
        cal = u.get("userCalendar") or {}
        return {"total": counts.get("all"), "easy": counts.get("easy"),
                "medium": counts.get("medium"), "hard": counts.get("hard"),
                "streak": cal.get("streak"),
                "active_days": cal.get("totalActiveDays")}
    except Exception as e:
        print("stats unavailable:", e, file=sys.stderr)
        return None


def fetch_question(slug):
    q = "query($s:String!){question(titleSlug:$s){questionFrontendId title difficulty}}"
    try:
        d = gql(q, {"s": slug})["question"]
        return {"id": d["questionFrontendId"], "title": d["title"],
                "difficulty": d["difficulty"]}
    except Exception:
        return {"id": None,
                "title": " ".join(w.capitalize() for w in slug.split("-")),
                "difficulty": None}


def load(path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def pick_today(prev, solved, today):
    """Carry over yesterday's unsolved questions, then fill with new ones."""
    chosen = []
    if prev and prev.get("date") != today:
        chosen = [q["slug"] for q in prev.get("questions", [])
                  if q["slug"] not in solved][:PER_DAY]
    for slug in PROBLEMS:
        if len(chosen) >= PER_DAY:
            break
        if slug not in solved and slug not in chosen:
            chosen.append(slug)
    return chosen


def build_status(recent, stats, solved, prev, now, fetch_q=fetch_question):
    today = now.strftime("%Y-%m-%d")
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

    if prev and prev.get("date") == today:
        slugs = [q["slug"] for q in prev["questions"]]
        meta = {q["slug"]: q for q in prev["questions"]}
    else:
        slugs = pick_today(prev, solved, today)
        meta = {}

    questions = []
    for slug in slugs:
        m = meta.get(slug) or fetch_q(slug)
        is_solved = slug in solved
        questions.append({
            "slug": slug,
            "id": m.get("id"),
            "title": m.get("title"),
            "difficulty": m.get("difficulty"),
            "link": f"https://leetcode.com/problems/{slug}/",
            "solved": is_solved,
            "solved_at": (datetime.fromtimestamp(solved[slug], timezone.utc)
                          .isoformat() if is_solved else None),
        })

    all_done = all(q["solved"] for q in questions)
    prev_done_at = prev.get("all_done_at") if prev and prev.get("date") == today else None

    # Tomorrow's questions, precomputed so the nags still have questions to
    # show if GitHub skips the scheduled runs around the day change.
    tomorrow = (now + timedelta(days=1)).strftime("%Y-%m-%d")
    prev_next = {q["slug"]: q for q in (prev or {}).get("next_questions", [])}
    next_slugs = pick_today({"date": today, "questions": questions}, solved, tomorrow)
    next_questions = []
    for slug in next_slugs:
        m = meta.get(slug) or prev_next.get(slug) or fetch_q(slug)
        next_questions.append({
            "slug": slug, "id": m.get("id"), "title": m.get("title"),
            "difficulty": m.get("difficulty"),
            "link": f"https://leetcode.com/problems/{slug}/",
        })

    return {
        "username": USERNAME,
        "date": today,
        "day_note": "Day = LeetCode streak day (UTC), starts 5:30 AM IST",
        "checked_at": now.isoformat(),
        "leetcode_reachable": recent is not None,
        "questions": questions,
        "remaining": sum(not q["solved"] for q in questions),
        "all_done": all_done,
        "all_done_at": (prev_done_at or now.isoformat()) if all_done else None,
        "solved_anything_today": any(
            int(s["timestamp"]) >= day_start for s in (recent or [])),
        "stats": stats,
        "next_date": tomorrow,
        "next_questions": next_questions,
    }


def main():
    now = datetime.now(timezone.utc)
    solved = load(SOLVED_FILE, {})
    prev = load(STATUS_FILE, None)

    try:
        recent = fetch_recent_ac()
    except Exception as e:
        print("Could not reach LeetCode:", e, file=sys.stderr)
        recent = None

    for s in recent or []:
        ts = int(s["timestamp"])
        solved[s["titleSlug"]] = min(ts, solved.get(s["titleSlug"], ts))

    if recent is None:
        # Can't see progress: don't pick or change anything, just flag it.
        status = dict(prev or {"username": USERNAME, "date": None,
                               "questions": [], "remaining": 0,
                               "all_done": False})
        status["checked_at"] = now.isoformat()
        status["leetcode_reachable"] = False
    else:
        stats = fetch_stats()
        status = build_status(recent, stats, solved, prev, now)

    DATA.mkdir(exist_ok=True)
    SOLVED_FILE.write_text(json.dumps(solved, indent=2, sort_keys=True) + "\n")
    STATUS_FILE.write_text(json.dumps(status, indent=2) + "\n")
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
