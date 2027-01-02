"""Implementation of Rule RF01."""

from dataclasses import dataclass, field
from typing import Optional, cast

from sqlfluff.core.dialects.base import Dialect
from sqlfluff.core.dialects.common import (
    AliasInfo,
    ObjectReferenceLevel,
    ObjectReferencePart,
    extract_possible_multipart_references,
    extract_possible_references,
    iter_raw_references,
)
from sqlfluff.core.parser import BaseSegment, RawSegment
from sqlfluff.core.parser.parsers import BaseParser
from sqlfluff.core.rules import BaseRule, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.core.rules.reference import object_ref_matches_table
from sqlfluff.dialects.dialect_ansi import ObjectReferenceSegment
from sqlfluff.utils.analysis.query import Query, Selectable

_START_TYPES = [
    "delete_statement",
    "merge_statement",
    "select_statement",
    "update_statement",
]


@dataclass
class RF01Query(Query):
    """Query with custom RF01 info."""

    aliases: list[AliasInfo] = field(default_factory=list)
    standalone_aliases: list[BaseSegment] = field(default_factory=list)
    parent_stack: tuple[BaseSegment, ...] = field(default_factory=tuple)
    is_dbt_bigquery: bool = False
    # Cached results of `Rule_RF01._get_alias_targets`, keyed by `canonical`.
    # Must be cleared whenever the aliases above change.
    alias_targets: dict[bool, tuple[list[tuple[str, ...]], set[tuple[str, ...]]]] = (
        field(default_factory=dict)
    )


