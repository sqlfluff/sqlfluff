"""Tests for applying noqa directives and the IgnoreMask."""

import logging

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.errors import SQLBaseError, SQLParseError
from sqlfluff.core.rules.noqa import IgnoreMask, NoQaDirective

# noqa tests require a rule_set, therefore we construct dummy rule set for glob matching.
dummy_rule_map = Linter().get_rulepack().reference_map


class DummyLintError(SQLBaseError):
    """Fake lint error used by tests, similar to SQLLintError."""

    def __init__(self, line_no: int, code: str = "LT01"):
        self._code = code
        super().__init__(line_no=line_no)


def test__linter__raises_malformed_noqa():
    """A badly formatted noqa gets raised as a parsing error."""
    lntr = Linter(dialect="ansi")
    result = lntr.lint_string_wrapped("select 1 --noqa missing semicolon")

    with pytest.raises(SQLParseError):
        result.check_tuples()


def test__linter__raises_malformed_noqa_in_unrendered_block():
    """A badly formatted noqa inside a macro body is still raised."""
    lntr = Linter(dialect="ansi")
    result = lntr.lint_string_wrapped(
        "{% macro m() %}\n    select 1 --noqa missing colon\n{% endmacro %}\nselect 1\n"
    )

    with pytest.raises(SQLParseError):
        result.check_tuples()


@pytest.mark.parametrize(
    "input,expected",
    [
        ("", None),
        ("noqa", NoQaDirective(0, 0, None, None, "noqa")),
        ("noqa?", SQLParseError),
        ("noqa:", NoQaDirective(0, 0, None, None, "noqa:")),
        (
            "noqa:LT01,LT02",
            NoQaDirective(0, 0, ("LT01", "LT02"), None, "noqa:LT01,LT02"),
        ),
        (
            "noqa: enable=LT01",
            NoQaDirective(0, 0, ("LT01",), "enable", "noqa: enable=LT01"),
        ),
        (
            "noqa: disable=CP01",
            NoQaDirective(0, 0, ("CP01",), "disable", "noqa: disable=CP01"),
        ),
        (
            "noqa: disable=all",
            NoQaDirective(0, 0, None, "disable", "noqa: disable=all"),
        ),
        ("noqa: disable", SQLParseError),
        (
            "Inline comment before inline ignore -- noqa:LT01,LT02",
            NoQaDirective(0, 0, ("LT01", "LT02"), None, "noqa:LT01,LT02"),
        ),
        # Test selection with rule globs
        (
            "noqa:L04*",
            NoQaDirective(
                0,
                0,
                (
                    "AM04",  # L044 is an alias of AM04
                    "CP04",  # L040 is an alias of CP04
                    "CV04",  # L047 is an alias of CV04
                    "CV05",  # L049 is an alias of CV05
                    "JJ01",  # L046 is an alias of JJ01
                    "LT01",  # L048 is an alias of LT01
                    "LT10",  # L041 is an alias of LT10
                    "ST02",  # L043 is an alias of ST02
                    "ST03",  # L045 is an alias of ST03
                    "ST05",  # L042 is an alias of ST05
                ),
                None,
                "noqa:L04*",
            ),
        ),
        # Test selection with aliases.
        (
            "noqa:L002",
            NoQaDirective(0, 0, ("LT02",), None, "noqa:L002"),
        ),
        # Test selection with alias globs.
        (
            "noqa:L00*",
            NoQaDirective(
                0,
                0,
                ("LT01", "LT02", "LT03", "LT12"),
                None,
                "noqa:L00*",
            ),
        ),
        # Test selection with names.
        (
            "noqa:capitalisation.keywords",
            NoQaDirective(0, 0, ("CP01",), None, "noqa:capitalisation.keywords"),
        ),
        # Test selection with groups.
        (
            "noqa:capitalisation",
            NoQaDirective(
                0,
                0,
                ("CP01", "CP02", "CP03", "CP04", "CP05"),
                None,
                "noqa:capitalisation",
            ),
        ),
        # Test case-insensitivity (#9005)
        (
            "noqa: disable=ALL",
            NoQaDirective(0, 0, None, "disable", "noqa: disable=ALL"),
        ),
        (
            "noqa: enable=ALL",
            NoQaDirective(0, 0, None, "enable", "noqa: enable=ALL"),
        ),
        (
            "noqa:lt01",
            NoQaDirective(0, 0, ("LT01",), None, "noqa:lt01"),
        ),
        (
            "noqa: disable=prs",
            NoQaDirective(0, 0, ("PRS",), "disable", "noqa: disable=prs"),
        ),
    ],
)
def test_parse_noqa(input, expected):
    """Test correct of "noqa" comments."""
    result = IgnoreMask._parse_noqa(input, 0, 0, reference_map=dummy_rule_map)
    if not isinstance(expected, type):
        assert result == expected
    else:
        # With exceptions, just check the type, not the contents.
        assert isinstance(result, expected)


