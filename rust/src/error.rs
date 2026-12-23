//! API error type mirroring FastAPI's `{"detail": ...}` contract.
//!
//! Handlers return `Result<_, ApiError>`; the `IntoResponse` impl renders
//! the same status codes, detail strings, and `WWW-Authenticate` header the
//! Python service produces for the routes this crate serves (see
//! `backend/app/api/deps.py` and `backend/app/main.py`).

use axum::{
    http::{header, StatusCode},
    response::{IntoResponse, Response},
    Json,
};
use serde_json::json;

#[derive(Debug, thiserror::Error)]
pub enum ApiError {
    /// 401 with `WWW-Authenticate: Bearer` (Python's `CredentialsException`).
    #[error("{0}")]
    Unauthorized(String),
    #[error("{0}")]
    Forbidden(String),
    #[error("{0}")]
    BadRequest(String),
    #[error("{0}")]
    NotFound(String),
    #[error("Internal server error")]
    Internal,
    #[error("Rate limit exceeded. Try again later.")]
    RateLimited { retry_after: u64 },
}

impl ApiError {
    pub fn unauthorized() -> Self {
        Self::Unauthorized("Could not validate credentials".to_string())
    }

    pub fn forbidden(detail: impl Into<String>) -> Self {
        Self::Forbidden(detail.into())
    }

    pub fn bad_request(detail: impl Into<String>) -> Self {
        Self::BadRequest(detail.into())
    }

    pub fn not_found(detail: impl Into<String>) -> Self {
        Self::NotFound(detail.into())
    }

    fn status(&self) -> StatusCode {
        match self {
            Self::Unauthorized(_) => StatusCode::UNAUTHORIZED,
            Self::Forbidden(_) => StatusCode::FORBIDDEN,
            Self::BadRequest(_) => StatusCode::BAD_REQUEST,
            Self::NotFound(_) => StatusCode::NOT_FOUND,
            Self::Internal => StatusCode::INTERNAL_SERVER_ERROR,
            Self::RateLimited { .. } => StatusCode::TOO_MANY_REQUESTS,
        }
    }

    fn detail(&self) -> String {
        match self {
            Self::Unauthorized(d)
            | Self::Forbidden(d)
            | Self::BadRequest(d)
            | Self::NotFound(d) => d.clone(),
            Self::Internal => "Internal server error".to_string(),
            Self::RateLimited { .. } => "Rate limit exceeded. Try again later.".to_string(),
        }
    }
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let status = self.status();
        let mut resp = (status, Json(json!({ "detail": self.detail() }))).into_response();
        if matches!(self, Self::Unauthorized(_)) {
            resp.headers_mut().insert(
                header::WWW_AUTHENTICATE,
                header::HeaderValue::from_static("Bearer"),
            );
        }
        if let Self::RateLimited { retry_after } = &self {
            if let Ok(value) = header::HeaderValue::from_str(&retry_after.to_string()) {
                resp.headers_mut().insert(header::RETRY_AFTER, value);
            }
        }
        resp
    }
}
