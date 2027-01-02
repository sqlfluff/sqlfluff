"""Implementation of Rule LT01."""

from typing import Any, Optional

from sqlfluff.core.config import FluffConfig
from sqlfluff.core.rules import BaseRule, LintResult, RuleContext
from sqlfluff.core.rules.base import ArenaRuleResult
from sqlfluff.core.rules.crawlers import RootOnlyCrawler
from sqlfluff.utils.reflow.config import ReflowConfig
from sqlfluff.utils.reflow.helpers import eval_rust_reflow, eval_rust_reflow_raw
from sqlfluff.utils.reflow.sequence import ReflowSequence

try:
    import sqlfluffrs

    _HAS_RUST_RESPACE = hasattr(sqlfluffrs, "reflow_respace")
    _HAS_RUST_RULE_SPEC = hasattr(sqlfluffrs, "RsRuleSpec")
    _ORIG_REFLOW_RESPACE = getattr(sqlfluffrs, "reflow_respace", None)
except ImportError:  # pragma: no cover
    _HAS_RUST_RESPACE = False
    _HAS_RUST_RULE_SPEC = False
    _ORIG_REFLOW_RESPACE = None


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

    def _is_rust_batch_unpatched(self) -> bool:
        return (
            _HAS_RUST_RULE_SPEC
            and sqlfluffrs.reflow_respace is _ORIG_REFLOW_RESPACE
            and type(self)._eval_rust_arena is _ORIG_LT01_EVAL_ARENA
            and type(self)._get_or_rebuild_rust_tree
            is BaseRule._get_or_rebuild_rust_tree
        )

    def _rust_rule_spec(
        self,
        dialect: Any,
        config: FluffConfig,
    ) -> Optional[object]:
        if not self._is_rust_batch_unpatched():
            return None
        if self.name != "layout.spacing":
            return None  # pragma: no cover
        rs_reflow_cfg = ReflowConfig.from_fluff_config(config).get_rust_config()
        return sqlfluffrs.RsRuleSpec.lt01(rs_reflow_cfg)

    def _eval_rust_arena(
        self,
        rs_tree: Any,
        dialect: Any,
        config: FluffConfig,
    ) -> Optional[list[ArenaRuleResult]]:
        """Run spacing checks directly on an unmaterialized arena."""
        if not _HAS_RUST_RESPACE:
            return None  # pragma: no cover
        return eval_rust_reflow_raw(rs_tree, config, sqlfluffrs.reflow_respace)

    def _eval_rust(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Run spacing checks on the arena, falling back for unsupported cases."""
        if not _HAS_RUST_RESPACE:
            return None  # pragma: no cover
        return eval_rust_reflow(context, sqlfluffrs.reflow_respace)

    def _eval(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Unnecessary whitespace."""
        sequence = ReflowSequence.from_root(context.segment, config=context.config)
        return sequence.respace().get_results()


_ORIG_LT01_EVAL_ARENA = Rule_LT01._eval_rust_arena