def test_parse_noqa_no_dups():
    """Test overlapping glob expansions don't return duplicate rules in noqa."""
    result = IgnoreMask._parse_noqa(
        comment="noqa:L0*5,L01*", line_no=0, line_pos=0, reference_map=dummy_rule_map
    )
    assert len(result.rules) == len(set(result.rules))


def test_parse_noqa_os_independent(monkeypatch):
    """Test that noqa directive parsing behaves identically on POSIX and Windows (#9005)."""
    test_inputs = [
        "noqa: disable=PRS,ALL",
        "noqa: disable=prs,all",
        "noqa: disable=LAYOUT",
        "noqa: disable=layout",
        "noqa: lt01",
        "noqa: LT01",
        "noqa: disable=PRS",
        "noqa: disable=prs",
    ]
    for inp in test_inputs:
        # Simulate POSIX where os.path.normcase is a no-op
        monkeypatch.setattr("os.path.normcase", lambda x: x)
        posix_res = IgnoreMask._parse_noqa(
            comment=inp, line_no=0, line_pos=0, reference_map=dummy_rule_map
        )

        # Simulate Windows where os.path.normcase lowercases
        monkeypatch.setattr("os.path.normcase", lambda x: x.lower())
        windows_res = IgnoreMask._parse_noqa(
            comment=inp, line_no=0, line_pos=0, reference_map=dummy_rule_map
        )

        assert posix_res == windows_res

    # Check specific semantics for PRS,ALL
    res = IgnoreMask._parse_noqa(
        comment="noqa: disable=PRS,ALL",
        line_no=0,
        line_pos=0,
        reference_map=dummy_rule_map,
    )
    assert res.action == "disable"
    assert "PRS" in res.rules
    assert set(dummy_rule_map["all"]).issubset(set(res.rules))

    # Check specific semantics for LAYOUT and layout (#9005)
    for c in ("noqa: disable=LAYOUT", "noqa: disable=layout"):
        res_layout = IgnoreMask._parse_noqa(
            comment=c,
            line_no=0,
            line_pos=0,
            reference_map=dummy_rule_map,
        )
        assert res_layout.action == "disable"
        assert set(dummy_rule_map["layout"]).issubset(set(res_layout.rules))

    # Check specific semantics for lt01 and LT01
    for c in ("noqa: lt01", "noqa: LT01"):
        res_lt = IgnoreMask._parse_noqa(
            comment=c,
            line_no=0,
            line_pos=0,
            reference_map=dummy_rule_map,
        )
        assert res_lt.rules == ("LT01",)

    # Check specific semantics for prs
    res_prs = IgnoreMask._parse_noqa(
        comment="noqa: disable=prs",
        line_no=0,
        line_pos=0,
        reference_map=dummy_rule_map,
    )
    assert res_prs.action == "disable"
    assert res_prs.rules == ("PRS",)


def test_noqa_disable_prs_all_os_independent(monkeypatch):
    """End-to-end test that -- noqa: disable=PRS,ALL works across OSes (#9005)."""
    sql = """-- noqa: disable=PRS,ALL
SELECT a   AS b FROM t
-- noqa: enable=PRS,ALL
"""
    for normcase_fn in (lambda x: x, lambda x: x.lower()):
        monkeypatch.setattr("os.path.normcase", normcase_fn)
        lntr = Linter(dialect="ansi", rules=["LT01"])
        result = lntr.lint_string_wrapped(sql)
        assert result.get_violations() == []


