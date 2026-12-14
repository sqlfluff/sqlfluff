"""Dispatch tests for Rust-native CP01 via `core.use_rust_rules`.

These exercise the real linter path: with `use_rust_rules=True`, CP01's
`_eval_rust` runs the detection in Rust over the arena and the linter applies
the resulting fixes. The tests assert (a) the fixed SQL is identical to the
stock Python path, and (b) the Rust path is actually engaged when enabled (and
not when disabled).
"""

from unittest import mock

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.errors import SQLFluffUserError

try:
    import sqlfluffrs
    from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER
except ImportError:  # pragma: no cover
    _HAS_RUST_PARSER = False


def _linter(policy, use_rust_rules, ignore_words=None, dialect="ansi"):
    lines = [
        "[sqlfluff]",
        f"dialect={dialect}",
        "rules=CP01",
        "use_rust_parser=True",
        f"use_rust_rules={use_rust_rules}",
        "[sqlfluff:rules:capitalisation.keywords]",
        f"capitalisation_policy={policy}",
    ]
    if ignore_words:
        lines.append(f"ignore_words={ignore_words}")
    return Linter(config=FluffConfig.from_string("\n".join(lines) + "\n"))


def _fixed(policy, use_rust_rules, sql, ignore_words=None, dialect="ansi"):
    res = _linter(policy, use_rust_rules, ignore_words, dialect).lint_string(
        sql, fix=True
    )
    return res.fix_string()[0]


_SAMPLES = [
    "select a, b FROM t WHERE x = 1 ORDER by a",
    "SELECT count(*) from foo group BY a having a > 1",
    "select CASE when a then 1 else 2 END as c from t",
    "select a + b, a > b, a AND b OR c from t",
    "create table t (a INT, b Varchar(10), c TIMESTAMP)",
    "select TRUE, false, NULL, a is not NULL from t",
    "SELECT A FROM B",
    "select a from b",
]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("policy", ["consistent", "upper", "lower", "capitalise"])
@pytest.mark.parametrize("sql", _SAMPLES)
def test__cp01_dispatch__fix_parity(policy, sql):
    """Fixing through the linter is identical with use_rust_rules on vs off."""
    assert _fixed(policy, "True", sql) == _fixed(policy, "False", sql)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("policy", ["consistent", "upper", "lower", "capitalise"])
