# SF Signals

Keep the home page and archive in English. Publish privacy notices and letters in English and French. Edit the static sources in `_sitegen/` and `assets/`. Follow README.md for preview, release gates, tests and removal of issues. Never put drafts, subscribers, sign-up credentials or preview builds in this public repository. Preserve CNAME. Do not approve content on the author's behalf. A local build never authorizes a push, a deployment or an email.

## Health Stack

- verify: `python3 -B -m unittest discover -s tests -p 'test_*.py'`
- diff: `git diff --check HEAD`
