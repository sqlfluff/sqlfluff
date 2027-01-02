"""Implementation of Rule AM07."""

from typing import Optional

from sqlfluff.core.parser import BaseSegment
from sqlfluff.core.rules import BaseRule, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.utils.analysis.query import Query, Selectable, WildcardInfo


class Rule_AM07(BaseRule):
    """Queries within set query produce different numbers of columns.

    **Anti-pattern**

    When writing set expressions, all queries must return the same number of columns.

    .. code-block:: sql

        WITH cte AS (
            SELECT
                a,
                b
            FROM foo
        )
        SELECT * FROM cte
        UNION
        SELECT
            c,
            d,
            e
         FROM t

    **Best practice**

    Always specify columns when writing set queries
    and ensure that they all select same number of columns

    .. code-block:: sql

        WITH cte AS (
            SELECT a, b FROM foo
        )
        SELECT
            a,
            b
        FROM cte
        UNION
        SELECT
            c,
            d
        FROM t

    Set ``check_union_all_aliases = true`` to also report branches of
    positional ``UNION ALL`` with different aliases in the same column
    positions. This opt-in check only compares directly written SELECT
    branches with the same number of columns, each with an unambiguous
    alias. It does not infer wildcard columns, check name-based set
    operators, or reorder columns.

    """

    name = "ambiguous.set_columns"
    aliases = ("L068",)
    groups: tuple[str, ...] = ("all", "ambiguous")
    crawl_behaviour = SegmentSeekerCrawler({"set_expression"})
    config_keywords = ["check_union_all_aliases"]
    check_union_all_aliases: bool

    @staticmethod
    def __count_excluded_columns(wildcard: WildcardInfo) -> Optional[int]:
        """Count the columns a wildcard drops, e.g. ``* EXCEPT (a, b)``.

        Returns ``None`` if the number of dropped columns can't be known.
        """
        excluded: set[str] = set()
        for clause in wildcard.segment.recursive_crawl(
            "select_except_clause", "select_exclude_clause", "wildcard_exclude"
        ):
            # The names are either bracketed or listed directly in the clause.
            names = clause.get_child("bracketed") or clause
            for name in names.get_children("column_reference", "identifier"):
                excluded.add(name.raw_normalized().upper())
        # The same name may be dropped from more than one of the tables.
        if excluded and len(wildcard.tables) > 1:
            return None
        return len(excluded)

    def __resolve_wild_query(
        self,
        query: Query,
    ) -> tuple[int, bool]:
        """Attempt to resolve a full query which may contain wildcards.

        NOTE: This requires a ``Query`` as input rather than just a
        ``Selectable`` and will delegate to ``__resolve_selectable``
        once any Selectables have been identified.

        This method is *not* called on the initial set expression as
        that is evaluated as a series of Selectables. This method is
        only called on any subqueries (which may themselves be SELECT,
        WITH or set expressions) found during the resolution of any
        wildcards.
        """
        self.logger.debug("Resolving query of type %s", query.query_type)
        for s in query.selectables:
            self.logger.debug("   ...with selectable %r", s.selectable.raw)

        # A set of only VALUES clauses or TABLE statements has no selectables,
        # so we can't count its columns.
        if not query.selectables:
            return 0, False

        # if one of the source queries for a query within the set is a
        # set expression, just use the first query. If that first query isn't
        # reflective of the others, that will be caught when that segment
        # is processed. We'll know if we're in a set based on whether there
        # is more than one selectable. i.e. Just take the first selectable.
        return self.__resolve_selectable(query.selectables[0], query)

    def __resolve_selectable_wildcard(
        self, wildcard: WildcardInfo, selectable: Selectable, root_query: Query
    ) -> tuple[int, bool]:
        """Attempt to resolve a single wildcard (*) within a Selectable.

        NOTE: This means resolving the number of columns implied by
        a single *. This method would be run multiple times if there
        are multiple wildcards in a single selectable.
        """
        resolved = True
        # If there is no table specified, it is likely a subquery.
        # Handle that first.
        if not wildcard.tables:
            # Crawl the Query looking for the subquery, probably in the FROM.
            for o in root_query.crawl_sources(selectable.selectable):
                if isinstance(o, Query):
                    return self.__resolve_wild_query(o)
            # We should find one. This is not an expected path to be in.
            return 0, False  # pragma: no cover

        # There might be multiple tables referenced in some wildcard cases.
        num_cols = 0
        for wildcard_table in wildcard.tables:
            cte_name = wildcard_table
            # Get the AliasInfo for the table referenced in the wildcard
            # expression.
            alias_info = selectable.find_alias(wildcard_table)
            # attempt to resolve alias or table name to a cte
            if alias_info:
                # Crawl inside the FROM expression looking for something to
                # resolve to.
                select_info_target = next(
                    root_query.crawl_sources(alias_info.from_expression_element)
                )

                if isinstance(select_info_target, str):
                    cte_name = select_info_target
                else:
                    _cols, _resolved = self.__resolve_wild_query(select_info_target)
                    num_cols += _cols
                    resolved = resolved and _resolved
                    continue

            # Locate the owner query holding the CTE in its scope so we can
            # restore it after resolution, ensuring repeated references to the same
            # CTE across multiple selectables in a set expression resolve properly.
            owner: Optional[Query] = root_query
            while owner and cte_name.upper() not in owner.ctes:
                owner = owner.parent

            cte = root_query.lookup_cte(cte_name)
            if cte:
                try:
                    _cols, _resolved = self.__resolve_wild_query(cte)
                    num_cols += _cols
                    resolved = resolved and _resolved
                finally:
                    if owner is not None:
                        owner.ctes[cte_name.upper()] = cte
                    else:  # pragma: no cover
                        root_query.ctes[cte_name.upper()] = cte
            else:
                # Unable to resolve
                resolved = False
        return num_cols, resolved

    def __resolve_selectable(
        self, selectable: Selectable, root_query: Query
    ) -> tuple[int, bool]:
        """Resolve the number of columns in a single Selectable.

        The selectable may or may not have wildcard (*) expressions.
        If it does, we attempt to resolve them.
        """
        self.logger.debug("Resolving selectable: %r", selectable.selectable.raw)
        # Handle cases where select_info is None (e.g., DuckDB FROM-first syntax)
        # When SELECT is omitted, it's treated as an implicit SELECT *
        if not selectable.select_info:
            self.logger.debug(
                "No select_info (e.g., implicit SELECT *): %r",
                selectable.selectable.raw,
            )
            # Cannot resolve implicit wildcards, return unresolved
            return 0, False
        wildcard_info = selectable.get_wildcard_info()
        # Start with the number of non-wild columns.
        num_cols = len(selectable.select_info.select_targets) - len(wildcard_info)

        # If there's no wildcard, just count the columns and move on.
        if not wildcard_info:
            # if there is no wildcard in the query use the count of select targets
            self.logger.debug("Resolved N=%s: %r", num_cols, selectable.selectable.raw)
            return num_cols, True

        resolved = True
        # If the set query contains on or more wildcards, attempt to resolve it to a
        # list of select targets that can be counted.
        for wildcard in wildcard_info:
            _cols, _resolved = self.__resolve_selectable_wildcard(
                wildcard, selectable, root_query
            )
            excluded = self.__count_excluded_columns(wildcard)
            resolved = resolved and _resolved and excluded is not None
            # Add on the number of columns which the wildcard resolves to,
            # less any which it explicitly drops.
            num_cols += _cols - (excluded or 0)

        self.logger.debug(
            "%s N=%s: %r",
            "Resolved" if resolved else "Unresolved",
            num_cols,
            selectable.selectable.raw,
        )
        return num_cols, resolved

    def _get_select_target_counts(self, query: Query) -> tuple[set[int], bool]:
        """Given a set expression, get the number of select targets in each query.

        We keep track of the number of columns in each selectable using a
        ``set``. Ideally at the end there is only one item in the set,
        showing that all selectables have the same size. Importantly we
        can't guarantee that we can always resolve any wildcards (*), so
        we also return a flag to indicate whether any present have been
        fully resolved.
        """
        select_target_counts = set()
        resolved_wildcard = True

        for selectable in query.selectables:
            cnt, res = self.__resolve_selectable(selectable, query)
            if not res:
                resolved_wildcard = False
            select_target_counts.add(cnt)

        return select_target_counts, resolved_wildcard

    @staticmethod
    def _check_positional_union_aliases(context: RuleContext) -> Optional[LintResult]:
        """Compare explicit column aliases in positional UNION ALL queries."""
        operators = context.segment.get_children("set_operator")
        branches = context.segment.get_children("select_statement")
        if not operators or len(branches) != len(operators) + 1:
            return None
        if any(
            tuple(part.raw_upper for part in operator.segments if part.is_code)
            != ("UNION", "ALL")
            for operator in operators
        ):
            return None

        def alias_key(identifier: BaseSegment) -> str:
            name = identifier.raw_normalized()
            # MySQL preserves identifier case, but column aliases ignore it.
            if context.dialect.name in ("mysql", "mariadb"):
                return name.upper()
            return name

        aliases_by_branch = []
        for branch in branches:
            clause = branch.get_child("select_clause")
            if clause is None:
                return None
            # BigQuery's SELECT AS VALUE discards the column alias.
            modifier = clause.get_child("select_clause_modifier")
            if (
                context.dialect.name == "bigquery"
                and modifier
                and any(
                    kw.raw_upper == "VALUE" for kw in modifier.get_children("keyword")
                )
            ):
                return None
            aliases = []
            for target in clause.get_children("select_clause_element"):
                if target.get_child("wildcard_expression"):
                    return None
                alias = target.get_child("alias_expression")
                if alias is None:
                    return None
                identifier = alias.get_child("identifier")
                if identifier is None:
                    return None
                aliases.append(identifier)
            if not aliases or len({alias_key(a) for a in aliases}) != len(aliases):
                return None
            aliases_by_branch.append(aliases)

        expected = aliases_by_branch[0]
        for aliases in aliases_by_branch[1:]:
            if len(aliases) != len(expected):
                return None
        for branch_number, aliases in enumerate(aliases_by_branch[1:], start=2):
            for position, (left, right) in enumerate(zip(expected, aliases), start=1):
                if alias_key(left) != alias_key(right):
                    return LintResult(
                        anchor=right,
                        description=(
                            f"UNION ALL branch {branch_number}, column {position} "
                            f"has alias {right.raw!r}; first branch uses {left.raw!r}."
                        ),
                    )
        return None

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        """All queries in set expression should return the same number of columns."""
        assert context.segment.is_type("set_expression")
        root = context.segment

        # Is the parent of the set expression a WITH expression?
        # NOTE: Backward slice to work outward.
        for parent in context.parent_stack[::-1]:
            if parent.is_type("with_compound_statement"):
                # If it is, work from there instead.
                root = parent
                break

        query: Query = Query.from_segment(root, dialect=context.dialect)
        set_segment_select_sizes, resolve_wildcard = self._get_select_target_counts(
            query
        )
        self.logger.info(
            "Resolved select sizes (resolved wildcard: %s) : %s",
            resolve_wildcard,
            set_segment_select_sizes,
        )
        # if queries had different select target counts
        # and all wildcards have been resolved; fail
        if len(set_segment_select_sizes) > 1 and resolve_wildcard:
            return LintResult(anchor=context.segment)

        if self.check_union_all_aliases:
            return self._check_positional_union_aliases(context)
        return LintResult()
