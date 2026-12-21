//! Tests for the process-wide dialect lexer cache (`Lexer::cached_for_dialect`).

use std::sync::Arc;

use sqlfluffrs_dialects::Dialect;
use sqlfluffrs_lexer::{LexInput, Lexer};

#[test]
fn test_cached_for_dialect_returns_same_arc_for_same_dialect() {
    let first = Lexer::cached_for_dialect(Dialect::Ansi);
    let second = Lexer::cached_for_dialect(Dialect::Ansi);
    assert!(
        Arc::ptr_eq(&first, &second),
        "cached_for_dialect must return the process-wide cached instance, not a fresh clone"
    );
}

#[test]
fn test_cached_for_dialect_distinct_per_dialect() {
    let ansi = Lexer::cached_for_dialect(Dialect::Ansi);
    let postgres = Lexer::cached_for_dialect(Dialect::Postgres);
    assert!(
        !Arc::ptr_eq(&ansi, &postgres),
        "different dialects must not share a cached lexer"
    );
}

#[test]
fn test_cached_lex_matches_uncached_lex() {
    let sql = "SELECT a, b FROM t WHERE a IN (1, 2, 3);";
    let cached = Lexer::cached_for_dialect(Dialect::Postgres);
    let (tokens_cached, errors_cached) = cached.lex(LexInput::String(sql.to_string()), false);
    let (tokens_fresh, errors_fresh) =
        Lexer::for_dialect(Dialect::Postgres).lex(LexInput::String(sql.to_string()), false);
    assert_eq!(errors_cached.len(), errors_fresh.len());
    assert_eq!(tokens_cached.len(), tokens_fresh.len());
    for (a, b) in tokens_cached.iter().zip(tokens_fresh.iter()) {
        assert_eq!(a.raw(), b.raw());
        assert_eq!(a.get_type(), b.get_type());
    }
}

#[test]
fn test_cached_for_dialect_is_thread_safe() {
    let mut handles = Vec::new();
    for _ in 0..8 {
        handles.push(std::thread::spawn(|| {
            let lexer = Lexer::cached_for_dialect(Dialect::Mysql);
            let (tokens, errors) = lexer.lex(LexInput::String("SELECT 1;".to_string()), true);
            (lexer, tokens.len(), errors.len())
        }));
    }
    let reference = Lexer::cached_for_dialect(Dialect::Mysql);
    for handle in handles {
        let (lexer, token_count, error_count) = handle.join().expect("thread panicked");
        assert!(Arc::ptr_eq(&reference, &lexer));
        assert_eq!(error_count, 0);
        assert!(token_count > 0);
    }
}