class Rule_RF01(BaseRule):
    """References cannot reference objects not present in ``FROM`` clause.

    .. note::

       This rule is disabled by default for BigQuery, SOQL and SparkSQL
       due to the support of things like
       structs and lateral views which trigger false positives. It can be
       enabled with the ``force_enable = True`` flag.

       For Athena, ClickHouse, Databricks, DuckDB, Hive, Impala, Redshift and
       Trino, single-source SELECTs are exempt by default because dotted
       references may access ROW/struct fields. SELECTs with multiple sources
       are still checked, allowing field access through a visible table or
       alias. Use ``force_enable = True`` for strict checking of these
       references too.

    **Anti-pattern**

    In this example, the reference ``vee`` has not been declared.

    .. code-block:: sql

        SELECT
            vee.a
        FROM foo

    **Best practice**

    Remove the reference.

    .. code-block:: sql

        SELECT
            a
        FROM foo

    """

    name = "references.from"
    aliases = ("L026",)
    groups = ("all", "core", "references")
    config_keywords = ["force_enable"]
    # If any of the parents would have also triggered the rule, don't fire
    # because they will more accurately process any internal references.
    crawl_behaviour = SegmentSeekerCrawler(set(_START_TYPES), allow_recurse=False)

    def _eval(self, context: RuleContext) -> list[LintResult]:
        violations: list[LintResult] = []
        dml_target_table: Optional[list[tuple[str, ...]]] = None
        self.logger.debug("Trigger on: %s", context.segment)
        dml_target_table_canonical: Optional[list[tuple[str, ...]]] = None
        if not context.segment.is_type("select_statement"):
            # Extract first table reference. This will be the target
            # table in a DML statement.
            table_reference = next(
                context.segment.recursive_crawl("table_reference"), None
            )
            if table_reference:
                dml_target_table = self._table_ref_as_tuple(
                    cast(ObjectReferenceSegment, table_reference), context.dialect
                )
                dml_target_table_canonical = self._table_ref_as_tuple(
                    cast(ObjectReferenceSegment, table_reference),
                    context.dialect,
                    canonical=True,
                )

        self.logger.debug("DML Reference Table: %s", dml_target_table)
        # Verify table references in any SELECT statements found in or
        # below context.segment in the parser tree.
        query: RF01Query = RF01Query.from_segment(context.segment, context.dialect)
        query.parent_stack = context.parent_stack
        query.is_dbt_bigquery = (
            context.dialect.name == "bigquery"
            and context.config.get("templater") == "dbt"
        )
        self._analyze_table_references(
            query,
            dml_target_table,
            dml_target_table_canonical,
            context.dialect,
            violations,
        )
        return violations

    @staticmethod
    def _casefold_part(segment: RawSegment, part: str) -> str:
        """Unquote a reference part and apply the segment's own casefold.

        Dialects attach ``casefold`` to the identifier segments which the
        engine treats as case-insensitive (and omit it where case is
        significant, e.g. most quoted identifiers), so this yields the
        same canonical form as ``RawSegment.raw_normalized()``.
        """
        normalized = segment.normalize(part)
        if segment.casefold:
            normalized = segment.casefold(normalized)
        return normalized

    @staticmethod
    def _maybe_casefold_literals(
        names: list[tuple[str, ...]], query: RF01Query, canonical: bool
    ) -> list[tuple[str, ...]]:
        """In the canonical pass, fold synthesized names like naked identifiers."""
        if not canonical:
            return names
        naked = cast(BaseParser, query.dialect.ref("NakedIdentifierSegment"))
        if not naked.casefold:
            return names  # pragma: no cover
        return [tuple(naked.casefold(part) for part in name) for name in names]

    def _alias_info_as_tuples(
        self, alias_info: AliasInfo, dialect: Dialect, *, canonical: bool = False
    ) -> list[tuple[str, ...]]:
        result: list[tuple[str, ...]] = []
        if alias_info.aliased:
            if canonical and alias_info.segment:
                result.append((alias_info.segment.raw_normalized(),))
            else:
                result.append((alias_info.ref_str,))
        if alias_info.object_reference:
            result += self._table_ref_as_tuple(
                cast(ObjectReferenceSegment, alias_info.object_reference),
                dialect,
                canonical=canonical,
            )
        return result

    def _table_ref_as_tuple(
        self,
        table_reference: ObjectReferenceSegment,
        dialect: Dialect,
        *,
        canonical: bool = False,
    ) -> list[tuple[str, ...]]:
        raw_references = list(iter_raw_references(table_reference, dialect.name))
        if canonical:
            return [
                tuple(
                    self._casefold_part(ref.segments[0], ref.part)
                    for ref in raw_references
                ),
            ]
        return [
            tuple(ref.part for ref in raw_references),
            tuple(ref.segments[0].normalize(ref.part) for ref in raw_references),
        ]

    def _analyze_table_references(
        self,
        query: RF01Query,
        dml_target_table: Optional[list[tuple[str, ...]]],
        dml_target_table_canonical: Optional[list[tuple[str, ...]]],
        dialect: Dialect,
        violations: list[LintResult],
    ) -> None:
        # For each query...
        for selectable in query.selectables:
            select_info = selectable.select_info
            self.logger.debug(
                "Selectable: %s",
                selectable,
            )
            if select_info:
                # Record the available tables.
                query.aliases += select_info.table_aliases
                query.standalone_aliases += select_info.standalone_aliases
                query.alias_targets.clear()
                self.logger.debug(
                    "Aliases: %s %s",
                    [alias.ref_str for alias in select_info.table_aliases],
                    [standalone.raw for standalone in select_info.standalone_aliases],
                )

                # Try and resolve each reference to a value in query.aliases (or
                # in an ancestor query).
                for r in select_info.reference_buffer:
                    if not self._should_ignore_reference(r, selectable):
                        # This function walks up the query's parent stack if necessary.
                        violation = self._resolve_reference(
                            r, self._get_table_refs(r, dialect), dml_target_table, query
                        )
                        if violation:
                            # The reference did not resolve as written. Retry
                            # with every name in its dialect-canonical form
                            # (unquoted and casefolded), so that identifiers
                            # the dialect itself treats as equivalent, e.g.
                            # `CI` vs `ci` on ansi, still resolve. The two
                            # comparison passes stay separate: mixing folded
                            # and unfolded forms in one pool would let a
                            # quoted (case-sensitive) name match the folded
                            # form of an unquoted one.
                            violation = self._resolve_reference(
                                r,
                                self._get_table_refs(r, dialect, canonical=True),
                                dml_target_table_canonical,
                                query,
                                canonical=True,
                            )
                        if violation:
                            violations.append(violation)

        # Visit children.
        for child in query.children:
            cast(RF01Query, child).is_dbt_bigquery = query.is_dbt_bigquery
            self._analyze_table_references(
                cast(RF01Query, child),
                dml_target_table,
                dml_target_table_canonical,
                dialect,
                violations,
            )

    def _should_ignore_reference(
        self, reference: ObjectReferenceSegment, selectable: Selectable
    ) -> bool:
        if self._is_sequence_pseudocolumn(reference, selectable):
            return True
        ref_path = selectable.selectable.path_to(reference)
        # Ignore references occurring in an "INTO" clause:
        # - They are table references, not column references.
        # - They are the target table, similar to an INSERT or UPDATE
        #   statement, thus not expected to match a table in the FROM
        #   clause.
        if ref_path:
            return any(
                ps.segment.is_type(
                    "into_table_clause", "containstable_segment", "semantic_view"
                )
                for ps in ref_path
            )
        else:
            return False  # pragma: no cover

    def _is_sequence_pseudocolumn(
        self, reference: ObjectReferenceSegment, selectable: Selectable
    ) -> bool:
        """Whether reference is a dialect-specific pseudocolumn access.

        Handles two cases:
        - Oracle/Snowflake: ``sequence.NEXTVAL`` and ``sequence.CURRVAL``
          (or ``db.schema.sequence.NEXTVAL``) are sequence pseudocolumn
          access rather than table/column access.
        - Databricks/SparkSQL: ``_metadata.file_path``,
          ``_metadata.file_name``, etc. are virtual column access for
          file-based data sources.
          See: https://docs.databricks.com/en/ingestion/file-metadata-column.html
        """
        dialect_name = selectable.dialect.name

        reference_parts = list(iter_raw_references(reference, dialect_name))
        if len(reference_parts) < 2:
            return False

        # Oracle/Snowflake: last part is NEXTVAL or CURRVAL.
        if dialect_name in ("oracle", "snowflake"):
            last_part = reference_parts[-1]
            # Quoted identifiers should still be treated as ordinary references.
            return bool(last_part.segments) and (
                last_part.segments[0].is_type("naked_identifier")
                and last_part.part.upper() in {"NEXTVAL", "CURRVAL"}
            )

        # Databricks/SparkSQL: first part is _metadata.
        if dialect_name in ("databricks", "sparksql"):
            first_part = reference_parts[0]
            return bool(first_part.segments) and (
                first_part.segments[0].is_type("naked_identifier")
                and first_part.part.upper() == "_METADATA"
            )

        return False

    def _get_table_refs(
        self, ref: ObjectReferenceSegment, dialect: Dialect, *, canonical: bool = False
    ) -> list[tuple[ObjectReferencePart, tuple[str, ...]]]:
        """Given ObjectReferenceSegment, determine possible table references."""
        tbl_refs: list[tuple[ObjectReferencePart, tuple[str, ...]]] = []
        # First, handle any schema.table references.
        for sr, tr in extract_possible_multipart_references(
            ref,
            levels=[
                ObjectReferenceLevel.SCHEMA,
                ObjectReferenceLevel.TABLE,
            ],
            dialect_name=dialect.name,
        ):
            if canonical:
                tbl_refs.append(
                    (
                        tr,
                        (
                            self._casefold_part(sr.segments[0], sr.part),
                            self._casefold_part(tr.segments[0], tr.part),
                        ),
                    )
                )
                continue
            tbl_refs.append((tr, (sr.part, tr.part)))
            tbl_refs.append(
                (
                    tr,
                    (
                        sr.segments[0].normalize(sr.part),
                        tr.segments[0].normalize(tr.part),
                    ),
                )
            )
        # Maybe check for simple table references. Two cases:
        # - For most dialects, skip this if it's a schema+table reference -- the
        #   reference was specific, so we shouldn't ignore that by looking
        #   elsewhere.)
        # - Always do this in BigQuery. BigQuery table references are frequently
        #   ambiguous because BigQuery SQL supports structures, making some
        #   multi-level "." references impossible to interpret with certainty.
        #   We may need to genericize this code someday to support other
        #   dialects. If so, this check should probably align somehow with
        #   whether the dialect overrides
        #   ObjectReferenceSegment.extract_possible_references().
        if not tbl_refs or dialect.name in ["bigquery"]:
            for tr in extract_possible_references(
                ref, level=ObjectReferenceLevel.TABLE, dialect_name=dialect.name
            ):
                if canonical:
                    tbl_refs.append(
                        (tr, (self._casefold_part(tr.segments[0], tr.part),))
                    )
                    continue
                tbl_refs.append((tr, (tr.part,)))
                tbl_refs.append((tr, (tr.segments[0].normalize(tr.part),)))
        return tbl_refs

    def _get_alias_targets(
        self, query: RF01Query, *, canonical: bool = False
    ) -> tuple[list[tuple[str, ...]], set[tuple[str, ...]]]:
        """Get the names which the tables in a query can be referred to by.

        Returns the names, and the distinct names ignoring case. These are the
        same for every reference in the query, so they're only worked out once.
        Callers must not modify them.
        """
        if canonical not in query.alias_targets:
            targets: list[tuple[str, ...]] = []
            for alias in query.aliases:
                targets += self._alias_info_as_tuples(
                    alias, query.dialect, canonical=canonical
                )
            for standalone_alias in query.standalone_aliases:
                if canonical:
                    targets.append((standalone_alias.raw_normalized(),))
                else:
                    targets.append((standalone_alias.raw,))
                    targets.append((standalone_alias.raw_normalized(False),))
            distinct_targets = set(tuple(s.upper() for s in t) for t in targets)
            query.alias_targets[canonical] = (targets, distinct_targets)
        return query.alias_targets[canonical]

    def _resolve_reference(
        self,
        r: ObjectReferenceSegment,
        tbl_refs: list[tuple[ObjectReferencePart, tuple[str, ...]]],
        dml_target_table: Optional[list[tuple[str, ...]]],
        query: RF01Query,
        *,
        is_parent_lookup: bool = False,
        canonical: bool = False,
    ) -> Optional[LintResult]:
        # Does this query define the referenced table?
        possible_references = [tbl_ref[1] for tbl_ref in tbl_refs]
        targets, distinct_targets = self._get_alias_targets(query, canonical=canonical)
        supports_struct_access = query.dialect.name in (
            "athena",
            "clickhouse",
            "databricks",
            "duckdb",
            "hive",
            "impala",
            "redshift",
            "trino",
        )

        # The single-source exemption belongs to the reference's own scope,
        # not a parent visited while resolving a correlated reference.
        if self._dialect_supports_dot_access(query.dialect) and not (
            supports_struct_access and is_parent_lookup
        ):
            # BigQuery supports having multiple aliases in the FROM statement
            # SparkSQL supports directly accessing values in nested array columns
            if (
                len(distinct_targets) == 1
                # An aliased table contributes both its name and alias
                # to targets, but is still one source for ROW/struct access.
                or (
                    supports_struct_access
                    and len(query.aliases) == 1
                    and not query.standalone_aliases
                )
                or query.dialect.name in ["bigquery", "sparksql"]
            ):
                self.force_enable: bool
                if self.force_enable:
                    # Backwards compatibility.
                    # Nowadays "force_enable" is more of "strict" mode,
                    # for dialects with dot access.
                    pass
                else:
                    return None

        is_unqualified = (
            len(self._table_ref_as_tuple(r, query.dialect, canonical=canonical)[0]) == 1
        )
        if not query.is_dbt_bigquery or is_unqualified:
            # NOTE: Make a new list, because `targets` is shared between references.
            targets = targets + self._get_implicit_targets(query, canonical=canonical)
        if query.is_dbt_bigquery and is_unqualified:
            # BigQuery scripting variables are case insensitive. normalize()
            # unquotes identifiers but does not fold their case.
            possible_references += [
                ("_DBT_MAX_PARTITION",)
                for reference in possible_references
                if len(reference) == 1 and reference[0].upper() == "_DBT_MAX_PARTITION"
            ]

        if supports_struct_access and not self.force_enable:
            # ROW/struct access starts with a visible table or alias, followed by a
            # column and its fields. Do not match an alias in the field suffix.
            for reference in self._table_ref_as_tuple(
                r, query.dialect, canonical=canonical
            ):
                for end in range(1, len(reference) - 1):
                    if any(reference[:end] == target[-end:] for target in targets):
                        return None

        if not object_ref_matches_table(possible_references, targets):
            # No. Check the parent query, if there is one.
            if query.parent:
                return self._resolve_reference(
                    r,
                    tbl_refs,
                    dml_target_table,
                    cast(RF01Query, query.parent),
                    is_parent_lookup=True,
                    canonical=canonical,
                )
            # No parent query. If there's a DML statement at the root, check its
            # target table or alias.
            elif not dml_target_table or not object_ref_matches_table(
                possible_references, dml_target_table
            ):
                return LintResult(
                    # Return the first segment rather than the string
                    anchor=tbl_refs[0][0].segments[0],
                    description=f"Reference {r.raw!r} refers to table/view "
                    "not found in the FROM clause or found in ancestor "
                    "statement.",
                )

        return None

    def _get_implicit_targets(
        self, query: RF01Query, *, canonical: bool = False
    ) -> list[tuple[str, ...]]:
        # dbt supplies this scripting variable for BigQuery incremental models.
        # It is not an implicit target in other templaters or dialects.
        if query.is_dbt_bigquery:
            return [("_dbt_max_partition",), ("_DBT_MAX_PARTITION",)]

        if query.dialect.name == "sqlite":
            maybe_create_trigger: Optional[BaseSegment] = next(
                (
                    seg
                    for seg in reversed(query.parent_stack)
                    if seg.is_type("create_trigger")
                ),
                None,
            )
            if not maybe_create_trigger:
                return []
            for seg in maybe_create_trigger.segments:
                if seg.is_type("keyword") and seg.raw_upper == "INSERT":
                    return self._maybe_casefold_literals([("new",)], query, canonical)
                elif seg.is_type("keyword") and seg.raw_upper == "UPDATE":
                    return self._maybe_casefold_literals(
                        [("new",), ("old",)], query, canonical
                    )
                elif seg.is_type("keyword") and seg.raw_upper == "DELETE":
                    return self._maybe_casefold_literals([("old",)], query, canonical)
                else:
                    pass  # pragma: no cover

        if query.dialect.name == "postgres":
            for seg in reversed(query.parent_stack):
                if seg.is_type("create_policy_statement") or seg.is_type(
                    "alter_policy_statement"
                ):
                    table_reference = next(seg.recursive_crawl("table_reference"), None)
                    if table_reference:
                        return self._table_ref_as_tuple(
                            cast(ObjectReferenceSegment, table_reference),
                            query.dialect,
                            canonical=canonical,
                        )

        return []

    def _dialect_supports_dot_access(self, dialect: Dialect) -> bool:
        # Athena:
        # https://docs.aws.amazon.com/athena/latest/ug/filtering-with-dot.html
        # BigQuery:
        # https://cloud.google.com/bigquery/docs/reference/standard-sql/operators#field_access_operator
        # ClickHouse:
        # https://clickhouse.com/docs/sql-reference/data-types/newjson
        # https://clickhouse.com/docs/sql-reference/data-types/tuple
        # https://clickhouse.com/docs/sql-reference/data-types/nested-data-structures/nested
        # Databricks:
        # https://docs.databricks.com/en/sql/language-manual/functions/dotsign.html
        # DuckDB:
        # https://duckdb.org/docs/sql/data_types/struct#retrieving-from-structs
        # Impala:
        # https://impala.apache.org/docs/build/html/topics/impala_struct.html
        # Redshift:
        # https://docs.aws.amazon.com/redshift/latest/dg/query-super.html
        # Trino:
        # https://trino.io/docs/current/language/types.html#row
        # TODO: all doc links to all referenced dialects
        return dialect.name in (
            "athena",
            "bigquery",
            "clickhouse",
            "databricks",
            "duckdb",
            "hive",
            "impala",
            "redshift",
            "soql",
            "sparksql",
            "trino",
        )
