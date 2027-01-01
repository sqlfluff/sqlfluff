"""Implementation of Rule CV11."""

from collections.abc import Iterable
from typing import Optional

from sqlfluff.core.parser import (
    BaseSegment,
    KeywordSegment,
    NewlineSegment,
    SymbolSegment,
    WhitespaceSegment,
    WordSegment,
)
from sqlfluff.core.parser.segments.bracketed import BracketedSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.dialects.dialect_ansi import (
    FunctionContentsSegment,
    FunctionNameSegment,
    FunctionSegment,
)
from sqlfluff.utils.functional import FunctionalContext, Segments, sp

# MySQL spells this CONVERT(expr, type), the opposite way round from the
# T-SQL CONVERT(type, expr) that this rule assumes. mariadb, doris and
# starrocks all inherit the mysql dialect and so inherit the order too.
_REVERSED_CONVERT_DIALECTS = ("mysql", "mariadb", "doris", "starrocks")


class Rule_CV11(BaseRule):
    """Enforce consistent type casting style.

    .. note::
        This is only compatible with 2-arguments CONVERT as
        some dialects allow an optional 3rd argument e.g TSQL,
        which cannot be rewritten into CAST.
        This rule is disabled by default for Teradata because it supports different
        type casting apart from CONVERT and ::
        e.g DATE '2007-01-01', '9999-12-31' (DATE).
        It is also disabled for Oracle, Athena, and Trino because they do not
        support ``::`` or a type-casting ``CONVERT`` (Oracle's ``CONVERT``
        converts character sets, not types).

    .. note::
        MySQL and the dialects that inherit it (MariaDB, Doris, StarRocks) take
        ``CONVERT(expr, type)``, the opposite way round from the
        ``CONVERT(type, expr)`` in T-SQL. The rule handles this dialect-specific
        order appropriately when converting between styles.
        ``CONVERT(expr USING transcoding_name)`` is character set transcoding,
        not a type cast, and is left untouched.

    .. note::
        ClickHouse also accepts ``CAST(expr, 'type')``, where the type is an
        expression instead of a type name. ``::`` doesn't accept that, so this
        form is left untouched.

    **Anti-pattern**

    Using mixture of CONVERT, :: and CAST when ``preferred_type_casting_style``
    config is set to ``consistent`` (default).

    .. code-block:: sql

        SELECT
            CONVERT(int, 1) AS bar,
            100::int::text,
            CAST(10 AS text) AS coo
        FROM foo;

    **Best practice**

    Use consistent type casting style.

    .. code-block:: sql

        SELECT
            CAST(1 AS int) AS bar,
            CAST(CAST(100 AS int) AS text),
            CAST(10 AS text) AS coo
        FROM foo;

    """

    name = "convention.casting_style"
    aliases = ("L067",)
    groups = ("all", "convention")
    config_keywords = ["preferred_type_casting_style"]
    crawl_behaviour = SegmentSeekerCrawler({"function", "cast_expression"})
    is_fix_compatible = True

    @staticmethod
    def _get_children(segments: Segments) -> Segments:
        return segments.children(
            sp.and_(
                sp.not_(sp.is_meta()),
                sp.not_(
                    sp.is_type(
                        "start_bracket",
                        "end_bracket",
                        "whitespace",
                        "newline",
                        "casting_operator",
                        "comma",
                    )
                ),
                # Exclude keywords, except when the keyword is a literal
                # (e.g. null_literal, boolean_literal).
                sp.or_(
                    sp.not_(sp.is_type("keyword")),
                    sp.is_type("literal"),
                ),
            )
        )

    @staticmethod
    def _split_shorthand_cast(
        expression_datatype_segment: Segments,
    ) -> tuple[Segments, BaseSegment, Segments]:
        """Split a ``::`` shorthand cast into value, datatype and later casts.

        The value being cast can span more than one segment: an array subscript
        such as ``a[1]`` parses as a ``column_reference`` followed by one or
        more ``array_accessor`` children. Locate the target type by finding the
        first ``data_type`` child rather than assuming it sits at a fixed index,
        so the whole left-hand operand is kept intact. Anything after that first
        ``data_type`` is a chained cast (e.g. the ``text`` in ``1::int::text``),
        or something applied to the cast before it (see ``_after_cast()``).
        """
        for data_type_idx, seg in enumerate(expression_datatype_segment):
            if seg.is_type("data_type"):
                break
        return (
            expression_datatype_segment[:data_type_idx],
            expression_datatype_segment[data_type_idx],
            expression_datatype_segment[data_type_idx + 1 :],
        )

    @staticmethod
    def _after_cast(
        expression: list[BaseSegment], segment: BaseSegment
    ) -> list[BaseSegment]:
        """Apply what follows a cast's type to the rewritten cast.

        In ``a::timestamp AT TIME ZONE 'UTC'``, the time zone applies to the
        result of the cast, as do Snowflake's ``[0]`` and ``:field`` accessors
        after a type, so they follow the rewritten cast instead of becoming a
        type of their own. A comment is kept there too, and an inline comment
        keeps the newline that ends it, so it doesn't swallow what follows.
        """
        if segment.is_type("array_accessor", "semi_structured_expression"):
            return [*expression, segment]
        if segment.is_type("inline_comment"):
            return [*expression, WhitespaceSegment(), segment, NewlineSegment()]
        return [*expression, WhitespaceSegment(), segment]

    @staticmethod
    def _build_function(name: str, contents: list[BaseSegment]) -> FunctionSegment:
        """Construct a parse-shaped ``function`` segment.

        The nesting (``function > function_name`` and ``function >
        function_contents > bracketed``) must mirror how the same SQL would
        parse. The fix loop doesn't reparse between rule passes, so a flat
        sequence of raw tokens here would present a different shape to
        later rules in the same pass — reflow spacing (LT01) keys "touch"
        off the ``function_name``/``function_contents`` containers and would
        wrongly insert a space after the function name (which the next,
        freshly-parsed run would then remove again: a non-convergent fix).
        """
        start = SymbolSegment("(", type="start_bracket")
        end = SymbolSegment(")", type="end_bracket")
        return FunctionSegment(
            segments=(
                FunctionNameSegment(
                    segments=(WordSegment(name, type="function_name_identifier"),)
                ),
                FunctionContentsSegment(
                    segments=(
                        BracketedSegment(
                            segments=(start, *contents, end),
                            start_bracket=(start,),
                            end_bracket=(end,),
                        ),
                    )
                ),
            )
        )

    @classmethod
    def _cast_fix_list(
        cls,
        context: RuleContext,
        cast_arg_1: Iterable[BaseSegment],
        cast_arg_2: BaseSegment,
        later_types: Optional[Segments] = None,
    ) -> list[LintFix]:
        """Generate list of fixes to convert CONVERT and ShorthandCast to CAST."""
        cast_function = cls._build_function(
            "cast",
            list(cast_arg_1)
            + [
                WhitespaceSegment(),
                KeywordSegment("as"),
                WhitespaceSegment(),
                cast_arg_2,
            ],
        )

        expression: list[BaseSegment] = [cast_function]
        for _type in later_types or ():
            if not _type.is_type("data_type"):
                expression = cls._after_cast(expression, _type)
                continue
            expression = [
                cls._build_function(
                    "cast",
                    [
                        *expression,
                        WhitespaceSegment(),
                        KeywordSegment("as"),
                        WhitespaceSegment(),
                        _type,
                    ],
                )
            ]

        fixes = [
            LintFix.replace(
                context.segment,
                expression,
            )
        ]
        return fixes

    @classmethod
    def _convert_fix_list(
        cls,
        context: RuleContext,
        convert_arg_1: BaseSegment,
        convert_arg_2: Iterable[BaseSegment],
        later_types=None,
    ) -> list[LintFix]:
        """Generate list of fixes to convert CAST and ShorthandCast to CONVERT.

        Handles both T-SQL CONVERT(type, expr) and MySQL-family CONVERT(expr, type).
        """
        if context.dialect.name in _REVERSED_CONVERT_DIALECTS:
            convert_function = cls._build_function(
                "convert",
                [
                    *convert_arg_2,
                    SymbolSegment(",", type="comma"),
                    WhitespaceSegment(),
                    convert_arg_1,
                ],
            )
        else:
            convert_function = cls._build_function(
                "convert",
                [
                    convert_arg_1,
                    SymbolSegment(",", type="comma"),
                    WhitespaceSegment(),
                    *convert_arg_2,
                ],
            )

        expression: list[BaseSegment] = [convert_function]
        for _type in later_types or ():
            if not _type.is_type("data_type"):
                expression = cls._after_cast(expression, _type)
                continue
            if context.dialect.name in _REVERSED_CONVERT_DIALECTS:
                contents = [
                    *expression,
                    SymbolSegment(",", type="comma"),
                    WhitespaceSegment(),
                    _type,
                ]
            else:
                contents = [
                    _type,
                    SymbolSegment(",", type="comma"),
                    WhitespaceSegment(),
                    *expression,
                ]
            expression = [cls._build_function("convert", contents)]

        fixes = [
            LintFix.replace(
                context.segment,
                expression,
            )
        ]
        return fixes

    @staticmethod
    def _shorthand_fix_list(
        context: RuleContext, shorthand_arg_1: BaseSegment, shorthand_arg_2: BaseSegment
    ) -> list[LintFix]:
        """Generate list of fixes to convert CAST and CONVERT to ShorthandCast."""
        if len(shorthand_arg_1.raw_segments) > 1:
            edits = [
                SymbolSegment("(", type="start_bracket"),
                shorthand_arg_1,
                SymbolSegment(")", type="end_bracket"),
            ]
        else:
            edits = [shorthand_arg_1]
        edits.extend(
            [
                SymbolSegment("::", type="casting_operator"),
                shorthand_arg_2,
            ]
        )

        # A following subscript applies to the cast result. Without
        # parentheses, ``y::TEXT[1]`` is a cast to an array type where
        # ``type[n]`` is legal, and a slice such as ``[1:2]`` does not parse.
        next_code = next((seg for seg in context.siblings_post if seg.is_code), None)
        if next_code is not None and next_code.is_type("array_accessor"):
            edits = [
                SymbolSegment("(", type="start_bracket"),
                *edits,
                SymbolSegment(")", type="end_bracket"),
            ]

        fixes = [
            LintFix.replace(
                context.segment,
                edits,
            )
        ]
        return fixes

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        """Enforce consistent type casting style."""
        # Config type hints
        self.preferred_type_casting_style: str

        # Rule disabled for teradata, athena, trino, or oracle.
        # They only support one of the options
        # TODO: add additional dialects that only support a single option here.
        # TODO: add a tier list for dialects support multiples, but not all.
        if context.dialect.name in ("teradata", "athena", "trino", "oracle"):
            return None

        # If we're in a templated section, don't consider the current location.
        # (i.e. if a cast happens in a macro, the end user writing the current
        # query may not know that or have control over it, so we should just
        # skip it).
        if context.segment.pos_marker:
            if not context.segment.pos_marker.is_literal():
                return None

        functional_context = FunctionalContext(context)

        # Construct segment type casting
        if context.segment.is_type("function"):
            function_name = context.segment.get_child("function_name")
            # Functions should always have a name, that means this clause should
            # be unnecessary.
            if not function_name:  # pragma: no cover
                return None
            elif function_name.raw_upper == "CAST":
                # ClickHouse's CAST(expr, 'type') takes the type as an expression,
                # which `::` doesn't accept. Leave it alone.
                bracketed = functional_context.segment.children(
                    sp.is_type("function_contents")
                ).children(sp.is_type("bracketed"))
                if bracketed.children(sp.is_type("comma")):
                    return None
                current_type_casting_style = "cast"
            elif function_name.raw_upper == "CONVERT":
                # CONVERT(... USING transcoding_name) is character set transcoding,
                # not a type cast. Leave it alone.
                bracketed = functional_context.segment.children(
                    sp.is_type("function_contents")
                ).children(sp.is_type("bracketed"))
                if bracketed.children(sp.is_keyword("using")):
                    return None
                current_type_casting_style = "convert"
            else:
                current_type_casting_style = None
        elif context.segment.is_type("cast_expression"):
            # CV11 can only rewrite the standard `::` shorthand. Dialect-specific
            # variants such as Databricks `?::` (try_cast) and Vertica `::!`
            # (null cast) are not interchangeable with CAST/CONVERT, so rewriting
            # them would change semantics (and may even be unparsable). Only treat
            # the expression as a shorthand cast when it uses the `::` operator.
            if not context.segment.get_child("casting_operator"):
                return None
            current_type_casting_style = "shorthand"
        else:  # pragma: no cover
            current_type_casting_style = None

        # If casting style is set to consistent,
        # we use the casting style of the first segment we encounter.
        # convert_content = None
        if self.preferred_type_casting_style == "consistent":
            memory = context.memory
            prior_type_casting_style = context.memory.get("prior_type_casting_style")
            previous_skipped = context.memory.get("previous_skipped")

            # if previous_skipped then we can skip the whole fix
            # Construct fixes
            if prior_type_casting_style == "cast":
                if current_type_casting_style == "convert":
                    # Get the content of CONVERT
                    bracketed = functional_context.segment.children(
                        sp.is_type("function_contents")
                    ).children(sp.is_type("bracketed"))
                    convert_content = self._get_children(bracketed)
                    # We only care about 2-arguments convert
                    # some dialects allow an optional 3rd argument e.g TSQL
                    # which cannot be rewritten into CAST
                    if len(convert_content) < 2:
                        return None
                    if len(convert_content) > 2:
                        # set previous_skipped
                        if previous_skipped is None:
                            # Only update prior_type_casting_style
                            # if it is none, this ultimately
                            # makes sure we maintain the first
                            # casting style we encounter
                            memory["previous_skipped"] = True
                        return None

                    if context.dialect.name in _REVERSED_CONVERT_DIALECTS:
                        fixes = self._cast_fix_list(
                            context,
                            [convert_content[0]],
                            convert_content[1],
                        )
                    else:
                        fixes = self._cast_fix_list(
                            context,
                            [convert_content[1]],
                            convert_content[0],
                        )
                elif current_type_casting_style == "shorthand":
                    # Get the expression and the datatype segment
                    expression_datatype_segment = self._get_children(
                        functional_context.segment
                    )
                    # We can have multiple shorthandcast e.g 1::int::text
                    # in that case, we need to introduce nested CAST().
                    value, data_type, later_types = self._split_shorthand_cast(
                        expression_datatype_segment
                    )
                    fixes = self._cast_fix_list(
                        context,
                        value,
                        data_type,
                        later_types,
                    )

            elif prior_type_casting_style == "convert":
                bracketed = functional_context.segment.children(
                    sp.is_type("function_contents")
                ).children(sp.is_type("bracketed"))
                if current_type_casting_style == "cast":
                    cast_content = self._get_children(bracketed)
                    if len(cast_content) != 2:
                        return None

                    fixes = self._convert_fix_list(
                        context,
                        cast_content[1],
                        [cast_content[0]],
                    )
                elif current_type_casting_style == "shorthand":
                    expression_datatype_segment = self._get_children(
                        functional_context.segment
                    )
                    value, data_type, later_types = self._split_shorthand_cast(
                        expression_datatype_segment
                    )
                    fixes = self._convert_fix_list(
                        context,
                        data_type,
                        value,
                        later_types,
                    )
            elif prior_type_casting_style == "shorthand":
                bracketed = functional_context.segment.children(
                    sp.is_type("function_contents")
                ).children(sp.is_type("bracketed"))
                if current_type_casting_style == "cast":
                    # Get the content of CAST
                    cast_content = self._get_children(bracketed)
                    if len(cast_content) != 2:
                        return None

                    fixes = self._shorthand_fix_list(
                        context,
                        cast_content[0],
                        cast_content[1],
                    )
                elif current_type_casting_style == "convert":
                    convert_content = self._get_children(bracketed)
                    if len(convert_content) != 2:
                        return None

                    if context.dialect.name in _REVERSED_CONVERT_DIALECTS:
                        fixes = self._shorthand_fix_list(
                            context,
                            convert_content[0],
                            convert_content[1],
                        )
                    else:
                        fixes = self._shorthand_fix_list(
                            context,
                            convert_content[1],
                            convert_content[0],
                        )

            if (
                prior_type_casting_style
                and current_type_casting_style
                and (prior_type_casting_style != current_type_casting_style)
            ):
                return LintResult(
                    anchor=context.segment,
                    memory=context.memory,
                    fixes=fixes,
                    description=("Inconsistent type casting styles found."),
                )

            if prior_type_casting_style is None:
                # Only update prior_type_casting_style if it is none, this ultimately
                # makes sure we maintain the first casting style we encounter
                memory["prior_type_casting_style"] = current_type_casting_style
        elif (
            current_type_casting_style
            and current_type_casting_style != self.preferred_type_casting_style
        ):
            convert_content = None
            cast_content = None
            if self.preferred_type_casting_style == "cast":
                if current_type_casting_style == "convert":
                    bracketed = functional_context.segment.children(
                        sp.is_type("function_contents")
                    ).children(sp.is_type("bracketed"))
                    convert_content = self._get_children(bracketed)
                    if len(convert_content) < 2:
                        return None

                    if context.dialect.name in _REVERSED_CONVERT_DIALECTS:
                        fixes = self._cast_fix_list(
                            context,
                            [convert_content[0]],
                            convert_content[1],
                        )
                    else:
                        fixes = self._cast_fix_list(
                            context,
                            [convert_content[1]],
                            convert_content[0],
                        )
                elif current_type_casting_style == "shorthand":
                    expression_datatype_segment = self._get_children(
                        functional_context.segment
                    )
                    value, data_type, later_types = self._split_shorthand_cast(
                        expression_datatype_segment
                    )
                    fixes = self._cast_fix_list(
                        context,
                        value,
                        data_type,
                        later_types,
                    )

            elif self.preferred_type_casting_style == "convert":
                if current_type_casting_style == "cast":
                    bracketed = functional_context.segment.children(
                        sp.is_type("function_contents")
                    ).children(sp.is_type("bracketed"))
                    cast_content = self._get_children(bracketed)
                    if len(cast_content) < 2:
                        return None
                    fixes = self._convert_fix_list(
                        context,
                        cast_content[1],
                        [cast_content[0]],
                    )
                elif current_type_casting_style == "shorthand":
                    expression_datatype_segment = self._get_children(
                        functional_context.segment
                    )
                    value, data_type, later_types = self._split_shorthand_cast(
                        expression_datatype_segment
                    )
                    fixes = self._convert_fix_list(
                        context,
                        data_type,
                        value,
                        later_types,
                    )
            elif self.preferred_type_casting_style == "shorthand":
                bracketed = functional_context.segment.children(
                    sp.is_type("function_contents")
                ).children(sp.is_type("bracketed"))
                if current_type_casting_style == "cast":
                    cast_content = self._get_children(bracketed)
                    if len(cast_content) < 2:
                        return None
                    fixes = self._shorthand_fix_list(
                        context,
                        cast_content[0],
                        cast_content[1],
                    )
                elif current_type_casting_style == "convert":
                    convert_content = self._get_children(bracketed)
                    if len(convert_content) < 2:
                        return None
                    if context.dialect.name in _REVERSED_CONVERT_DIALECTS:
                        fixes = self._shorthand_fix_list(
                            context,
                            convert_content[0],
                            convert_content[1],
                        )
                    else:
                        fixes = self._shorthand_fix_list(
                            context,
                            convert_content[1],
                            convert_content[0],
                        )

            # Don't fix if there's too much content.
            if (convert_content and len(convert_content) > 2) or (
                cast_content and len(cast_content) > 2
            ):
                fixes = []

            return LintResult(
                anchor=context.segment,
                memory=context.memory,
                fixes=fixes,
                description=(
                    "Used type casting style is different from"
                    " the preferred type casting style."
                ),
            )
        return None
