"""Shared fixtures and Rust availability helpers for CodSpeed benchmarks."""

import pytest

from sqlfluff.core.parser.lexer import _HAS_RUST_LEXER
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER

HAS_RUST = _HAS_RUST_LEXER and _HAS_RUST_PARSER


@pytest.fixture(scope="session")
def require_rust() -> None:
    """Skip benchmarks that require the compiled sqlfluffrs extension."""
    if not HAS_RUST:
        pytest.skip("sqlfluffrs extension is not installed")
