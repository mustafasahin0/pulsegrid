# Merge queue smoke test (temporary, conflict specimen)

Temporary file created to verify the GitHub merge queue on `main`:
enqueueing a BEHIND pull request must merge it via a `merge_group` CI run
without updating the PR branch or changing its head SHA.

This file is removed by a follow-up cleanup PR once verification passes.
Do not edit it — the conflict/dequeue test depends on line 1 staying as-is.
