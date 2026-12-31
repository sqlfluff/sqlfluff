"""Implementation of Rule RF06."""

from typing import TYPE_CHECKING, Optional, cast

import regex

from sqlfluff.core.parser import (
    BaseSegment,
    CodeSegment,
    IdentifierSegment,
    PyLexer,
    WhitespaceSegment,
)
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.utils.functional import FunctionalContext, sp

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.parser.parsers import RegexParser


# A character that can be part of a word, like a name, keyword or number.
_WORD_CHARACTER = regex.compile(r"[\p{L}\p{N}_$]")


class Rule_RF06(BaseRule):
    """Unnecessary quoted identifier.

    This rule will fail if the quotes used to quote an identifier are (un)necessary
    depending on the ``force_quote_identifier`` configuration. This rule applies to
    both column *references* and their *aliases*. The *default* (safe) behaviour is
    designed not to unexpectedly corrupt SQL. That means the circumstances in which
    quotes can be safely removed depends on the current dialect would resolve the
    unquoted variant of the identifier (see below for examples).

    Additionally this rule may be configured to a more aggressive setting by setting
    :code:`case_sensitive` to :code:`False`, in which case quotes will be removed
    regardless of the casing of the contained identifier. Any identifiers which contain
    special characters, spaces or keywords will still be left quoted. This setting is
    more appropriate for projects or teams where there is more control over the inputs
    and outputs of queries, and where it's more viable to institute rules such
    as enforcing that all identifiers are the default casing (and therefore meaning
    that using quotes to change the case of identifiers is unnecessary).

    .. list-table::
       :widths: 26 26 48
       :header-rows: 1

       * - Dialect group
         - ✅ Example where quotes are safe to remove.
         - ⚠️ Examples where quotes are not safe to remove.
       * - Natively :code:`UPPERCASE` dialects e.g. Snowflake, BigQuery,
           TSQL & Oracle.
         - Identifiers which, without quotes, would resolve to the default
           casing of :code:`FOO` i.e. :code:`"FOO"`.
         - Identifiers where the quotes are necessary to preserve case
           (e.g. :code:`"Foo"` or :code:`"foo"`), or where the identifier
           contains something invalid without the quotes such as keywords
           or special characters e.g. :code:`"SELECT"`, :code:`"With Space"`
           or :code:`"Special&Characters"`.
       * - Natively :code:`lowercase` dialects e.g. Athena,
           Hive & Postgres
         - Identifiers which, without quotes, would resolve to the default
           casing of :code:`foo` i.e. :code:`"foo"`.
         - Identifiers where the quotes are necessary to preserve case
           (e.g. :code:`"Foo"` or :code:`"foo"`), or where the identifier
           contains something invalid without the quotes such as keywords
           or special characters e.g. :code:`"SELECT"`, :code:`"With Space"`
           or :code:`"Special&Characters"`.
       * - Case insensitive dialects e.g. :ref:`duckdb_dialect_ref` or
           :ref:`sparksql_dialect_ref`
         - Any identifiers which are valid without quotes: e.g. :code:`"FOO"`,
           :code:`"foo"`, :code:`"Foo"`, :code:`"fOo"`, :code:`FOO` and
           :code:`foo` would all resolve to the same object.
         - Identifiers which contain something invalid without the quotes
           such as keywords or special characters e.g. :code:`"SELECT"`,
           :code:`"With Space"` or :code:`"Special&Characters"`.

    This rule is closely associated with (and constrained by the same above
    factors) as :sqlfluff:ref:`aliasing.self_alias.column` (:sqlfluff:ref:`AL09`).

    When ``prefer_quoted_identifiers = False`` (default behaviour), the quotes are
    unnecessary, except for reserved keywords and special characters in identifiers.

    **Anti-pattern**

    In this example, valid unquoted identifiers,
    that are not also reserved keywords, are needlessly quoted.

    .. code-block:: sql

        SELECT "foo" as "bar";  -- For lowercase dialects like Postgres
        SELECT "FOO" as "BAR";  -- For uppercase dialects like Snowflake

    **Best practice**

    Use unquoted identifiers where possible.

    .. code-block:: sql

        SELECT foo as bar;  -- For lowercase dialects like Postgres
        SELECT FOO as BAR;  -- For uppercase dialects like Snowflake

        -- Note that where the case of the quoted identifier requires
        -- the quotes to remain, or where the identifier cannot be
        -- unquoted because it would be invalid to do so, the quotes
        -- may remain. For example:
        SELECT
            "Case_Sensitive_Identifier" as is_allowed,
            "Identifier with spaces or speci@l characters" as this_too,
            "SELECT" as also_reserved_words
        FROM "My Table With Spaces"

    When ``prefer_quoted_identifiers = True``, the quotes are always necessary, no
    matter if the identifier is valid, a reserved keyword, or contains special
    characters.

    .. note::
       Due to different quotes being used by different dialects supported by
       `SQLFluff`, and those quotes meaning different things in different contexts,
       this mode is generally not ``sqlfluff fix`` compatible.
       SQLite is a narrow exception for ``prefer_quoted_keywords`` and supports
       autofix using ``prefer_quoted_keyword_style``.

    **Anti-pattern**

    In this example, a valid unquoted identifier, that is also not a reserved keyword,
    is required to be quoted.

    .. code-block:: sql

        SELECT 123 as foo

    **Best practice**
    Use quoted identifiers.

    .. code-block:: sql

        SELECT 123 as "foo" -- For ANSI, ...
        -- or
        SELECT 123 as `foo` -- For BigQuery, MySql, ...

    """

    name = "references.quoting"
    aliases = ("L059",)
    groups = ("all", "references")
    config_keywords = [
        "prefer_quoted_identifiers",
        "prefer_quoted_keywords",
        "prefer_quoted_keyword_style",
        "ignore_words",
        "ignore_words_regex",
        "case_sensitive",
    ]
    crawl_behaviour = SegmentSeekerCrawler({"quoted_identifier", "naked_identifier"})
    is_fix_compatible = True

    # Ignore "password_auth" type to allow quotes around passwords within
    # `CREATE USER` statements in Exasol dialect.
    # `EXECUTE AS` clauses in TSQL also require quotes.
    _ignore_types: list[str] = ["password_auth", "execute_as_clause"]

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        """Unnecessary quoted identifier."""
        # Config type hints
        self.prefer_quoted_identifiers: bool
        self.prefer_quoted_keywords: bool
        self.prefer_quoted_keyword_style: str
        self.ignore_words: str
        self.ignore_words_regex: str
        self.case_sensitive: bool

        # Ignore some segment types
        ignore_types = self._ignore_types
        # MySQL and MariaDB account names have their own quoting requirements.
        if context.dialect.name in ("mysql", "mariadb"):
            ignore_types = [*ignore_types, "role_reference"]
        if FunctionalContext(context).parent_stack.any(sp.is_type(*ignore_types)):
            return None

        identifier_is_quoted = context.segment.is_type("quoted_identifier")

        identifier_contents = context.segment.raw
        if identifier_is_quoted:
            identifier_contents = identifier_contents[1:-1]

        identifier_is_keyword = (
            identifier_contents.upper() in context.dialect.sets("reserved_keywords")
            or identifier_contents.upper()
            in context.dialect.sets("unreserved_keywords")
            or identifier_contents.upper()
            in context.dialect.sets("future_reserved_keywords")
        )

        if self.prefer_quoted_identifiers:
            context_policy = "naked_identifier"
        else:
            context_policy = "quoted_identifier"

        # Get the ignore_words_list configuration.
        ignore_words_list = self.ignore_words_list

        # Skip if in ignore list
        if ignore_words_list and identifier_contents.lower() in ignore_words_list:
            return None

        # Skip if matches ignore regex
        if self.ignore_words_regex and regex.search(
            self.ignore_words_regex, identifier_contents
        ):
            return LintResult(memory=context.memory)

        if self.prefer_quoted_keywords and identifier_is_keyword:
            preferred_identifier = self._get_preferred_quoted_identifier(
                identifier_contents
            )

            if not identifier_is_quoted:
                return LintResult(
                    context.segment,
                    fixes=(
                        [LintFix.replace(context.segment, [preferred_identifier])]
                        if context.dialect.name == "sqlite"
                        else None
                    ),
                    description=(
                        f"Missing quoted keyword identifier {identifier_contents}."
                    ),
                )

            if (
                context.dialect.name == "sqlite"
                and context.segment.raw != preferred_identifier.raw
            ):
                return LintResult(
                    context.segment,
                    fixes=[LintFix.replace(context.segment, [preferred_identifier])],
                    description=f"Wrong quoted keyword identifier style {context.segment.raw}.",
                )

            return None

        # Ignore the segments that are not of the same type as the defined policy above.
        # Also TSQL has a keyword called QUOTED_IDENTIFIER which maps to the name so
        # need to explicitly check for that.
        if not context.segment.is_type(
            context_policy
        ) or context.segment.raw.lower() in (
            "quoted_identifier",
            "naked_identifier",
        ):
            return None

        # Manage cases of identifiers must be quoted first.
        # Naked identifiers are _de facto_ making this rule fail as configuration forces
        # them to be quoted.
        # In this case, it cannot be fixed as which quote to use is dialect dependent
        if self.prefer_quoted_identifiers:
            return LintResult(
                context.segment,
                description=f"Missing quoted identifier {identifier_contents}.",
            )

        # Now we only deal with NOT forced quoted identifiers configuration
        # (meaning prefer_quoted_identifiers=False).

        # Retrieve NakedIdentifierSegment RegexParser for the dialect.
        naked_identifier_parser = cast(
            "RegexParser", context.dialect._library["NakedIdentifierSegment"]
        )
        anti_template = cast(str, naked_identifier_parser.anti_template)
        NakedIdentifierSegment = cast(
            type[CodeSegment], context.dialect.get_segment("IdentifierSegment")
        )

        # For this to be a candidate for unquoting, it must:
        # - Casefold to it's current exact case. i.e. already be in the default
        #   casing of the dialect *unless case_sensitive mode is False*.
        # - be a valid naked identifier.
        # - not be a reserved keyword.
        # NOTE: If the identifier parser has no casefold defined, we assume that
        # there is no casefolding (i.e. that the dialect is case sensitive, and
        # even when unquoted, and therefore we should never unquote).
        # EXCEPT: if we're in a totally case insensitive dialect like DuckDB.
        is_case_insensitive_dialect = context.dialect.name in ("duckdb", "sparksql")
        if (
            not is_case_insensitive_dialect
            and self.case_sensitive
            and naked_identifier_parser.casefold
            and identifier_contents
            != naked_identifier_parser.casefold(identifier_contents)
        ):
            return None
        if not regex.fullmatch(
            naked_identifier_parser.template,
            identifier_contents,
            regex.IGNORECASE,
        ):
            return None
        if regex.fullmatch(
            anti_template,
            identifier_contents,
            regex.IGNORECASE,
        ):
            return None
        # Unquoted, a name like `1e5` or `0x1F` in MySQL matches the pattern above,
        # but the lexer reads it as a number, so the reference would become a
        # literal: `SELECT 1e5` selects 100000, not the column.
        if self._lexes_as_number(identifier_contents, context):
            return None
        # Unquoted, a bare function name (e.g. "user" in PostgreSQL) is parsed as a
        # call to that function rather than as a reference to the identifier.
        if identifier_contents.upper() in {
            name.upper() for name in context.dialect.sets("bare_functions")
        }:
            return None
        # Some keywords, like `time` in PostgreSQL, can't be the name of a type or
        # a function. Unquoted there, such a keyword is the SQL syntax for
        # something built in, or PostgreSQL can't parse it: `"char"` is a one-byte
        # type, but `char` is `character(1)`; `"coalesce"(x)` calls a function, but
        # `coalesce(x)` is the COALESCE expression; and PostgreSQL can't parse
        # `CREATE FUNCTION time()`. After a schema, as in `pg_catalog."char"`, it's
        # an ordinary name, so the quotes can go there.
        if identifier_contents.upper() in context.dialect.sets(
            "cannot_be_type_keywords"
        ) and self._is_bare_type_or_function_name(context):
            return None
        # MySQL rejects an unquoted name that starts with `$` and has another
        # `$` in it, like `$$`, and deprecates a leading `$` in any other.
        if context.dialect.name == "mysql" and identifier_contents.startswith("$"):
            return None
        # In Oracle's USING INDEX clause, bare unquoted LOCAL and GLOBAL parse as
        # the LOCAL/GLOBAL partitioned-index modifiers before IndexReferenceSegment,
        # so unquoting `"LOCAL"` or `"GLOBAL"` changes the AST and meaning.
        # Qualified names like `my_schema."LOCAL"` remain safe to unquote.
        if (
            context.dialect.name == "oracle"
            and identifier_contents.upper() in ("LOCAL", "GLOBAL")
            and self._is_bare_using_index_reference(context)
        ):
            return None
        # The mysql and mariadb clients end a statement at the delimiter set by
        # `DELIMITER`, even inside a name that isn't quoted. So after
        # `DELIMITER $$`, `$$` or `a$$b` would end the statement there.
        memory = context.memory if isinstance(context.memory, dict) else {}
        if "client_delimiters" not in memory:
            memory["client_delimiters"] = self._client_delimiters(context)
        if any(
            delimiter in identifier_contents
            for delimiter in memory["client_delimiters"]
        ):
            return LintResult(memory=memory)

        return LintResult(
            context.segment,
            fixes=[
                LintFix.replace(
                    context.segment,
                    self._kept_apart(
                        NakedIdentifierSegment(
                            raw=identifier_contents,
                            **naked_identifier_parser.segment_kwargs(),
                        ),
                        context,
                        naked_identifier_parser.template,
                    ),
                )
            ],
            description=f"Unnecessary quoted identifier {context.segment.raw}.",
            memory=memory,
        )

    @staticmethod
    def _client_delimiters(context: RuleContext) -> frozenset[str]:
        """The delimiters that `DELIMITER` sets anywhere in the file.

        Any of them, not just the one in use at the name, which keeps it simple.
        A name containing a delimiter set elsewhere is rare, and keeping its
        quotes is harmless. The delimiter is the argument's value, as the client
        reads it: inside the quotes, or with backslash escapes removed (a value
        left with a backslash in it is rejected, so isn't a
        `delimiter_argument`). The client cuts it to `max_delimiter_bytes`.
        """
        rules = context.dialect.client_commands
        if rules is None or not context.parent_stack:
            return frozenset()
        delimiters = set()
        for segment in context.parent_stack[0].recursive_crawl(
            "client_delimiter_symbol", "delimiter_argument"
        ):
            raw = segment.raw
            if segment.is_type("delimiter_argument"):
                if raw[:1] in ("'", '"', "`"):
                    # `\d '$$'` sets `$$`, but the argument is only `'$$`.
                    raw = raw[1:-1] if len(raw) > 1 and raw[-1] == raw[0] else raw[1:]
                else:
                    raw = regex.sub(r"\\(.)", r"\1", raw)
                if rules.max_delimiter_bytes is not None:
                    raw = raw.encode("utf-8")[: rules.max_delimiter_bytes].decode(
                        "utf-8", errors="ignore"
                    )
            if raw:
                delimiters.add(raw)
        return frozenset(delimiters)

    @staticmethod
    def _kept_apart(
        identifier: BaseSegment, context: RuleContext, template: str
    ) -> list[BaseSegment]:
        """The unquoted identifier, with a space where it would touch a word.

        The quotes keep a name apart from a word right next to it, so without
        them, `"t"ON` would be the one word `tON`. A character touches a word
        if it can be part of a word, or of a name in the dialect, like `#` in
        T-SQL and Oracle.
        """
        segments = [identifier]
        pos_marker = context.segment.pos_marker
        if not pos_marker:  # pragma: no cover
            return segments
        sql = pos_marker.templated_file.templated_str
        start, stop = pos_marker.templated_slice.start, pos_marker.templated_slice.stop
        raw = identifier.raw

        def joins(merged: str, character: str) -> bool:
            return bool(
                _WORD_CHARACTER.fullmatch(character)
                or regex.fullmatch(template, merged, regex.IGNORECASE)
            )

        after = sql[stop] if stop < len(sql) else ""
        if pos_marker.is_point() and context.siblings_post:
            # An earlier fix in this loop inserted the identifier (e.g. RF03's
            # qualifier before `.`), so the file doesn't show what follows it.
            after = context.siblings_post[0].raw[:1]

        if start > 0 and joins(sql[start - 1] + raw, sql[start - 1]):
            segments.insert(0, WhitespaceSegment())
        if after and joins(raw + after, after):
            segments.append(WhitespaceSegment())
        return segments

    @staticmethod
    def _lexes_as_number(raw: str, context: RuleContext) -> bool:
        """Whether the dialect's lexer reads the start of the raw string as a number."""
        lexer_matchers = context.dialect.get_lexer_matchers()
        elements = PyLexer.lex_match(raw, lexer_matchers).elements
        # Build the first segment, as its type can come from the lexer's settings.
        return any(
            element.matcher.construct_segment(
                element.raw, context.segment.get_start_point_marker()
            ).is_type("numeric_literal")
            for element in elements[:1]
        )

    @staticmethod
    def _is_bare_using_index_reference(context: RuleContext) -> bool:
        """Whether the segment is an unqualified `index_reference` in `USING INDEX`."""
        if len(context.parent_stack) < 2:
            return False
        parent = context.parent_stack[-1]
        grandparent = context.parent_stack[-2]
        if not (
            parent.is_type("index_reference")
            and grandparent.is_type("using_index_clause")
        ):
            return False
        return not any(seg.is_type("dot") for seg in parent.segments)

    @staticmethod
    def _is_bare_type_or_function_name(context: RuleContext) -> bool:
        """Whether the segment is a function name alone, or starts a type name.

        Those are where PostgreSQL can't take one of the `cannot_be_type_keywords`.
        """
        parent = context.parent_stack[-1]
        if parent.is_type("function_name"):
            # With a schema, any part can be one of these keywords, as in
            # `time.util(x)` or `util.time(x)`.
            return not any(seg.is_type("dot") for seg in parent.segments)
        if not parent.is_type("data_type"):
            return False
        # In a type name, only the first part can't be one: `"time".my_type` keeps
        # its quotes, but `pg_catalog."char"` doesn't need them.
        position = next(
            i for i, seg in enumerate(parent.segments) if seg is context.segment
        )
        before = [seg for seg in parent.segments[:position] if seg.is_code]
        return not (before and before[-1].is_type("dot"))

    def _get_preferred_quoted_identifier(self, raw: str) -> IdentifierSegment:
        """Build a quoted identifier segment for an inserted keyword-quoting fix."""
        quote_char, lexer_token = (
            ("`", "back_quote")
            if self.prefer_quoted_keyword_style == "backticks"
            else ('"', "double_quote")
        )

        return IdentifierSegment(
            raw=f"{quote_char}{raw.replace(quote_char, quote_char * 2)}{quote_char}",
            instance_types=("quoted_identifier", "identifier", lexer_token),
        )
