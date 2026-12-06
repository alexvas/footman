# Copied library checks

Checked revision `3fe9f5773f6b1fd9ed08d6b5f4a2842016e1e974` with staged and unstaged library/test changes and unrelated existing local host-acceptance changes. Environment: Linux x86_64, CPython 3.14.7, uv 0.12.24, Ruff 0.17.1, project-locked ty 0.0.73, pytest 8.4.2 and pytest-xdist 3.8.0. Complete stdout/stderr was temporarily captured and actual exit statuses preserved.

- `uv sync --extra dev --locked` — exit 0; uv warned that hardlinking failed and it fell back to copying.
- Historical first `scripts/check-green` after fixes — exit 1: fast checks passed, first pytest group had 4437 passed, one failure and one teardown error because the documented fixed-base parent `/tmp/gorshochek/ephemeral/footman.git` did not exist. Later groups were not run. Created the documented symlink-free parent directory before repeating the gate.
- Current `scripts/check-green` — exit 0. Lint, format (165 files unchanged), compilation and project type checks all exited 0. Pytest groups exited 0 with **4438**, **89** and **785** passed respectively; all G records reported clean cleanup and no lifecycle failures. No skips, xfails, xpasses or warnings reported.
- `.venv/bin/ruff check . --select B010` — exit 0, all checks passed.
- `.venv/bin/ty check` — exit 0, all checks passed. The project's configured type-check scope is `src` and `host_tests`.
- Supplemental check using the source repository's ty 0.0.113 against copied test files: `files=$(git -C /home/aavasiljev/work/home/postfix-setup.git ls-files 'tests/*.py' | grep -v -E '^tests/(conftest|__init__)\.py$'); /home/aavasiljev/work/home/postfix-setup.git/.venv/bin/ty check --output-format concise $files` — exit 0, all checks passed. This is separate from Footman's locked ty check.

Limitations: this records the grouped G and the explicitly listed checks, not the separate specialised suites, distribution build, or host/Docker acceptance. Verification-document edits do not change the checked code.
