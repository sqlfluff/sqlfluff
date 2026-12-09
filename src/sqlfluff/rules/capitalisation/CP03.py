"""Implementation of Rule CP03."""

from typing import TYPE_CHECKING, Optional

from sqlfluff.core.parser.segments.base import BaseSegment
from sqlfluff.core.rules import LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

try:
    import sqlfluffrs

    _HAS_SQLFLUFFRS = True
except ImportError:  # pragma: no cover
    _HAS_SQLFLUFFRS = False

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.config import FluffConfig
    from sqlfluff.core.dialects import Dialect
    from sqlfluffrs import RsTree


class Rule_CP03(Rule_CP01):
    """Inconsistent capitalisation of function names.

    .. note::
       This rule is disabled for ClickHouse because its function names are
       case-sensitive.

    **Anti-pattern**

    In this example, the two ``SUM`` functions don't have the same capitalisation.

    .. code-block:: sql

        SELECT
            sum(a) AS aa,
            SUM(b) AS bb
        FROM foo

    **Best practice**

    Make the case consistent.

    .. code-block:: sql

        SELECT
            sum(a) AS aa,
            sum(b) AS bb
        FROM foo

    """

    name = "capitalisation.functions"
    aliases = ("L030",)
    is_fix_compatible = True

    crawl_behaviour = SegmentSeekerCrawler(
        {"function_name_identifier", "bare_function"}
    )
    _exclude_types = ()
    _exclude_parent_types = ()

    config_keywords = [
        "extended_capitalisation_policy",
        "ignore_words",
        "ignore_words_regex",
    ]
    _description_elem = "Function names"

    def _eval(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Preserve case-sensitive ClickHouse function names."""
        if context.dialect.name == "clickhouse":
            return None
        return super()._eval(context)

    def _eval_rust(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Rust-native CP03 detection over the arena."""
        rs_tree = context.segment._rs_tree
        if rs_tree is None:
            return None  # pragma: no cover
        edits = self._eval_rust_leaf_edits(rs_tree, context.dialect, context.config)
        if edits is None:
            return None
        return self._leaf_edits_to_lint_results(context.segment, edits)

    def _eval_rust_leaf_edits(
        self,
        rs_tree: "RsTree",
        dialect: "Dialect",
        config: "FluffConfig",
    ) -> Optional[list[tuple[int, str, str]]]:
        if dialect.name == "clickhouse":
            return []
        if not _HAS_SQLFLUFFRS:
            return None  # pragma: no cover
        if self.name != "capitalisation.functions":
            return None  # pragma: no cover
        if getattr(self, "ignore_words_regex", None):
            return None
        policy = str(getattr(self, "extended_capitalisation_policy"))
        return self._eval_rust_capitalisation_edits(
            rs_tree, config, sqlfluffrs.cp03_violations, policy
        )

    def _get_fix(self, segment: BaseSegment, fixed_raw: str) -> LintFix:
        return super()._get_fix(segment, fixed_raw)
