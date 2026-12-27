//! PulseGrid Rust service — the sole API backend since Phase 9b
//! retired the Python backend (strangler-fig cutover via nginx
//! `location` blocks completed in Phase 8c).
//!
//! The Rust service never runs DDL; schema changes are sqlx
//! migrations under `backend/migrations/` applied beforehand by the
//! `pulsegrid-rust migrate` subcommand.
//!
//! Security-critical ports of `backend/app/core/{ssrf,redact,security,
//! ratelimit}.py` live under `core/`; handlers and auth extractors
//! under `api/`.

pub mod api;
pub mod app;
pub mod config;
pub mod core;
pub mod error;
pub mod openapi;
pub mod state;
pub mod worker;
pub mod ws;