def test_from_source_with_dialect_no_inline_comment_matcher():
    """Fallback cleanly if a dialect has no inline_comment lexer matcher."""

    class _DialectWithoutInlineComment:
        lexer_matchers = []

    ignore_mask, violations = IgnoreMask.from_source_with_dialect(
        "SELECT 1 -- noqa: PRS",
        _DialectWithoutInlineComment(),
        dummy_rule_map,
    )

    assert violations == []
    assert ignore_mask.ignore_masked_violations([DummyLintError(1)]) == [
        DummyLintError(1)
    ]


@pytest.mark.parametrize(
    "noqa,violations,expected,used_noqas",
    [
        [
            [],
            [DummyLintError(1)],
            [
                0,
            ],
            [],
        ],
        [
            [dict(comment="noqa: LT01", line_no=1)],
            [DummyLintError(1)],
            [],
            [0],
        ],
        [
            [dict(comment="noqa: LT01", line_no=2)],
            [DummyLintError(1)],
            [0],
            [],
        ],
        [
            [dict(comment="noqa: LT02", line_no=1)],
            [DummyLintError(1)],
            [0],
            [],
        ],
        [
            [dict(comment="noqa: enable=LT01", line_no=1)],
            [DummyLintError(1)],
            [0],
            [],
        ],
        [
            [dict(comment="noqa: disable=LT01", line_no=1)],
            [DummyLintError(1)],
            [],
            [0],
        ],
        [
            [
                dict(comment="noqa: disable=LT01", line_no=2),
                dict(comment="noqa: enable=LT01", line_no=4),
            ],
            [DummyLintError(1)],
            [0],
            [],  # The disable wasn't used, neither was the enable.
        ],
        [
            [
                dict(comment="noqa: disable=LT01", line_no=2),
                dict(comment="noqa: enable=LT01", line_no=4),
            ],
            [DummyLintError(2)],
            [],
            [0, 1],  # Both were used.
        ],
        [
            [
                dict(comment="noqa: disable=LT01", line_no=2),
                dict(comment="noqa: enable=LT01", line_no=4),
            ],
            [DummyLintError(3)],
            [],
            [0, 1],  # Both were used.
        ],
        [
            [
                dict(comment="noqa: disable=LT01", line_no=2),
                dict(comment="noqa: enable=LT01", line_no=4),
            ],
            [DummyLintError(4)],
            [0],
            [1],  # The enable was matched, but the disable wasn't used.
        ],
        [
            [
                dict(comment="noqa: disable=all", line_no=2),
                dict(comment="noqa: enable=all", line_no=4),
            ],
            [DummyLintError(1)],
            [0],
            # TODO: This is an odd edge case, where we drop out in our
            # evaluation too early so see whether the "enable" is ever
            # matched. In this case _both_ are effectively unused, because
            # we never evaluate the last one. For a first pass I think this
            # might be an acceptable edge case.
            [],
        ],
        [
            [
                dict(comment="noqa: disable=all", line_no=2),
                dict(comment="noqa: enable=all", line_no=4),
            ],
            [DummyLintError(2)],
            [],
            [0, 1],  # Both were used.
        ],
        [
            [
                dict(comment="noqa: disable=all", line_no=2),
                dict(comment="noqa: enable=all", line_no=4),
            ],
            [DummyLintError(3)],
            [],
            [0, 1],  # Both were used.
        ],
        [
            [
                dict(comment="noqa: disable=all", line_no=2),
                dict(comment="noqa: enable=all", line_no=4),
            ],
            [DummyLintError(4)],
            [0],
            [1],  # The enable was matched, but the disable wasn't used.
        ],
        [
            [
                dict(comment="noqa: disable=LT01", line_no=2),
                dict(comment="noqa: enable=all", line_no=4),
            ],
            [
                DummyLintError(2, code="LT01"),
                DummyLintError(2, code="LT02"),
                DummyLintError(4, code="LT01"),
                DummyLintError(4, code="LT02"),
            ],
            [1, 2, 3],
            [0, 1],  # The enable matched. The disable also matched rules.
        ],
        [
            [
                dict(comment="noqa: disable=all", line_no=2),
                dict(comment="noqa: enable=LT01", line_no=4),
            ],
            [
                DummyLintError(2, code="LT01"),
                DummyLintError(2, code="LT02"),
                DummyLintError(4, code="LT01"),
                DummyLintError(4, code="LT02"),
            ],
            [2],
            [0, 1],  # The enable matched the disable. The disable also matched
        ],
        [
            [
                dict(
                    comment="Inline comment before inline ignore -- noqa: LT02",
                    line_no=1,
                )
            ],
            [DummyLintError(1)],
            [0],
            [],
        ],
        [
            [
                dict(
                    comment="Inline comment before inline ignore -- noqa: LT02",
                    line_no=1,
                ),
                dict(
                    comment="Inline comment before inline ignore -- noqa: LT02",
                    line_no=2,
                ),
            ],
            [
                DummyLintError(1),
                DummyLintError(2),
            ],
            [0, 1],
            [],  # Neither used because wrong code.
        ],
        [
            [
                dict(
                    comment="Inline comment before inline ignore -- noqa: L01*",
                    line_no=1,
                ),
            ],
            [
                DummyLintError(1),
            ],
            [0],
            [],  # Neither used because wrong code.
        ],
        [
            [
                dict(
                    comment="Inline comment before inline ignore -- noqa: LT*",
                    line_no=1,
                ),
            ],
            [
                DummyLintError(1),
            ],
            [],
            [0],  # Matched indirectly
        ],
    ],
    ids=[
        "1_violation_no_ignore",
        "1_violation_ignore_specific_line",
        "1_violation_ignore_different_specific_line",
        "1_violation_ignore_different_specific_rule",
        "1_violation_ignore_enable_this_range",
        "1_violation_ignore_disable_this_range",
        "1_violation_line_1_ignore_disable_specific_2_3",
        "1_violation_line_2_ignore_disable_specific_2_3",
        "1_violation_line_3_ignore_disable_specific_2_3",
        "1_violation_line_4_ignore_disable_specific_2_3",
        "1_violation_line_1_ignore_disable_all_2_3",
        "1_violation_line_2_ignore_disable_all_2_3",
        "1_violation_line_3_ignore_disable_all_2_3",
        "1_violation_line_4_ignore_disable_all_2_3",
        "4_violations_two_types_disable_specific_enable_all",
        "4_violations_two_types_disable_all_enable_specific",
        "1_violations_comment_inline_ignore",
        "2_violations_comment_inline_ignore",
        "1_violations_comment_inline_glob_ignore_unmatch",
        "1_violations_comment_inline_glob_ignore_match",
    ],
)
def test_linted_file_ignore_masked_violations(
    noqa: dict, violations: list[SQLBaseError], expected, used_noqas
):
    """Test that _ignore_masked_violations() correctly filters violations."""
    ignore_mask = [
        IgnoreMask._parse_noqa(reference_map=dummy_rule_map, line_pos=0, **c)
        for c in noqa
    ]
    result = IgnoreMask(ignore_mask).ignore_masked_violations(violations)
    expected_violations = [v for i, v in enumerate(violations) if i in expected]
    assert expected_violations == result
    # Check whether "used" evaluation works
    expected_used = [ignore_mask[i] for i, _ in enumerate(noqa) if i in used_noqas]
    actually_used = [i for i in ignore_mask if i.used]
    assert actually_used == expected_used