def test__cp01_dispatch__multi_keyword_operator_parity(policy):
    """Both paths check an operator of several keywords, one keyword at a time.

    Oracle's ``MULTISET UNION`` is one ``binary_operator`` made of keywords.
    """
    sql = "SELECT a multiset union b, a MULTISET except ALL b AS c from t WHERE x = 1"
    assert _fixed(policy, "True", sql, dialect="oracle") == _fixed(
        policy, "False", sql, dialect="oracle"
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("policy", ["consistent", "upper", "lower", "capitalise"])
def test__cp01_dispatch__violation_parity(policy):
    """Violations, descriptions included, match with use_rust_rules on vs off."""

    def violations(use_rust_rules):
        res = _linter(policy, use_rust_rules).lint_string("SeLeCt a from t")
        return [v.to_dict() for v in res.get_violations()]

    assert violations("True") == violations("False")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp01_dispatch__ignore_words_parity():
    """ignore_words is honoured identically on the Rust path."""
    sql = "select a from t where x = 1"
    assert _fixed("upper", "True", sql, ignore_words="from,where") == _fixed(
        "upper", "False", sql, ignore_words="from,where"
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp01_dispatch__engages_rust_only_when_enabled():
    """The Rust detection is called when enabled, and not when disabled."""
    sql = "SeLeCt 1 FROM t"

    with mock.patch(
        "sqlfluffrs.cp01_violations", wraps=sqlfluffrs.cp01_violations
    ) as spy:
        _linter("consistent", "True").lint_string(sql, fix=True)
    assert spy.called, "expected the Rust detection to run when use_rust_rules=True"

    with mock.patch(
        "sqlfluffrs.cp01_violations", wraps=sqlfluffrs.cp01_violations
    ) as spy:
        _linter("consistent", "False").lint_string(sql, fix=True)
    assert not spy.called, "Rust detection must not run when use_rust_rules=False"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp01_dispatch__regex_ignore_falls_back_to_python():
    """ignore_words_regex isn't implemented natively -> Python fallback, no call."""
    cfg = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=CP01\nuse_rust_parser=True\n"
        "use_rust_rules=True\n"
        "[sqlfluff:rules:capitalisation.keywords]\n"
        "capitalisation_policy=upper\nignore_words_regex=^x\n"
    )
    with mock.patch(
        "sqlfluffrs.cp01_violations", wraps=sqlfluffrs.cp01_violations
    ) as spy:
        Linter(config=cfg).lint_string("select a from t", fix=True)
    assert not spy.called, "regex word-ignore should fall back to the Python rule"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__dispatch__rule_without_rust_path_falls_back():
    """A rule that doesn't override _eval_rust uses the base hook (None) -> Python.

    Exercises BaseRule._eval_rust's default and confirms an un-ported rule is
    unaffected by use_rust_rules.
    """

    def fixed(use_rust_rules):
        cfg = FluffConfig.from_string(
            "[sqlfluff]\ndialect=ansi\nrules=LT01\nuse_rust_parser=True\n"
            f"use_rust_rules={use_rust_rules}\n"
        )
        return Linter(config=cfg).lint_string("SELECT  1", fix=True).fix_string()[0]

    assert fixed("True") == fixed("False")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__dispatch__cp01_subclass_inherits_eval_rust_and_falls_back():
    """A Rule_CP01 subclass without its own _eval_rust falls back to Python.

    Exercises CP01's own `self.name` mismatch branch specifically (as opposed
    to BaseRule's default `None`, covered by
    `test__dispatch__rule_without_rust_path_falls_back`), confirming a future
    or plugin subclass is not hijacked by CP01's keyword detection.
    """
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

    class Rule_T001(Rule_CP01):
        """Synthetic CP01 subclass with no _eval_rust override."""

        name = "capitalisation.custom_test"
        code = "T001"
        groups = ("all",)

    cfg = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=T001\nuse_rust_parser=True\n"
        "use_rust_rules=True\n"
        "[sqlfluff:rules:capitalisation.custom_test]\n"
        "capitalisation_policy=upper\n"
        "ignore_words=None\n"
        "ignore_words_regex=None\n"
    )
    with mock.patch(
        "sqlfluffrs.cp01_violations", wraps=sqlfluffrs.cp01_violations
    ) as spy:
        res = Linter(config=cfg, user_rules=[Rule_T001]).lint_string(
            "select a from t", fix=True
        )
    assert not spy.called, "CP01 subclass must fall back to Python, not call CP01 Rust"
    assert res.fix_string()[0] == "SELECT a FROM t"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__dispatch__rust_error_is_recoverable():
    """A Rust-side error surfaces as a violation, not a crash that aborts linting."""
    cfg = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=CP01\nuse_rust_parser=True\n"
        "use_rust_rules=True\n"
    )
    with mock.patch("sqlfluffrs.cp01_violations", side_effect=RuntimeError("boom")):
        result = Linter(config=cfg).lint_string("SeLeCt 1", fix=False)
    assert any("Unexpected exception" in v.description for v in result.violations)


def test__use_rust_rules_requires_rust_parser():
    """Enabling rust rules while disabling the rust parser is rejected."""
    # Contradiction: explicit rules-on + explicit parser-off.
    with pytest.raises(SQLFluffUserError, match="use_rust_parser"):
        FluffConfig.from_string(
            "[sqlfluff]\ndialect=ansi\nuse_rust_parser=False\nuse_rust_rules=True\n"
        )
    # auto degrades gracefully (not an error) even with the parser off.
    FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nuse_rust_parser=False\nuse_rust_rules=auto\n"
    )
    # The valid combinations construct fine.
    FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nuse_rust_parser=auto\nuse_rust_rules=True\n"
    )
