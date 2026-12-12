# Tasks

EPHEMERAL_DIR: `/tmp/gorshochek/ephemeral/footman.git`

## 1. Verify the existing process-owner contract

- [x] 1.1 Review the candidate in `src/footman/process.py` and `docs/process-lifecycle.md` against the delta. Verify that exit, reader completion and queued delivery are distinct; the original stage deadline and local reserve are unchanged. Check that caller-visible capture without a consumer is limited to bounded tails, independently of bounded internal spool storage.
- [x] 1.2 Verify the existing drain regressions in `tests/test_process_stop_policy.py`: late bytes after exit including beyond the pre-stop cutoff during an active drain, byte-exact delivery across a full spool before terminal notification, expired drain preserving the sibling stream's EOF, opt-out, no-consumer capture and repeat cleanup. Run `python -m pytest -q tests/test_process_stop_policy.py tests/test_process_stop_policy_faults.py tests/test_process_single_collection.py tests/test_process_lifecycle.py` using the prerequisites in `docs/testing.md`. Preserve separate EOF and ABORTED assertions.
- [x] 1.3 Run `scripts/check-green` on the final candidate and `openspec validate specify-owned-process-output-drain --strict`. Record exact commands, checked revision, local changes, environment, exit statuses and counts in EPHEMERAL_DIR. Treat any earlier MCP verification as historical, not a prerequisite or proof of current completion.
