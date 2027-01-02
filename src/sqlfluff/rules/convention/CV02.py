"""Implementation of Rule CV02."""

from typing import TYPE_CHECKING, Optional

from sqlfluff.core.parser import WordSegment
from sqlfluff.core.parser.rust_parser import ArenaNewLeafMeta
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.base import ArenaRuleResult
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.config import FluffConfig
    from sqlfluff.core.dialects import Dialect
    from sqlfluffrs import RsTree

try:
    import sqlfluffrs

    _HAS_RUST_CV02 = hasattr(sqlfluffrs, "cv02_violations")
    _HAS_RUST_RULE_SPEC = hasattr(sqlfluffrs, "RsRuleSpec")
    _ORIG_CV02_VIOLATIONS = getattr(sqlfluffrs, "cv02_violations", None)
except ImportError:  # pragma: no cover
    _HAS_RUST_CV02 = False
    _HAS_RUST_RULE_SPEC = False
    _ORIG_CV02_VIOLATIONS = None

_CV02_COALESCE_LEAF_META = ArenaNewLeafMeta.from_raw_segment(
    WordSegment(raw="COALESCE", type="function_name_identifier")
)


class Rule_CV02(BaseRule):
    """Use ``COALESCE`` instead of ``IFNULL`` or ``NVL``.

    **Anti-pattern**

    ``IFNULL`` or ``NVL`` are used to fill ``NULL`` values.

    .. code-block:: sql

        SELECT ifnull(foo, 0) AS bar
        FROM baz;

        SELECT nvl(foo, 0) AS bar
        FROM baz;

    **Best practice**

    Use ``COALESCE`` instead.
    ``COALESCE`` is universally supported,
    whereas Redshift doesn't support ``IFNULL``
    and BigQuery doesn't support ``NVL``.
    Additionally, ``COALESCE`` is more flexible
    and accepts an arbitrary number of arguments.

    .. code-block:: sql

        SELECT coalesce(foo, 0) AS bar
        FROM baz;

    """

    name = "convention.coalesce"
    aliases = ("L060",)
    groups = ("all", "convention")
    # Only a call can be the builtin. Elsewhere, like in
    # `CREATE FUNCTION ifnull(...)` or `DROP FUNCTION nvl(...)`, the name is a user
    # defined function, and replacing it would name another function.
    crawl_behaviour = SegmentSeekerCrawler({"function"})
    is_fix_compatible = True

    def _is_rust_batch_unpatched(self) -> bool:
        return (
            _HAS_RUST_RULE_SPEC
            and sqlfluffrs.cv02_violations is _ORIG_CV02_VIOLATIONS
            and type(self)._eval_rust_arena is _ORIG_CV02_EVAL_ARENA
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
        if self.name != "convention.coalesce":
            return None  # pragma: no cover
        return sqlfluffrs.RsRuleSpec.cv02()

    def _eval_rust_arena(
        self,
        rs_tree: "RsTree",
        dialect: "Dialect",
        config: "FluffConfig",
    ) -> Optional[list[ArenaRuleResult]]:
        """Rust-native CV02 detection directly on an unmaterialized ``RsTree``."""
        if not _HAS_RUST_CV02:
            return None  # pragma: no cover
        found = sqlfluffrs.cv02_violations(rs_tree)
        if found is None:
            return None
        if not found:
            return []
        raws = rs_tree.leaf_raws_at(found)
        if raws is None:
            return None  # pragma: no cover
        return [
            (
                leaf_idx,
                f"Use 'COALESCE' instead of '{raw.upper()}'.",
                [("replace", leaf_idx, [("new_leaf", _CV02_COALESCE_LEAF_META)])],
                False,
            )
            for leaf_idx, raw in zip(found, raws)
        ]

    def _eval_rust(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Rust-native CV02 detection over the arena.

        Runs detection in Rust (``sqlfluffrs.cv02_violations`` over
        ``root._rs_tree``) and maps each returned leaf index back to its
        Python ``raw_segments`` entry to emit the standard ``LintFix``.
        Returns ``None`` (Python fallback) when the Rust extension/arena is
        unavailable or if Rust declines a non-leaf identifier.
        """
        if not _HAS_RUST_CV02:
            return None  # pragma: no cover
        rs_tree = getattr(context.segment, "_rs_tree", None)
        if rs_tree is None:
            return None  # pragma: no cover
        found = sqlfluffrs.cv02_violations(rs_tree)
        if found is None:
            return None  # pragma: no cover
        if not found:
            return []
        raws = context.segment.raw_segments
        results: list[LintResult] = []
        for leaf_idx in found:
            identifier = raws[leaf_idx]
            fix = LintFix.replace(
                identifier,
                [
                    WordSegment(
                        raw="COALESCE",
                        type="function_name_identifier",
                    )
                ],
            )
            results.append(
                LintResult(
                    anchor=identifier,
                    fixes=[fix],
                    description=(
                        f"Use 'COALESCE' instead of '{identifier.raw_upper}'."
                    ),
                )
            )
        return results

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        """Use ``COALESCE`` instead of ``IFNULL`` or ``NVL``."""
        function_name = context.segment.get_child("function_name")
        # A qualified function_name (i.e. with more than one part) is a user
        # defined function that merely shares the name, not the builtin.
        if not function_name or len(function_name.segments) != 1:
            return None
        identifier = function_name.segments[0]

        # Only care if the function is ``IFNULL`` or ``NVL``.
        if not identifier.is_type(
            "function_name_identifier"
        ) or identifier.raw_upper not in {"IFNULL", "NVL"}:
            return None

        # Create fix to replace ``IFNULL`` or ``NVL`` with ``COALESCE``.
        fix = LintFix.replace(
            identifier,
            [
                WordSegment(
                    raw="COALESCE",
                    type="function_name_identifier",
                )
            ],
        )

        return LintResult(
            anchor=identifier,
            fixes=[fix],
            description=f"Use 'COALESCE' instead of '{identifier.raw_upper}'.",
        )


_ORIG_CV02_EVAL_ARENA = Rule_CV02._eval_rust_arena
