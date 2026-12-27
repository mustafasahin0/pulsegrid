//! Incident-comment mention parsing and resolution, ported from
//! `backend/app/core/mentions.py`.
//!
//! Mention syntax: `@[Display Name]:<user_id>` — the display name is
//! 1–120 characters with no `]` or newline. Parsing keeps distinct ids in
//! first-appearance order and caps the count at [`MAX_MENTIONS`];
//! resolution keeps only current org members (excluding the author),
//! silently dropping unknown or non-member ids.

use sqlx::PgPool;

use crate::error::ApiError;

pub const MAX_MENTIONS: usize = 20;

/// Parse mention ids out of a comment body, distinct, first-appearance
/// order (mirrors `parse_mention_ids`).
pub fn parse_mention_ids(body: &str) -> Vec<i32> {
    let chars: Vec<char> = body.chars().collect();
    let mut ids: Vec<i32> = Vec::new();
    let mut i = 0;
    while i < chars.len() {
        if chars[i] == '@' && chars.get(i + 1) == Some(&'[') {
            // Display part: 1..=120 chars, no ']' or newline.
            let mut j = i + 2;
            let mut display_len = 0usize;
            while let Some(&ch) = chars.get(j) {
                if ch == ']' || ch == '\n' {
                    break;
                }
                display_len += 1;
                j += 1;
            }
            if (1..=120).contains(&display_len)
                && chars.get(j) == Some(&']')
                && chars.get(j + 1) == Some(&':')
            {
                let mut k = j + 2;
                let mut digits = String::new();
                while let Some(&ch) = chars.get(k) {
                    if ch.is_ascii_digit() {
                        digits.push(ch);
                        k += 1;
                    } else {
                        break;
                    }
                }
                if let Ok(id) = digits.parse::<i32>() {
                    if !ids.contains(&id) {
                        ids.push(id);
                    }
                    i = k;
                    continue;
                }
            }
        }
        i += 1;
    }
    ids
}

/// Reject bodies mentioning more than [`MAX_MENTIONS`] distinct users
/// (mirrors `check_mention_cap`, mapped to 422 by the router).
pub fn check_mention_cap(ids: &[i32]) -> Result<(), ApiError> {
    if ids.len() > MAX_MENTIONS {
        return Err(ApiError::unprocessable(format!(
            "Too many mentions (max {MAX_MENTIONS})"
        )));
    }
    Ok(())
}

/// Port of `resolve_mentions`: keep only current members of `org_id`
/// other than the author, preserving first-appearance order. Unknown or
/// non-member ids are silently dropped.
pub async fn resolve_mentions(
    pool: &PgPool,
    org_id: i32,
    author_id: Option<i32>,
    ids: &[i32],
) -> Result<Vec<i32>, ApiError> {
    if ids.is_empty() {
        return Ok(Vec::new());
    }
    let placeholders: Vec<String> = ids
        .iter()
        .enumerate()
        .map(|(idx, _)| format!("${}", idx + 2))
        .collect();
    let query = format!(
        "SELECT u.id FROM users u JOIN memberships m ON m.user_id = u.id \
         WHERE m.org_id = $1 AND u.id IN ({})",
        placeholders.join(", ")
    );
    let mut qb = sqlx::query_scalar::<_, i32>(sqlx::AssertSqlSafe(query));
    qb = qb.bind(org_id);
    for id in ids {
        qb = qb.bind(id);
    }
    let member_ids: Vec<i32> = qb.fetch_all(pool).await.map_err(|_| ApiError::Internal)?;
    Ok(ids
        .iter()
        .copied()
        .filter(|id| Some(*id) != author_id && member_ids.contains(id))
        .collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_distinct_first_appearance_order() {
        let body = "ping @[Ada Lovelace]:7 and @[Grace Hopper]:9, again @[Ada]:7";
        assert_eq!(parse_mention_ids(body), vec![7, 9]);
    }

    #[test]
    fn rejects_malformed_mentions() {
        assert!(parse_mention_ids("@[]:5").is_empty());
        assert!(parse_mention_ids("@[Ada]:").is_empty());
        assert!(parse_mention_ids("@[Ada] 5").is_empty());
        assert!(parse_mention_ids("@[Ada\n]:5").is_empty());
        assert!(parse_mention_ids("Ada:5").is_empty());
        assert!(parse_mention_ids("@[").is_empty());
    }

    #[test]
    fn display_name_over_120_chars_does_not_match() {
        let long = format!("@[{}]:5", "x".repeat(121));
        assert!(parse_mention_ids(&long).is_empty());
        let ok = format!("@[{}]:5", "x".repeat(120));
        assert_eq!(parse_mention_ids(&ok), vec![5]);
    }

    #[test]
    fn cap_is_twenty() {
        let ids: Vec<i32> = (1..=20).collect();
        assert!(check_mention_cap(&ids).is_ok());
        let ids: Vec<i32> = (1..=21).collect();
        assert!(check_mention_cap(&ids).is_err());
    }
}
