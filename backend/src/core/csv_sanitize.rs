//! Spreadsheet formula-injection neutralization for CSV exports
//! (issue #84), ported from `backend/app/core/csv_sanitize.py`.
//!
//! Spreadsheet applications evaluate CSV cells beginning with `=`,
//! `+`, `-`, `@`, TAB or CR as formulas or DDE commands. String cells
//! with such a leading character get a single-quote prefix, which
//! forces literal-text rendering; non-string cells pass through
//! untouched so numeric columns keep their numeric typing.
//!
//! [`render_csv`] additionally reproduces Python's `csv.writer`
//! default dialect (comma delimiter, `"` quoting, minimal quoting,
//! `\r\n` line terminator) so exports are byte-identical to the
//! Python endpoints.

/// Leading characters spreadsheet applications treat as formula/DDE
/// starters (OWASP CSV-injection guidance).
pub const FORMULA_PREFIXES: &[char] = &['=', '+', '-', '@', '\t', '\r'];

/// Prefix that forces spreadsheet applications to render the cell as
/// text.
pub const NEUTRALIZER_PREFIX: &str = "'";

/// Return *value* with a formula-leading string cell neutralized.
///
/// Strings beginning with `=`, `+`, `-`, `@`, TAB or CR get a
/// single-quote prefix; every other value (including numbers and None)
/// is returned unchanged.
pub fn neutralize_csv_cell(value: &str) -> String {
    match value.chars().next() {
        Some(first) if FORMULA_PREFIXES.contains(&first) => {
            let mut out = String::with_capacity(value.len() + 1);
            out.push('\'');
            out.push_str(value);
            out
        }
        _ => value.to_string(),
    }
}

/// A CSV cell value. `None` renders as an empty field (Python `csv`
/// writes `None` as the empty string), strings are neutralized, and
/// numbers keep their Python `str()` rendering.
pub enum CsvCell<'a> {
    Str(&'a str),
    Int(i64),
    Float(f64),
    None,
}

/// Format a float the way Python's `str(float)` would: shortest
/// round-trip decimal, always with a fractional part or exponent.
/// Python switches to exponent notation below 1e-4 or at/above 1e16
/// (with a signed, at-least-two-digit exponent); Rust `Display` never
/// uses exponents, so render those cases via `LowerExp`.
pub fn py_float_str(value: f64) -> String {
    if value != 0.0 && (value.abs() < 1e-4 || value.abs() >= 1e16) {
        let rendered = format!("{value:e}");
        if let Some((mantissa, exp)) = rendered.split_once('e') {
            let sign = if exp.starts_with('-') { '-' } else { '+' };
            let digits = exp.trim_start_matches(['+', '-']);
            return format!("{mantissa}e{sign}{digits:02}");
        }
    }
    let rendered = format!("{value}");
    if rendered.contains('.') {
        rendered
    } else {
        format!("{rendered}.0")
    }
}

fn cell_text(cell: &CsvCell<'_>) -> String {
    match cell {
        CsvCell::Str(s) => neutralize_csv_cell(s),
        CsvCell::Int(n) => n.to_string(),
        CsvCell::Float(f) => py_float_str(*f),
        CsvCell::None => String::new(),
    }
}

/// Quote one cell per Python `csv.writer` minimal quoting: quote only
/// when the field contains the delimiter, the quote character, or a
/// carriage return / line feed; embedded quotes are doubled.
fn quote_cell(text: &str) -> String {
    if text.contains([',', '"', '\r', '\n']) {
        let mut out = String::with_capacity(text.len() + 2);
        out.push('"');
        for ch in text.chars() {
            if ch == '"' {
                out.push('"');
            }
            out.push(ch);
        }
        out.push('"');
        out
    } else {
        text.to_string()
    }
}

/// Render rows exactly as Python `csv.writer` with default dialect
/// would, after neutralizing formula-leading string cells.
pub fn render_csv(rows: &[&[CsvCell<'_>]]) -> String {
    let mut out = String::new();
    for row in rows {
        let rendered: Vec<String> = row
            .iter()
            .map(|cell| quote_cell(&cell_text(cell)))
            .collect();
        out.push_str(&rendered.join(","));
        out.push_str("\r\n");
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn formula_leading_strings_are_prefixed() {
        for bad in ["=2+2", "+2+2", "-5", "@cmd", "\t=1", "\r=1"] {
            assert_eq!(neutralize_csv_cell(bad), format!("'{bad}"));
        }
        assert_eq!(neutralize_csv_cell(""), "");
        assert_eq!(neutralize_csv_cell("plain"), "plain");
        assert_eq!(neutralize_csv_cell(" =1"), " =1"); // leading space: not a formula
    }

    #[test]
    fn minimal_quoting_matches_python_csv() {
        let rows: &[&[CsvCell<'_>]] = &[
            &[
                CsvCell::Str("a"),
                CsvCell::Str("b,c"),
                CsvCell::Str(r#"say "hi""#),
            ],
            &[
                CsvCell::Str("multi\nline"),
                CsvCell::Int(-5),
                CsvCell::Float(90.0),
                CsvCell::None,
            ],
        ];
        assert_eq!(
            render_csv(rows),
            "a,\"b,c\",\"say \"\"hi\"\"\"\r\n\"multi\nline\",-5,90.0,\r\n"
        );
    }

    #[test]
    fn py_float_formatting() {
        assert_eq!(py_float_str(90.0), "90.0");
        assert_eq!(py_float_str(99.95), "99.95");
        assert_eq!(py_float_str(0.0), "0.0");
        assert_eq!(py_float_str(-2.5), "-2.5");
        assert_eq!(py_float_str(1e16), "1e+16");
    }
}
