"""Implementation of Rule CV03."""

from typing import Optional

from sqlfluff.core.parser import BaseSegment, SymbolSegment
from sqlfluff.core.rules import (
    BaseRule,
    EvalResultType,
    LintFix,
    LintResult,
    RuleContext,
)
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.utils.functional import FunctionalContext, sp


class Rule_CV03(BaseRule):
    """Trailing commas within select clause.

    .. note::
       For many database backends this is allowed. For some users
       this may be something they wish to enforce (in line with
       Python best practice). Many database backends regard this
       as a syntax error, and as such the `SQLFluff` default is to
       forbid trailing commas in the select clause.

       Set ``select_clause_trailing_comma`` to
       ``require_multiline_forbid_single_line`` to require trailing commas
       only for multiline SELECT clauses. This uses the rendered SQL from
       the SELECT keyword through the last target, ignoring trailing comments,
       whitespace and commas when determining whether a clause is multiline.

       Set ``create_table_trailing_comma`` to ``forbid`` to also flag a
       trailing comma after the last item of a ``CREATE TABLE`` definition.
       Some dialects (e.g. BigQuery) accept one, so the default is to
       ``ignore`` it.

    **Anti-pattern**

    .. code-block:: sql

        SELECT
            a,
            b,
        FROM foo

    **Best practice**

    .. code-block:: sql

        SELECT
            a,
            b
        FROM foo
    """

    name = "convention.select_trailing_comma"
    aliases = ("L038",)
    groups = ("all", "core", "convention")
    config_keywords = [
        "select_clause_trailing_comma",
        "create_table_trailing_comma",
    ]
    crawl_behaviour = SegmentSeekerCrawler({"select_clause", "create_table_statement"})
    is_fix_compatible = True

    def _eval(self, context: RuleContext) -> EvalResultType:
        """Trailing commas within select clause."""
        # Config type hints
        self.select_clause_trailing_comma: str
        self.create_table_trailing_comma: str

        if context.segment.is_type("create_table_statement"):
            return self._eval_create_table(context)

        segment = FunctionalContext(context).segment
        children = segment.children()
        # Iterate content to find last element
        last_content: BaseSegment = children.last(sp.is_code())[0]

        # Resolve the policy per clause without changing the configured mode.
        comma_policy = self.select_clause_trailing_comma
        if comma_policy == "require_multiline_forbid_single_line":
            code_segments = segment.raw_segments.select(
                sp.and_(sp.is_code(), sp.not_(sp.is_type("comma")))
            )
            first_code, last_code = code_segments[0], code_segments[-1]
            assert first_code.pos_marker
            assert last_code.pos_marker
            start_line = first_code.pos_marker.working_line_no
            end_line = last_code.pos_marker.working_loc_after(last_code.raw)[0]
            comma_policy = "require" if start_line != end_line else "forbid"

        if comma_policy == "forbid":
            # Is it a comma?
            if last_content.is_type("comma"):
                # The last content is a comma. Before we try and remove it, we
                # should check that it's safe. One edge case is that it's a trailing
                # comma in a loop, but that if we try and remove it, we also break
                # the previous examples. We should check that this comma doesn't
                # share a source position with any other commas in the same select.

                # If there isn't a source position, then it's safe to remove, it's
                # a recent addition.
                if not last_content.pos_marker:  # pragma: no cover
                    fixes = [LintFix.delete(last_content)]
                else:
                    comma_pos = last_content.pos_marker.source_position()
                    for seg in context.segment.segments:
                        if seg.is_type("comma"):
                            if not seg.pos_marker:  # pragma: no cover
                                continue
                            elif seg.pos_marker.source_position() == comma_pos:
                                if seg is not last_content:
                                    # Not safe to fix
                                    self.logger.info(
                                        "Preventing deletion of %s, because source "
                                        "position is the same as %s. Templated "
                                        "positions are %s and %s.",
                                        last_content,
                                        seg,
                                        last_content.pos_marker.templated_position(),
                                        seg.pos_marker.templated_position(),
                                    )
                                    fixes = []
                                    break
                    else:
                        # No matching commas found. It's safe.
                        fixes = [LintFix.delete(last_content)]

                return LintResult(
                    anchor=last_content,
                    fixes=fixes,
                    description="Trailing comma in select statement forbidden",
                )
        elif comma_policy == "require":
            if not last_content.is_type("comma"):
                new_comma = SymbolSegment(",", type="comma")
                return LintResult(
                    anchor=last_content,
                    fixes=[LintFix.replace(last_content, [last_content, new_comma])],
                    description="Trailing comma in select statement required",
                )
        return None

    def _eval_create_table(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Trailing commas within the column list of a CREATE TABLE."""
        if self.create_table_trailing_comma != "forbid":
            return None
        results = []
        for bracketed in context.segment.get_children("bracketed"):
            code = [seg for seg in bracketed.segments if seg.is_code]
            # The last code segment is the closing bracket.
            if len(code) < 2 or not code[-2].is_type("comma"):
                continue
            # In a templated loop every comma comes from the same place in the
            # source, so removing the last one would remove them all.
            comma = code[-2]
            fixes = [LintFix.delete(comma)]
            if comma.pos_marker:
                source_position = comma.pos_marker.source_position()
                if any(
                    other is not comma
                    and other.is_type("comma")
                    and other.pos_marker
                    and other.pos_marker.source_position() == source_position
                    for other in code
                ):
                    fixes = []
            results.append(
                LintResult(
                    anchor=comma,
                    fixes=fixes,
                    description="Trailing comma in CREATE TABLE forbidden",
                )
            )
        return results or None