def test_linter_noqa():
    """Test "noqa" feature at the higher "Linter" level."""
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "dialect": "bigquery",  # Use bigquery to allow hash comments.
                "rules": "AL02, LT04",
            }
        )
    )
    sql = """
    SELECT
        col_a a,
        col_b b, --noqa: disable=AL02
        col_c c,
        col_d d, --noqa: enable=AL02
        col_e e,
        col_f f,
        col_g g,  --noqa
        col_h h,
        col_i i, --noqa:AL02
        col_j j,
        col_k k, --noqa:AL03
        col_l l,
        col_m m,
        col_n n, --noqa: disable=all
        col_o o,
        col_p p, --noqa: enable=all
        col_q q, --Inline comment --noqa: AL02
        col_r r, /* Block comment */ --noqa: AL02
        col_s s # hash comment --noqa: AL02
        -- We trigger both AL02 (implicit aliasing)
        -- and LT04 (leading commas) here to
        -- test glob ignoring of multiple rules.
        , col_t t --noqa: L01*
        , col_u u -- Some comment --noqa: L01*
        , col_v v -- We can ignore both AL02 and LT04 -- noqa: L01[29]
    FROM foo
        """
    result = lntr.lint_string(sql)
    violations = result.get_violations()
    assert {3, 6, 7, 8, 10, 12, 13, 14, 15, 18} == {v.line_no for v in violations}


