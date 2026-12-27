"""Internal browser service (Synthetics Phase 2a).

Runs multi-step Chromium checks for ``browser`` monitors. It is a
separate Compose service on the internal network only — no host port,
no nginx route — called synchronously by the check worker.
"""
