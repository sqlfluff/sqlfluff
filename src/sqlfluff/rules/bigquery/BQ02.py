"""Implementation of Rule BQ02."""

from typing import Optional

from sqlfluff.core.rules import BaseRule, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler


class Rule_BQ02(BaseRule):
    """Enforce the use of final variables in BigQuery ``WITH`` expressions.

    BigQuery's ``WITH`` expression can end with either a variable that was
    assigned inside the expression, or with an arbitrary expression:

    .. code-block:: sql

        SELECT WITH(foo AS 1 + 2, foo * 2) AS baz;

        SELECT WITH(foo AS 1 + 2, bar AS foo * 2, bar) AS baz;

    The first form skips the final variable. This rule makes the choice
    explicit with the ``use_final_variable`` config:

    - ``True``: the last item of the ``WITH`` expression must be a variable
      assigned in that expression.
    - ``False``: the last item must not be a variable.
    - ``consistent`` (default): the style of the first ``WITH`` expression in
      the file is used for the rest.

    This rule only applies to the ``bigquery`` dialect and is lint only.

    **Anti-pattern**

    With ``use_final_variable = True``, ending with an expression:

    .. code-block:: sql

        SELECT WITH(foo AS 1 + 2, foo * 2) AS baz;

    With ``use_final_variable = False``, ending with a variable:

    .. code-block:: sql

        SELECT WITH(foo AS 1 + 2, bar AS foo * 2, bar) AS baz;

    **Best practice**

    .. code-block:: sql

        SELECT WITH(foo AS 1 + 2, bar AS foo * 2, bar) AS baz;

    """

    name = "bigquery.use_final_variable"
    aliases = ()
    groups = ("all", "bigquery")
    config_keywords = ["use_final_variable"]
    crawl_behaviour = SegmentSeekerCrawler({"with_expression"})

    _target_dialects = ("bigquery",)

    @staticmethod
    def _final_variable_name(context: RuleContext) -> Optional[str]:
        """Return the name the final item binds to, if it is a variable.

        Returns ``None`` when the ``WITH`` expression ends with an expression
        rather than with one of the variables assigned inside it.
        """
        bracketed = context.segment.get_child("bracketed")
        if bracketed is None:
            return None
        children = [
            seg
            for seg in bracketed.segments
            if seg.is_code and not seg.is_type("start_bracket", "end_bracket")
        ]
        variables = set()
        for idx, seg in enumerate(children[:-1]):
            following = children[idx + 1]
            if (
                seg.is_type("naked_identifier", "quoted_identifier")
                and following.is_type("keyword")
                and following.raw_upper == "AS"
            ):
                variables.add(seg.raw.strip("`").lower())
        # The final item is the only item after the last comma that is not
        # an identifier followed by AS: it is the last code child.
        final = children[-1]
        if not final.is_type("expression"):
            return None
        final_children = [seg for seg in final.segments if seg.is_code]
        if len(final_children) != 1 or not final_children[0].is_type(
            "column_reference"
        ):
            return None
        ref_parts = [seg for seg in final_children[0].segments if seg.is_code]
        if len(ref_parts) != 1:
            return None
        name = ref_parts[0].raw.strip("`").lower()
        return name if name in variables else None

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        self.use_final_variable: str | bool

        if context.dialect.name not in self._target_dialects:
            return None

        final_variable = self._final_variable_name(context)
        uses_final_variable = final_variable is not None
        policy = self.use_final_variable

        if policy == "consistent":
            memory = context.memory
            if "use_final_variable" not in memory:
                memory["use_final_variable"] = uses_final_variable
                return LintResult(memory=memory)
            expected = memory["use_final_variable"]
            if uses_final_variable == expected:
                return LintResult(memory=memory)
            description = (
                "BigQuery WITH expression must "
                f"{'end with' if expected else 'not end with'} a final variable."
            )
            return LintResult(
                anchor=context.segment, description=description, memory=memory
            )

        if uses_final_variable != bool(policy):
            description = (
                "BigQuery WITH expression must "
                f"{'end with' if policy else 'not end with'} a final variable."
            )
            return LintResult(anchor=context.segment, description=description)

        return None