def test_linter_noqa_with_templating():
    """Similar to test_linter_noqa, but uses templating (Jinja)."""
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "dialect": "bigquery",  # Use bigquery to allow hash comments.
                "templater": "jinja",
                "rules": "LT05",
            }
        )
    )
    sql = "\n"
    '"{%- set a_var = ["1", "2"] -%}\n'
    "SELECT\n"
    "  this_is_just_a_very_long_line_for_demonstration_purposes_of_a_bug_involving_"
    "templated_sql_files, --noqa: LT05\n"
    "  this_is_not_so_big a, --Inline comment --noqa: AL02\n"
    "  this_is_not_so_big b, /* Block comment */ --noqa: AL02\n"
    "  this_is_not_so_big c, # hash comment --noqa: AL02\n"
    "  this_is_just_a_very_long_line_for_demonstration_purposes_of_a_bug_involving_"
    "templated_sql_files, --noqa: L01*\n"
    "FROM\n"
    "  a_table\n"
    "    "
    result = lntr.lint_string(sql)
    assert not result.get_violations()


def test_linter_noqa_template_errors():
    """Similar to test_linter_noqa, but uses templating (Jinja)."""
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "templater": "jinja",
                "dialect": "ansi",
            }
        )
    )
    sql = """select * --noqa: TMP
from raw
where
    balance_date >= {{ execution_date - macros.timedelta() }}  --noqa: TMP
"""
    result = lntr.lint_string(sql)
    assert not result.get_violations()


@pytest.mark.parametrize("disable_noqa", [True, False])
@pytest.mark.parametrize(
    "sql", ["SELEC * FROM foo -- noqa: PRS\n", "{% if 1 > '2' %} -- noqa: TMP\n"]
)
def test_linter_noqa_prs(sql, disable_noqa, caplog):
    """Test "noqa" feature to ignore PRS or TMP at the higher "Linter" level.

    Because templating and parsing failures prevent a fully formed parse tree
    to be formed the rely on slightly different routines to ensure ignores are
    still applied.
    """
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "disable_noqa": disable_noqa,
                "dialect": "ansi",
            }
        )
    )
    with caplog.at_level(logging.DEBUG, logger="sqlfluff.linter"):
        result = lntr.lint_string(sql)
    violations = result.get_violations()
    # In both the templating fail and parsing fail cases, the failures should be
    # ignored because of the inline ignore, _unless_ `disable_noqa`` is set.
    if disable_noqa:
        assert violations
    else:
        assert not violations


def test_linter_noqa_tmp():
    """Test "noqa" feature to ignore TMP at the higher "Linter" level."""
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "exclude_rules": "LT13",
                "dialect": "ansi",
            }
        )
    )
    sql = """
SELECT {{ col_a }} AS a -- noqa: TMP,PRS
FROM foo;
"""
    result = lntr.lint_string(sql)
    print(result.tree.stringify())
    violations = result.get_violations()
    assert not violations


