//! PulseGrid Rust service (Phase 0: parity-harness skeleton).
//!
//! No routes are migrated yet. This crate ports the pure, security-critical
//! `backend/app/core/{ssrf,redact}.py` helpers and serves health/ready
//! stubs whose JSON *shape* matches the Python service so the parity
//! harness can diff the two stacks.

pub mod config;
pub mod core;
