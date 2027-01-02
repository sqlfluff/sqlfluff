"""Implementation of Rule CP04."""

from typing import TYPE_CHECKING, Optional

from sqlfluff.core.rules import BaseRule
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

try:
    import sqlfluffrs

    _HAS_SQLFLUFFRS = True
    _HAS_RUST_RULE_SPEC = hasattr(sqlfluffrs, "RsRuleSpec")
    _ORIG_CP04_VIOLATIONS = getattr(sqlfluffrs, "cp04_violations", None)
except ImportError:  # pragma: no cover
    _HAS_SQLFLUFFRS = False
    _HAS_RUST_RULE_SPEC = False
    _ORIG_CP04_VIOLATIONS = None

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.config import FluffConfig
    from sqlfluff.core.dialects import Dialect
    from sqlfluffrs import RsTree


class Rule_CP04(Rule_CP01):
    """Inconsistent capitalisation of boolean/null literal.

    **Anti-pattern**

    In this example, ``null`` and ``false`` are in lower-case whereas ``TRUE`` is in
    upper-case.

    .. code-block:: sql

        select
            a,
            null,
            TRUE,
            false
        from foo

    **Best practice**

    Ensure all literal ``null``/``true``/``false`` literals are consistently
    upper or lower case

    .. code-block:: sql

        select
            a,
            NULL,
            TRUE,
            FALSE
        from foo

        -- Also good

        select
            a,
            null,
            true,
            false
        from foo

    """

    name = "capitalisation.literals"
    aliases = ("L040",)
    is_fix_compatible = True

    crawl_behaviour = SegmentSeekerCrawler({"null_literal", "boolean_literal"})
    _exclude_types = ()
    _exclude_parent_types = ()
    _description_elem = "Boolean/null literals"

    def _is_rust_batch_unpatched(self) -> bool:
        return (
            _HAS_RUST_RULE_SPEC
            and sqlfluffrs.cp04_violations is _ORIG_CP04_VIOLATIONS
            and type(self)._eval_rust_leaf_edits is _ORIG_CP04_EVAL_LEAF_EDITS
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
        if self.name != "capitalisation.literals":
            return None  # pragma: no cover
        if getattr(self, "ignore_words_regex", None):
            return None
        return sqlfluffrs.RsRuleSpec.cp04(
            str(getattr(self, "capitalisation_policy")),
            self.ignore_words_list,
            bool(config.get("ignore_templated_areas")),
        )

    def _eval_rust_leaf_edits(
        self,
        rs_tree: "RsTree",
        dialect: "Dialect",
        config: "FluffConfig",
    ) -> Optional[list[tuple[int, str, str]]]:
        if not _HAS_SQLFLUFFRS:
            return None  # pragma: no cover
        if self.name != "capitalisation.literals":
            return None  # pragma: no cover
        if getattr(self, "ignore_words_regex", None):
            return None
        policy = str(getattr(self, "capitalisation_policy"))
        return self._eval_rust_capitalisation_edits(
            rs_tree, config, sqlfluffrs.cp04_violations, policy
        )


_ORIG_CP04_EVAL_LEAF_EDITS = Rule_CP04._eval_rust_leaf_edits
