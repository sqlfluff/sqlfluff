"""Implementation of Rule RF02."""

from collections.abc import Iterator
from typing import Optional

import regex

from sqlfluff.core.dialects.common import AliasInfo, ColumnAliasInfo, qualification
from sqlfluff.core.parser import BaseSegment
from sqlfluff.core.rules import LintResult, RuleContext
from sqlfluff.rules.aliasing.AL04 import Rule_AL04
from sqlfluff.utils.analysis.select import get_select_statement_info


class Rule_RF02(Rule_AL04):
    """References should be qualified if select has more than one referenced table/view.

    .. note::
       Except if they're present in a ``USING`` clause.

    **Anti-pattern**

    In this example, the reference ``vee`` has not been declared,
    and the variables ``a`` and ``b`` are potentially ambiguous.

    .. code-block:: sql

        SELECT a, b
        FROM foo
        LEFT JOIN vee ON vee.a = foo.a

    **Best practice**

    Add the references.

    .. code-block:: sql

        SELECT foo.a, vee.b
        FROM foo
        LEFT JOIN vee ON vee.a = foo.a
    """

    name = "references.qualification"
    aliases = ("L027",)
    groups = ("all", "references")
    # Crawl behaviour is defined in AL04
    config_keywords = [
        "ignore_words",
        "ignore_words_regex",
        "subqueries_ignore_external_references",
    ]
    _dialects_with_row_references = [
        "bigquery",
        "postgres",
        "redshift",
    ]

    # Config type hints
    ignore_words_regex: str
    ignore_words_list: list[str]
    subqueries_ignore_external_references: bool

    def _lint_references_and_aliases(
        self,
        table_aliases: list[AliasInfo],
        standalone_aliases: list[BaseSegment],
        references,
        col_aliases: list[ColumnAliasInfo],
        using_cols: list[BaseSegment],
        parent_select: Optional[BaseSegment],
        rule_context: RuleContext,
    ) -> Optional[list[LintResult]]:
        if parent_select:
            parent_select_info = get_select_statement_info(
                parent_select, rule_context.dialect
            )
            if parent_select_info:
                parent_semi_anti_elements, parent_semi_anti_on_conditions = (
                    self._get_semi_anti_join_info(parent_select)
                )
                in_parent_semi_anti_on = any(
                    on_cond.path_to(rule_context.segment)
                    for on_cond in parent_semi_anti_on_conditions
                )
                # If we are looking at a subquery, include any table references
                for table_alias in parent_select_info.table_aliases:
                    is_from = self._is_root_from_clause(rule_context)
                    if (
                        table_alias.from_expression_element.path_to(
                            rule_context.segment
                        )
                        or is_from
                        or self.subqueries_ignore_external_references
                        or (
                            not in_parent_semi_anti_on
                            and any(
                                table_alias.from_expression_element is elem
                                for elem in parent_semi_anti_elements
                            )
                        )
                    ):
                        # Skip the subquery alias itself or if the subquery is inside
                        # of a `from` or `join`` clause that isn't a nested where clause
                        continue
                    table_aliases.append(table_alias)

        # Do we have more than one? If so, all references should be qualified.
        if len(table_aliases) <= 1:
            return None

        # SEMI and ANTI joins only project columns from the left-hand side.
        # Their right-hand table is only in scope inside its own ON condition,
        # so outside those ON conditions it should not count toward making
        # unqualified references ambiguous.
        semi_anti_elements, semi_anti_on_conditions = self._get_semi_anti_join_info(
            rule_context.segment
        )
        non_semi_anti_aliases = [
            alias
            for alias in table_aliases
            if not any(
                alias.from_expression_element is elem for elem in semi_anti_elements
            )
        ]

        # Get the ignore_words_list configuration.
        ignore_words_list = self.ignore_words_list

        sql_variables = self._find_sql_variables(rule_context)
        using_col_names = {using_col.raw_normalized() for using_col in using_cols}
        row_reference_aliases = (
            {alias.segment.raw_normalized() for alias in table_aliases if alias.segment}
            if rule_context.dialect.name in self._dialects_with_row_references
            else set()
        )

        # A buffer to keep any violations.
        violation_buff = []
        # Check all the references that we have.
        for r in references:
            # Outside a SEMI/ANTI join's ON condition, its right-hand table is not
            # in scope; skip if at most one non-SEMI/ANTI table remains.
            if len(non_semi_anti_aliases) <= 1 and not any(
                on_cond.path_to(r) for on_cond in semi_anti_on_conditions
            ):
                continue

            # Skip if in ignore list
            if ignore_words_list and r.raw.lower() in ignore_words_list:
                continue

            # Skip if a sql variable name inside the file
            if r.raw.lower() in sql_variables:
                continue

            # Skip if matches ignore regex
            if self.ignore_words_regex and regex.search(self.ignore_words_regex, r.raw):
                continue

            this_ref_type = qualification(r, rule_context.dialect.name)
            # Discard column aliases that
            # refer to the current column reference.
            col_alias_names = [
                c.alias_identifier_name
                for c in col_aliases
                if r not in c.column_reference_segments
            ]
            if (
                this_ref_type == "unqualified"
                # Allow unqualified columns that
                # are actually aliases defined
                # in a different select clause element.
                and r.raw not in col_alias_names
                # Allow columns defined in a USING expression.
                and r.raw_normalized() not in using_col_names
                # Allow columns defined as standalone aliases
                # (e.g. value table functions from bigquery)
                and r.raw not in [a.raw for a in standalone_aliases]
                # Allow whole-row references to table aliases in dialects that
                # support them.
                and r.raw_normalized() not in row_reference_aliases
            ):
                violation_buff.append(
                    LintResult(
                        anchor=r,
                        description=f"Unqualified reference {r.raw!r} found in "
                        "select with more than one referenced table/view.",
                    )
                )

        return violation_buff or None

    def _is_root_from_clause(self, rule_context: RuleContext) -> bool:
        """This is to determine if a subquery is part of the from clause.

        Any subqueries in the `from_clause` should be ignore, unless they are a nested
        correlated query.
        """
        is_from = False
        for x in reversed(rule_context.parent_stack):
            if x.is_type("from_clause"):
                is_from = True
                break
            elif x.is_type("where_clause"):
                break
        return is_from

    def _find_sql_variables(self, rule_context: RuleContext) -> set[str]:
        """Get the variables and parameters which the current query can use.

        This includes any `DECLARE`d variables in the whole of the linted file. It
        assumes that the declare statement is going to be used before any reference.
        """
        sql_variables: set[str] = set()

        # Check for bigquery declared variables. These may only exists at the top of
        # the file or at the beginning of a `BEGIN` block. The risk of collision
        # _should_ be low and no `IF` chain searching should be required.
        if rule_context.dialect.name == "bigquery":
            sql_variables |= {
                identifier.raw.lower()
                for declare in rule_context.parent_stack[0].recursive_crawl(
                    "declare_segment"
                )
                for identifier in declare.get_children("identifier")
            }
            sql_variables |= {
                name.raw.lower()
                for name in self._iter_bigquery_parameters(rule_context.parent_stack)
            }

        # TODO: Add any additional dialect specific variable names

        return sql_variables

    @staticmethod
    def _iter_bigquery_parameters(
        parent_stack: tuple[BaseSegment, ...],
    ) -> Iterator[BaseSegment]:
        """Get the names of the parameters and loop variables visible in a query.

        Parameters are only visible within the function or procedure which defines
        them, and loop variables only within the body of the loop.
        """
        for idx, parent in enumerate(parent_stack):
            if parent.is_type(
                "create_function_statement", "create_procedure_statement"
            ):
                for parameter_list in parent.get_children(
                    "function_parameter_list", "procedure_parameter_list"
                ):
                    for bracketed in parameter_list.get_children("bracketed"):
                        yield from bracketed.get_children("parameter")
            elif parent.is_type("create_table_function_statement"):
                for bracketed in parent.get_children("bracketed"):
                    for definition in bracketed.get_children("column_definition"):
                        yield from definition.get_children("identifier")
            elif parent.is_type("for_in_statements"):
                # The loop itself is the parent of its body.
                yield from parent_stack[idx - 1].get_children("identifier")

    @staticmethod
    def _get_semi_anti_join_info(
        select_statement: BaseSegment,
    ) -> tuple[list[BaseSegment], list[BaseSegment]]:
        """Return right-hand elements and ON conditions for SEMI/ANTI joins."""
        semi_anti_elements: list[BaseSegment] = []
        semi_anti_on_conditions: list[BaseSegment] = []
        from_clause = select_statement.get_child("from_clause")
        if not from_clause:
            return semi_anti_elements, semi_anti_on_conditions

        for from_expression in from_clause.get_children("from_expression"):
            for join_clause in from_expression.get_children("join_clause"):
                join_keywords = {
                    keyword.raw_upper for keyword in join_clause.get_children("keyword")
                }
                if (
                    join_keywords.intersection({"SEMI", "ANTI"})
                    and "RIGHT" not in join_keywords
                ):
                    semi_anti_elements.extend(
                        join_clause.get_children("from_expression_element")
                    )
                    semi_anti_on_conditions.extend(
                        join_clause.get_children("join_on_condition")
                    )

        return semi_anti_elements, semi_anti_on_conditions
