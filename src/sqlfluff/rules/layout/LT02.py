"""Implementation of Rule LT02."""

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

    _HAS_RUST_REINDENT = hasattr(sqlfluffrs, "reflow_reindent")
    _HAS_RUST_RULE_SPEC = hasattr(sqlfluffrs, "RsRuleSpec")
    _ORIG_REFLOW_REINDENT = getattr(sqlfluffrs, "reflow_reindent", None)
except ImportError:  # pragma: no cover
    _HAS_RUST_REINDENT = False
    _HAS_RUST_RULE_SPEC = False
    _ORIG_REFLOW_REINDENT = None


class Rule_LT02(BaseRule):
    """Incorrect Indentation.

    **Anti-pattern**

    The ``•`` character represents a space and the ``→`` character represents a tab.
    In this example, the third line contains five spaces instead of four and
    the second line contains two spaces and one tab.

    .. code-block:: sql
       :force:

        SELECT
        ••→a,
        •••••b
        FROM foo


    **Best practice**

    Change the indentation to use a multiple of four spaces. This example also
    assumes that the ``indent_unit`` config value is set to ``space``. If it
    had instead been set to ``tab``, then the indents would be tabs instead.

    .. code-block:: sql
       :force:

        SELECT
        ••••a,
        ••••b
        FROM foo

    """

    name = "layout.indent"
    # NOTE: We're combining three legacy rules here into one.
    aliases = ("L002", "L003", "L004")
    groups = ("all", "core", "layout")
    crawl_behaviour = RootOnlyCrawler()
    is_fix_compatible = True
    targets_templated = True
    template_safe_fixes = True
    _adjust_anchors = True

    def _is_rust_batch_unpatched(self) -> bool:
        return (
            _HAS_RUST_RULE_SPEC
            and sqlfluffrs.reflow_reindent is _ORIG_REFLOW_REINDENT
            and type(self)._eval_rust_arena is _ORIG_LT02_EVAL_ARENA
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
        if self.name != "layout.indent":
            return None  # pragma: no cover
        rs_reflow_cfg = ReflowConfig.from_fluff_config(config).get_rust_config()
        return sqlfluffrs.RsRuleSpec.lt02(rs_reflow_cfg)

    def _eval_rust_arena(
        self,
        rs_tree: Any,
        dialect: Any,
        config: FluffConfig,
    ) -> Optional[list[ArenaRuleResult]]:
        """Run indentation checks directly on an unmaterialized arena."""
        if not _HAS_RUST_REINDENT:
            return None  # pragma: no cover
        return eval_rust_reflow_raw(rs_tree, config, sqlfluffrs.reflow_reindent)

    def _eval_rust(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Run indentation checks on the arena, falling back for unsupported cases."""
        if not _HAS_RUST_REINDENT:
            return None  # pragma: no cover
        return eval_rust_reflow(context, sqlfluffrs.reflow_reindent)

    def _eval(self, context: RuleContext) -> list[LintResult]:
        """Indentation not consistent with previous lines.

        To set the default tab size, set the `tab_space_size` value
        in the appropriate configuration. To correct indents to tabs
        use the `indent_unit` value set to `tab`.

        """
        return (
            ReflowSequence.from_root(context.segment, context.config)
            .reindent()
            .get_results()
        )


_ORIG_LT02_EVAL_ARENA = Rule_LT02._eval_rust_arena
