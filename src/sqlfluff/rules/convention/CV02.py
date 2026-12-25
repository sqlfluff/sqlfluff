"""Implementation of Rule CV02."""

from typing import Any, Optional

from sqlfluff.core.config import FluffConfig
from sqlfluff.core.parser import WordSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler

try:
    import sqlfluffrs

    _HAS_RUST_CV02 = hasattr(sqlfluffrs, "cv02_violations")
except ImportError:  # pragma: no cover
    _HAS_RUST_CV02 = False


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

    def _eval_rust_unmaterialized(
        self,
        rs_tree: Any,
        dialect: Any,
        config: FluffConfig,
    ) -> Optional[bool]:
        """Fast clean-file check on an unmaterialized arena."""
        if not _HAS_RUST_CV02:
            return None  # pragma: no cover
        found = sqlfluffrs.cv02_violations(rs_tree)
        if found is not None and not found:
            return True
        return None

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