def test_linter_noqa_disable():
    """Test "noqa" comments can be disabled via the config."""
    lntr_noqa_enabled = Linter(
        config=FluffConfig(
            overrides={
                "rules": "AL02",
                "dialect": "ansi",
            }
        )
    )
    lntr_noqa_disabled = Linter(
        config=FluffConfig(
            overrides={
                "disable_noqa": True,
                "rules": "AL02",
                "dialect": "ansi",
            }
        )
    )
    # This query raises AL02, but it is being suppressed by the inline noqa comment.
    # We can ignore this comment by setting disable_noqa = True in the config
    # or by using the --disable-noqa flag in the CLI.
    sql = """
    SELECT col_a a --noqa: AL02
    FROM foo
    """

    # Verify that noqa works as expected with disable_noqa = False (default).
    result_noqa_enabled = lntr_noqa_enabled.lint_string(sql)
    violations_noqa_enabled = result_noqa_enabled.get_violations()
    assert len(violations_noqa_enabled) == 0

    # Verify that noqa comment is ignored with disable_noqa = True.
    result_noqa_disabled = lntr_noqa_disabled.lint_string(sql)
    violations_noqa_disabled = result_noqa_disabled.get_violations()
    assert len(violations_noqa_disabled) == 1
    assert violations_noqa_disabled[0].rule.code == "AL02"


def test_linter_disable_noqa_except():
    """Test "noqa" comments can be disabled via the config."""
    lntr_disable_noqa_except_al02 = Linter(
        config=FluffConfig(
            overrides={
                "disable_noqa_except": "AL02",
                "rules": "AL02, CP01",
                "dialect": "ansi",
            }
        )
    )
    lntr_disable_noqa_except_core = Linter(
        config=FluffConfig(
            overrides={
                "disable_noqa_except": "core",
                "rules": "AL02, CP01",
                "dialect": "ansi",
            }
        )
    )
    # This query raises AL02 and CP01 but it is being suppressed by the inline noqa
    # comments. We can partially ignore these comment by setting
    # disable_noqa_except = rule_list in the config or by using the
    # --disable-noqa-except option in the CLI.
    sql = """
    SELECT
    col_a a, --noqa: AL02
    col_b b --noqa: aliasing
    from foo; --noqa: CP01
    """

    # Verify that noqa comment is ignored with
    # disable_noqa_except = AL02 (base rule name).
    result_disable_noqa_except_al02 = lntr_disable_noqa_except_al02.lint_string(sql)
    violations_disable_noqa_except_al02 = (
        result_disable_noqa_except_al02.get_violations()
    )
    assert len(violations_disable_noqa_except_al02) == 1
    assert violations_disable_noqa_except_al02[0].rule.code == "CP01"

    # Verify that noqa works as expected with disable_noqa_except = core (rule alias).
    result_disable_noqa_except_core = lntr_disable_noqa_except_core.lint_string(sql)
    violations_disable_noqa_except_core = (
        result_disable_noqa_except_core.get_violations()
    )
    assert len(violations_disable_noqa_except_core) == 0


def test_linter_disable_noqa_except_line_range():
    """Test line-range noqa directives with disable_noqa_except (#8834)."""
    lntr_disable_noqa_except_cp01 = Linter(
        config=FluffConfig(
            overrides={
                "disable_noqa_except": "CP01",
                "rules": "LT01, CP01",
                "dialect": "ansi",
            }
        )
    )
    lntr_disable_noqa_except_lt01 = Linter(
        config=FluffConfig(
            overrides={
                "disable_noqa_except": "LT01",
                "rules": "LT01, CP01",
                "dialect": "ansi",
            }
        )
    )
    # This query raises CP01 and LT01 violations on line 3.
    # It contains a range directive disabling LT01.
    sql = """select 1 -- noqa: disable=LT01
;
SELECT a+b FROM t
"""

    # When disable_noqa_except is CP01, the range directive for LT01 is not
    # allowed and should have no effect (both CP01 and LT01 violations remain).
    result_cp01 = lntr_disable_noqa_except_cp01.lint_string(sql)
    violations_cp01 = result_cp01.get_violations()
    assert [v.rule_code() for v in violations_cp01] == ["CP01", "LT01", "LT01", "CP01"]

    # When disable_noqa_except is LT01, the range directive for LT01 is
    # allowed, so LT01 violations are suppressed while CP01 violations remain.
    result_lt01 = lntr_disable_noqa_except_lt01.lint_string(sql)
    violations_lt01 = result_lt01.get_violations()
    assert [v.rule_code() for v in violations_lt01] == ["CP01", "CP01"]


