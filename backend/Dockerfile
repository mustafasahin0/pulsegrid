# syntax=docker/dockerfile:1
# Build stage: pinned toolchain (rust-toolchain.toml) so the image
# reproduces the exact toolchain used by CI and local gates.
FROM rust:1.100.1-bookworm AS builder
WORKDIR /build
COPY rust-toolchain.toml Cargo.toml Cargo.lock ./
COPY src ./src
# sqlx::migrate! embeds backend/migrations at compile time, so the
# migration files must be present in the builder stage.
COPY migrations ./migrations
RUN cargo build --release --locked --bin pulsegrid-rust --bin pulsegrid-worker

# Runtime stage: slim, non-root, no toolchain or source.
FROM debian:bookworm-slim AS runtime
RUN groupadd --system --gid 1001 app \
    && useradd --system --uid 1001 --gid app --home-dir /app app
WORKDIR /app
COPY --from=builder /build/target/release/pulsegrid-rust /app/pulsegrid-rust
COPY --from=builder /build/target/release/pulsegrid-worker /app/pulsegrid-worker
USER app
EXPOSE 8100
ENV RUST_BIND=0.0.0.0:8100
CMD ["/app/pulsegrid-rust"]
