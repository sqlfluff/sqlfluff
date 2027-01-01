"""Implementation of Rule CP03."""

from typing import TYPE_CHECKING, Optional

from sqlfluff.core.parser.segments.base import BaseSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

try:
    import sqlfluffrs

    _HAS_SQLFLUFFRS = True
    _HAS_RUST_RULE_SPEC = hasattr(sqlfluffrs, "RsRuleSpec")
    _ORIG_CP03_VIOLATIONS = getattr(sqlfluffrs, "cp03_violations", None)
except ImportError:  # pragma: no cover
    _HAS_SQLFLUFFRS = False
    _HAS_RUST_RULE_SPEC = False
    _ORIG_CP03_VIOLATIONS = None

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

    def _is_rust_batch_unpatched(self) -> bool:
        return (
            _HAS_RUST_RULE_SPEC
            and sqlfluffrs.cp03_violations is _ORIG_CP03_VIOLATIONS
            and type(self)._eval_rust_leaf_edits is _ORIG_CP03_EVAL_LEAF_EDITS
            and type(self)._get_or_rebuild_rust_tree
            is BaseRule._get_or_rebuild_rust_tree
        )

    def _rust_rule_spec(
        self,
        dialect: "Dialect",
        config: "FluffConfig",
    ) -> Optional[object]:
        if not self._is_rust_batch_unpatched():
            return None
        if self.name != "capitalisation.functions":
            return None  # pragma: no cover
        if dialect.name != "clickhouse" and getattr(self, "ignore_words_regex", None):
            return None
        return sqlfluffrs.RsRuleSpec.cp03(
            str(getattr(self, "extended_capitalisation_policy")),
            dialect.name,
            self.ignore_words_list,
            bool(config.get("ignore_templated_areas")),
        )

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


_ORIG_CP03_EVAL_LEAF_EDITS = Rule_CP03._eval_rust_leaf_edits
