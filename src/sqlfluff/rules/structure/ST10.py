"""Implementation of Rule ST10."""

from collections.abc import Iterator

from sqlfluff.core.rules import BaseRule, EvalResultType, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler


class Rule_ST10(BaseRule):
    """Redundant constant expression.

    Including an expression that always evaluates to
    either ``TRUE`` or ``FALSE`` regardless of the input columns is
    unnecessary and makes statements harder to read and understand.

    Constant conditions are sometimes mistakes (by mistyping the column
    name intended), and sometimes the result of incorrect information that
    they are necessary in some circumstances. In the former case, they can
    sometimes result in a cartesian join if it was supposed to be a join
    condition. Given the ambiguity of intent, this rule does not suggest
    an automatic fix, and instead invites the user to resolve the problem
    manually.

    Comparisons containing a function that the dialect's vendor documents as
    returning a random value on each call, such as ``random()`` in PostgreSQL
    or ``RAND()`` in MySQL, are skipped because repeated calls can return
    different values within one statement. This includes nested calls. Other
    functions retain the usual checks, including unknown functions.

    **Anti-pattern**

    .. code-block:: sql

        SELECT *
        FROM my_table
        -- This following WHERE clause is redundant.
        WHERE my_table.col = my_table.col

    **Best practice**

    .. code-block:: sql

        SELECT *
        FROM my_table
        -- Replace with a condition that includes meaningful logic,
        -- or remove the condition entirely.
        WHERE my_table.col > 3
    """

    name = "structure.constant_expression"
    aliases = ()
    groups: tuple[str, ...] = ("all", "structure")
    config_keywords = []
    crawl_behaviour = SegmentSeekerCrawler({"expression"})
    is_fix_compatible = False
    # Each vendor below documents these calls as producing random values on each
    # invocation, so comparing two of them is not a constant expression.
    # This rule does not inspect call arguments, so a seeded call such as
    # ``RAND(5)`` is exempted too, even though vendors document the seeded form
    # as repeatable. That misses a redundant comparison rather than reporting a
    # valid one.
    # Dialect names are listed in full because the lookup below is by exact
    # name and does not follow dialect inheritance.
    _nondeterministic_functions = {
        dialect: functions
        for dialects, functions in (
            # https://www.sqlite.org/lang_corefunc.html#random
            (("sqlite",), {"RANDOM", "RANDOMBLOB"}),
            # https://www.postgresql.org/docs/current/functions-math.html
            # https://www.postgresql.org/docs/current/functions-uuid.html
            (("postgres",), {"RANDOM", "RANDOM_NORMAL", "GEN_RANDOM_UUID"}),
            # https://techdocs.broadcom.com/us/en/vmware-tanzu/data-solutions/tanzu-greenplum/7/greenplum-database/ref_guide-function-summary.html
            (("greenplum",), {"RANDOM"}),
            # https://duckdb.org/docs/stable/sql/functions/numeric
            (("duckdb",), {"RANDOM"}),
            # https://docs.aws.amazon.com/redshift/latest/dg/r_RANDOM.html
            (("redshift",), {"RANDOM"}),
            # https://dev.mysql.com/doc/refman/8.4/en/mathematical-functions.html
            # https://dev.mysql.com/doc/refman/8.4/en/miscellaneous-functions.html
            (("mysql", "mariadb", "doris", "starrocks"), {"RAND", "UUID"}),
            # https://docs.snowflake.com/en/sql-reference/functions/random
            # https://docs.snowflake.com/en/sql-reference/functions/uuid_string
            (("snowflake",), {"RANDOM", "UUID_STRING"}),
            # https://cloud.google.com/bigquery/docs/reference/standard-sql/mathematical_functions
            # https://cloud.google.com/bigquery/docs/reference/standard-sql/utility-functions
            (("bigquery",), {"RAND", "GENERATE_UUID"}),
            # https://learn.microsoft.com/en-us/sql/t-sql/functions/newid-transact-sql
            # https://learn.microsoft.com/en-us/sql/t-sql/functions/rand-transact-sql
            (("tsql",), {"NEWID", "RAND"}),
            # https://trino.io/docs/current/functions/math.html
            # https://trino.io/docs/current/functions/uuid.html
            (("trino", "athena"), {"RAND", "RANDOM", "UUID"}),
            # https://spark.apache.org/docs/latest/api/sql/math-functions/
            # https://spark.apache.org/docs/latest/api/sql/misc-functions/
            (("sparksql", "databricks"), {"RAND", "RANDN", "RANDOM", "UUID"}),
            # https://clickhouse.com/docs/sql-reference/functions/random-functions
            # https://clickhouse.com/docs/sql-reference/functions/uuid-functions
            (("clickhouse",), {"RAND", "RAND64", "RANDCANONICAL", "GENERATEUUIDV4"}),
        )
        for dialect in dialects
    }

    def _eval(self, context: RuleContext) -> EvalResultType:
        return [lint_result for lint_result in self._eval_gen(context)]

    def _eval_gen(self, context: RuleContext) -> Iterator[LintResult]:
        assert context.segment.is_type("expression")
        subsegments = context.segment.segments
        count_subsegments = len(subsegments)
        # The following literal expressions are allowable because they're
        # often included in auto-generated code.
        # NOTE: In future this could become a configuration option.
        allowable_literal_expressions = {"1 = 1", "1 = 0"}
        nondeterministic_functions = self._nondeterministic_functions.get(
            context.dialect.name, set()
        )

        for idx, seg in enumerate(context.segment.segments):
            if seg.is_type("comparison_operator"):
                if seg.raw not in ("=", "!=", "<>"):
                    continue

                lhs_idx, lhs = next(
                    (
                        (i, subsegments[i])
                        for i in range(idx - 1, -1, -1)
                        if not subsegments[i].is_whitespace
                    ),
                    (None, None),
                )

                rhs_idx, rhs = next(
                    (
                        (i, subsegments[i])
                        for i in range(idx + 1, count_subsegments, 1)
                        if not subsegments[i].is_whitespace
                    ),
                    (None, None),
                )
                if lhs is None or rhs is None or lhs_idx is None or rhs_idx is None:
                    # Should be unreachable with correctly parsed tree
                    continue  # pragma: no cover

                if lhs.is_templated or rhs.is_templated:
                    continue

                prev_before_lhs = (
                    next(
                        (
                            subsegments[i]
                            for i in range(lhs_idx - 1, -1, -1)
                            if not subsegments[i].is_whitespace
                        ),
                        None,
                    )
                    if lhs_idx > 0
                    else None
                )

                next_after_rhs = next(
                    (
                        subsegments[i]
                        for i in range(rhs_idx + 1, count_subsegments, 1)
                        if not subsegments[i].is_whitespace
                    ),
                    None,
                )

                # We treat the pieces immediately left and right of `=` as its operands.
                # After AND or OR, that is correct (e.g. `... OR 1 = 2`).
                # After other binary operators, it is not correct (e.g. `num % 2 = 0`
                # on the left, or `flags = flags & @mask` on the right).
                if (
                    prev_before_lhs is not None
                    and prev_before_lhs.is_type("binary_operator")
                    and prev_before_lhs.raw_normalized().upper() not in ("AND", "OR")
                ):
                    continue
                if (
                    next_after_rhs is not None
                    and next_after_rhs.is_type("binary_operator")
                    and next_after_rhs.raw_normalized().upper() not in ("AND", "OR")
                ):
                    continue

                # literals need explicit handling (due to well-defined allow-list)
                if lhs.is_type("literal") and rhs.is_type("literal"):
                    expr_s = f"{lhs.raw_normalized()} {seg.raw} {rhs.raw_normalized()}"
                    if expr_s in allowable_literal_expressions:
                        # ignore based on allowlist
                        continue
                else:
                    if lhs.type != rhs.type:
                        continue
                    if lhs.raw_normalized() != rhs.raw_normalized():
                        continue
                    # Only exempt documented functions that can vary within a statement.
                    if any(
                        function_name.raw_normalized().upper()
                        in nondeterministic_functions
                        for operand in (lhs, rhs)
                        for function_name in operand.recursive_crawl("function_name")
                    ):
                        continue

                # attach violation to eq/ne operator in expression
                yield LintResult(seg)