def test_linter_noqa_macro_endmacro_placeholder():
    """LT02 on placeholder lines should report the target line and honor noqa."""
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "dialect": "bigquery",
                "templater": "jinja",
                "rules": "LT02",
            }
        )
    )
    sql_without_noqa = "{% macro foo() %}\n    {% set x = 1 %}\n    {% endmacro %}\n"
    violations = lntr.lint_string(sql_without_noqa).get_violations()
    assert [(v.rule_code(), v.line_no) for v in violations] == [("LT02", 3)]

    sql_with_noqa = (
        "{% macro foo() %}\n    {% set x = 1 %}\n    {% endmacro %} -- noqa\n"
    )
    assert lntr.lint_string(sql_with_noqa).get_violations() == []


@pytest.mark.parametrize(
    "dialect,marker", [("bigquery", "--"), ("bigquery", "#"), ("snowflake", "//")]
)
def test_linter_noqa_skipped_source_if_block(dialect, marker):
    """Inline noqa after skipped block_start works without leaking from skipped body."""
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "dialect": dialect,
                "templater": "jinja",
                "rules": "LT02",
            }
        )
    )
    sql_suppressed = (
        "SELECT 1;\n"
        f"        {{% if False %}} {marker} noqa\n"
        "    SELECT 2\n"
        f"        {{% endif %}} {marker} noqa\n"
        "SELECT 3\n"
    )
    assert lntr.lint_string(sql_suppressed).get_violations() == []

    sql_no_leak = (
        "SELECT 1;\n"
        "{% if False %}\n"
        f"    SELECT 2 {marker} noqa: disable=all\n"
        "{% endif %}\n"
        "        SELECT 3\n"
    )
    violations = lntr.lint_string(sql_no_leak).get_violations()
    assert [(v.rule_code(), v.line_no) for v in violations] == [("LT02", 5)]


def test_linter_noqa_macro_if_execute_placeholder():
    """LT02 on {% if execute %} inside macro reports line 4 and honors inline noqa."""
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "dialect": "bigquery",
                "templater": "jinja",
                "rules": "LT02",
            }
        )
    )
    sql_without_noqa = (
        "{% macro foo() %}\n"
        "    {% set x = 1 %}\n"
        "\n"
        "        {% if execute %}\n"
        "    SELECT 1\n"
        "    {% endif %}\n"
        "{% endmacro %}\n"
    )
    violations = lntr.lint_string(sql_without_noqa).get_violations()
    assert [(v.rule_code(), v.line_no) for v in violations] == [("LT02", 4)]

    sql_with_noqa = (
        "{% macro foo() %}\n"
        "    {% set x = 1 %}\n"
        "\n"
        "        {% if execute %} -- noqa\n"
        "    SELECT 1\n"
        "    {% endif %}\n"
        "{% endmacro %}\n"
    )
    assert lntr.lint_string(sql_with_noqa).get_violations() == []

    sql_malformed_noqa = (
        "{% macro foo() %}\n    {% set x = 1 %} -- noqa?\n{% endmacro %}\n"
    )
    malformed_violations = lntr.lint_string(sql_malformed_noqa).get_violations()
    assert any(
        isinstance(v, SQLParseError) and v.line_no == 2 for v in malformed_violations
    )


def test_ignore_mask_from_tree_without_dialect():
    """IgnoreMask.from_tree remains backwards-compatible when dialect is omitted."""
    lntr = Linter(dialect="ansi")
    parsed = lntr.parse_string("SELECT 1 -- noqa: LT01\n")
    assert parsed.tree is not None
    ignore_mask, ignore_violations = IgnoreMask.from_tree(parsed.tree, dummy_rule_map)
    assert ignore_violations == []
    assert len(ignore_mask._ignore_list) == 1
    assert ignore_mask._ignore_list[0].line_no == 1
