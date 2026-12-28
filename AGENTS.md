# SF Signals

Keep home pages, privacy notices, archives and letters paired in English and French. The English home is `/` and the French home is `/fr/`. Keep navigation local to each edition and link to the same page in the other language. Hide both archives when there are no issues. Keep one 404 linking to both home pages.

Edit the static sources in `_sitegen/` and `assets/`. Follow README.md for preview, release gates, tests and removal of issues. Preserve CNAME and the existing public pages until deployment is authorized. Keep Kit destinations fixed per language. Never enter a public verification without checking it. Simulate approvals only in disposable test copies. Do not approve content on the author's behalf.

Never put drafts, subscribers, sign-up credentials or preview builds in this public repository. A local build never authorizes a push, a deployment or an email.

## Health Stack

- verify: `python3 -B -m unittest discover -s tests -p 'test_*.py'`
- diff: `git diff --check HEAD`
