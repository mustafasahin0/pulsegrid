//! PulseGrid Rust service (Phase 1: skeleton + ops endpoints + first
//! read slice).
//!
//! Coexists with the Python backend against the same PostgreSQL/Redis
//! (strangler-fig cutover via nginx `location` blocks). Migrated so
//! far: `GET /api/health`, `GET /api/ready`, `GET /api/metrics`,
//! `GET /api/v1/auth/me`, `GET /api/v1/auth/orgs`. The Rust service
//! never runs DDL — Python/Alembic is the sole migration author.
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
