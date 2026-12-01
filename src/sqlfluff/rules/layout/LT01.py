"""Implementation of Rule LT01."""

from typing import Optional

from sqlfluff.core.parser import WhitespaceSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import RootOnlyCrawler
from sqlfluff.utils.reflow.config import ReflowConfig
from sqlfluff.utils.reflow.sequence import ReflowSequence

try:
    import sqlfluffrs

    _HAS_RUST_RESPACE = hasattr(sqlfluffrs, "reflow_respace")
except ImportError:  # pragma: no cover
    _HAS_RUST_RESPACE = False


class Rule_LT01(BaseRule):
    """Inappropriate Spacing.

    This rule checks for an enforces the spacing as configured in
    :ref:`layoutconfig`. This includes excessive whitespace,
    trailing whitespace at the end of a line and also the wrong
    spacing between elements on the line. Because of this wide reach
    you may find that you wish to add specific configuration in your
    project to tweak how specific elements are treated. Rather than
    configuration on this specific rule, use the `sqlfluff.layout`
    section of your configuration file to customise how this rule
    operates.

    The ``•`` character represents a space in the examples below.

    **Anti-pattern**

    .. code-block:: sql
        :force:

        SELECT
            a,        b(c) as d••
        FROM foo••••
        JOIN bar USING(a)

    **Best practice**

    * Unless an indent or preceding a comment, whitespace should
      be a single space.

    * There should also be no trailing whitespace at the ends of lines.

    * There should be a space after :code:`USING` so that it's not confused
      for a function.

    .. code-block:: sql

        SELECT
            a, b(c) as d
        FROM foo
        JOIN bar USING (a)
    """

    name = "layout.spacing"
    # NOTE: This rule combines the following legacy rules:
    # - L001: Trailing Whitespace
    # - L005 & L008: Space around commas
    # - L006: Space around operators
    # - L023: Space after AS in WITH clause
    # - L024: Space immediately after USING
    # - L039: Unnecessary Whitespace
    # - L048: Spacing around quoted literals
    # - L071: Spacing around brackets
    aliases = ("L001", "L005", "L006", "L008", "L023", "L024", "L039", "L048", "L071")
    groups = ("all", "core", "layout")
    crawl_behaviour = RootOnlyCrawler()
    is_fix_compatible = True

    def _eval_rust(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Run spacing checks on the arena, falling back for unsupported cases."""
        if not _HAS_RUST_RESPACE:
            return None  # pragma: no cover
        rs_tree = getattr(context.segment, "_rs_tree", None)
        if rs_tree is None:
            return None  # pragma: no cover
        reflow_config = ReflowConfig.from_fluff_config(context.config)
        found = sqlfluffrs.reflow_respace(
            rs_tree,
            reflow_config.get_rust_config(),
            str(reflow_config.indent_unit),
            int(reflow_config.tab_space_size),
        )
        if found is None:
            return None
        raws = context.segment.raw_segments
        results = []
        for anchor_idx, description, kind, fix_idx, edit in found:
            target = raws[fix_idx]
            if kind == "delete":
                fix = LintFix.delete(target)
            elif kind == "replace":
                fix = LintFix.replace(target, [target.edit(edit)])
            elif kind == "create_before":  # pragma: no cover
                # This doesn't currently get triggered in LT01, may need to revisit.
                fix = LintFix.create_before(target, [WhitespaceSegment(edit)])
            elif kind == "create_after":
                fix = LintFix.create_after(target, [WhitespaceSegment(edit)])
            else:
                raise ValueError(
                    f"Unknown Rust respace fix kind: {kind}"
                )  # pragma: no cover
            results.append(LintResult(raws[anchor_idx], [fix], description=description))
        return results

    def _eval(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Unnecessary whitespace."""
        sequence = ReflowSequence.from_root(context.segment, config=context.config)
        return sequence.respace().get_results()
