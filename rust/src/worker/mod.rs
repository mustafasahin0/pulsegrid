//! Rust check worker (Phase 7a): due-monitor scan, check executors,
//! incident/delivery transitions on check results, and the
//! `worker_loop` cadence.
//!
//! Runs as a separate `rust-worker` Compose service alongside the
//! Python `worker` until Phase 7b dual-run proof flips the compose
//! `worker` service. The atomic monitor claims in [`claims`] are what
//! make dual-running safe: Python and Rust replicas compete for the
//! same `monitors.claim_*` lease columns (migration `0081`).

pub mod claims;
