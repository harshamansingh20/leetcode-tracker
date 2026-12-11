# LeetCode tracker 🦉

Feeds Claude's LeetCode nag notifications.

A GitHub Action checks LeetCode about every 20 minutes (each run starts the next one itself, because GitHub skips most scheduled runs; the schedule only restarts the chain if it ever stops) and writes `data/status.json`, including tomorrow's questions in advance:

- **2 questions of the day**, picked in a beginner-friendly order and never one you've already solved
- Unsolved questions **carry over** to the next day instead of piling up
- Whether each one is solved yet, plus your totals and streak

Claude reads that file before each nag. It sends only those 2 links and keeps nagging until both are solved, then stops for the day.

The day follows LeetCode's streak day and starts at 5:30 AM IST.

The repo has to stay **public** so Claude can read the file. Your LeetCode stats are public anyway.

- **DSA exam mode (until 2027-01-09):** questions come from `SYLLABUS_PROBLEMS` in `tracker.py`, one per day from each track: linked lists → stacks/queues → heaps/hashing, and recursion/trees → merge sort → graphs (BFS, DFS, Dijkstra, Bellman-Ford, Floyd-Warshall). After that date the normal list returns automatically; change `SYLLABUS_UNTIL` to extend it.
- Change the question order or list: edit `PROBLEMS` in `tracker.py`.
- Force a check right now: Actions tab → LeetCode tracker → Run workflow.
