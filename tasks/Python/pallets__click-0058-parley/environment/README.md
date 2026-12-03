# Environment

Built from `python:3.12-slim-bookworm` plus a clone of `pallets/click` pinned to
base commit `2247b35ea1c47c727d7a06e51fa280e12a863ff6`.

`click` has no runtime dependencies and needs only `pytest` to test with, so the
whole build is one `git clone` and one `pip install -e . pytest`. The image is
about 140 MB and builds from cold in well under two minutes.

The checkout is re-initialised as a fresh git repository with a single
"base state" commit, so the graded diffs apply against a clean tree.

`PYTHONPATH=/app/src` is set: the graded tests import the checkout rather than
an installed copy.
