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

# DSA exam prep: until SYLLABUS_UNTIL (inclusive), questions come only from
# this list, which follows the exam syllabus. After that, PROBLEMS takes over
# again. Two tracks are interleaved so each day gets one question from each:
#   Track A: linked lists (Unit II) -> stacks & queues (Unit III)
#            -> heaps & hashing (Unit V)
#   Track B: recursion & trees (Unit IV) -> merge sort -> graphs (Unit VI)
# Light on arrays on purpose. Extras at the end are used once both tracks run out.
SYLLABUS_UNTIL = "2027-01-09"
_TRACK_A = [
    # Unit II: linked lists (singly, circular, two-way)
    "middle-of-the-linked-list", "remove-linked-list-elements",
    "remove-duplicates-from-sorted-list", "palindrome-linked-list",
    "intersection-of-two-linked-lists", "design-linked-list",
    "remove-nth-node-from-end-of-list", "linked-list-cycle-ii", "rotate-list",
    "odd-even-linked-list", "design-browser-history", "insertion-sort-list",
    # Unit III: stacks, polish notation, queues, deques
    "implement-queue-using-stacks", "implement-stack-using-queues",
    "baseball-game", "min-stack", "evaluate-reverse-polish-notation",
    "number-of-recent-calls", "next-greater-element-i", "design-circular-queue",
    "daily-temperatures", "basic-calculator-ii", "design-circular-deque",
    # Unit V: hashing, heaps / priority queues
    "design-hashmap", "last-stone-weight", "kth-largest-element-in-a-stream",
    "kth-largest-element-in-an-array", "top-k-frequent-elements",
    "group-anagrams",
]
_TRACK_B = [
    # Unit IV: recursion, traversals, complete trees, BST ops, merge sort
    "fibonacci-number", "binary-tree-inorder-traversal",
    "binary-tree-preorder-traversal", "binary-tree-postorder-traversal",
    "symmetric-tree", "balanced-binary-tree", "diameter-of-binary-tree",
    "binary-tree-level-order-traversal", "check-completeness-of-a-binary-tree",
    "search-in-a-binary-search-tree", "insert-into-a-binary-search-tree",
    "validate-binary-search-tree",
    "lowest-common-ancestor-of-a-binary-search-tree", "delete-node-in-a-bst",
    "kth-smallest-element-in-a-bst", "sort-list",
    # Unit VI: BFS, DFS, Dijkstra, Bellman-Ford, Floyd-Warshall
    "find-if-path-exists-in-graph", "flood-fill", "number-of-islands",
    "keys-and-rooms", "rotting-oranges", "max-area-of-island", "clone-graph",
    "course-schedule", "shortest-path-in-binary-matrix", "network-delay-time",
    "path-with-maximum-probability", "cheapest-flights-within-k-stops",
    "find-the-city-with-the-smallest-number-of-neighbors-at-a-threshold-distance",
]
_EXTRAS = [
    "sort-an-array", "path-sum", "subtree-of-another-tree",
    "construct-binary-tree-from-preorder-and-inorder-traversal",
    "binary-tree-right-side-view", "design-hashset",
    "sort-characters-by-frequency", "search-insert-position",
]
SYLLABUS_PROBLEMS = [s for pair in zip(_TRACK_A, _TRACK_B) for s in pair]
SYLLABUS_PROBLEMS += _TRACK_A[len(_TRACK_B):] + _TRACK_B[len(_TRACK_A):] + _EXTRAS

# Questions set aside until a date (inclusive), then they come back in order.
SKIP_UNTIL = {
    "design-browser-history": "2026-12-28",  # not expected in the DSA exam (Dec 28)
}


# Days with a hand-picked list instead of the usual PER_DAY picks. Only that
# date changes; the normal queue (and anything it would have picked) resumes
# the next day.
DAY_OVERRIDES = {
    # Day before the DSA exam: cut down to the sorting question (HashMap was
    # already solved). The rest of the gap list waits until after the exam.
    "2026-12-27": ["design-hashmap", "sort-an-array"],
}


# Questions that jump the queue from a date on (inclusive), in this order,
# at the normal PER_DAY. Until that date they are held back entirely.
PRIORITY_FROM = {
    "2026-12-29": [  # rest of the Dec 27 gap list, after the DSA exam
        "last-stone-weight", "evaluate-reverse-polish-notation",
        "design-circular-deque", "find-if-path-exists-in-graph",
        "network-delay-time",
    ],
}


def held(slug, day):
    return any(day < start and slug in slugs
               for start, slugs in PRIORITY_FROM.items())


def priority(day):
    return [s for start, slugs in sorted(PRIORITY_FROM.items())
            if day >= start for s in slugs]


def skipped(slug, day):
    until = SKIP_UNTIL.get(slug)
    return until is not None and day <= until


def syllabus_mode(day):
    return day <= SYLLABUS_UNTIL


def pool_for(day):
    base = SYLLABUS_PROBLEMS if syllabus_mode(day) else PROBLEMS
    first = priority(day)
    return first + [s for s in base if s not in first]


def allowed(slug, day):
    """In syllabus mode, only syllabus questions may be (or stay) picked.
    Questions in SKIP_UNTIL are left out until their date has passed."""
    if slug in DAY_OVERRIDES.get(day, []):
        return True
    if skipped(slug, day) or held(slug, day):
        return False
    return (not syllabus_mode(day) or slug in SYLLABUS_PROBLEMS
            or slug in priority(day))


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


def fill(chosen, solved, day):
    chosen = list(chosen)
    for slug in pool_for(day):
        if len(chosen) >= PER_DAY:
            break
        if slug not in solved and slug not in chosen and allowed(slug, day):
            chosen.append(slug)
    return chosen


def pick_today(prev, solved, today):
    """Carry over yesterday's unsolved questions, then fill with new ones.
    A date in DAY_OVERRIDES gets exactly its list instead."""
    if today in DAY_OVERRIDES:
        return list(DAY_OVERRIDES[today])
    chosen = []
    if prev and prev.get("date") != today:
        chosen = [q["slug"] for q in prev.get("questions", [])
                  if q["slug"] not in solved and allowed(q["slug"], today)][:PER_DAY]
    return fill(chosen, solved, today)


def build_status(recent, stats, solved, prev, now, fetch_q=fetch_question):
    today = now.strftime("%Y-%m-%d")
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

    if prev and prev.get("date") == today and (
            today not in DAY_OVERRIDES
            or [q["slug"] for q in prev["questions"]] == DAY_OVERRIDES[today]):
        slugs = [q["slug"] for q in prev["questions"]]
        meta = {q["slug"]: q for q in prev["questions"]}
        # Pool changed mid-day: swap out unsolved questions that no longer fit.
        keep = [s for s in slugs if s in solved or allowed(s, today)]
        if len(keep) != len(slugs):
            slugs = fill(keep, solved, today)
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
