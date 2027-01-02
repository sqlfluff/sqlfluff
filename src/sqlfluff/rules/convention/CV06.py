"""Implementation of Rule CV06."""

from collections.abc import Sequence
from itertools import pairwise
from typing import NamedTuple, Optional, cast

from sqlfluff.core.parser import BaseSegment, NewlineSegment, RawSegment, SymbolSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import RootOnlyCrawler
from sqlfluff.utils.functional import Segments, sp


class SegmentMoveContext(NamedTuple):
    """Context information for moving a segment."""

    anchor_segment: RawSegment
    is_one_line: bool
    before_segment: Segments
    whitespace_deletions: Segments


class Rule_CV06(BaseRule):
    """Statements must end with a semi-colon.

    **Anti-pattern**

    A statement is not immediately terminated with a semi-colon. The ``•`` represents
    space.

    .. code-block:: sql
       :force:

        SELECT
            a
        FROM foo

        ;

        SELECT
            b
        FROM bar••;

    **Best practice**

    Immediately terminate the statement with a semi-colon.

    .. code-block:: sql
       :force:

        SELECT
            a
        FROM foo;

    **Configuration example**

    To keep the semi-colon on the last line of a multi-line statement and
    require a semi-colon after the final statement, use:

    .. code-block:: ini

        [sqlfluff:rules:convention.terminator]
        multiline_newline = False
        require_final_semicolon = True

    With ``multiline_newline`` enabled, ``allow_closing_tokens`` lets the
    semi-colon share a line with closing syntax such as ``);`` or ``END;``.
    """

    name = "convention.terminator"
    aliases = ("L052",)
    groups = ("all", "convention")
    config_keywords = [
        "multiline_newline",
        "require_final_semicolon",
        "allow_closing_tokens",
    ]

    # Keywords that can follow END on a closing line, e.g. END IF;
    _end_followers = frozenset({"IF", "LOOP", "CASE", "WHILE", "REPEAT", "FOR"})
    crawl_behaviour = RootOnlyCrawler()
    is_fix_compatible = True

    @staticmethod
    def _is_segment_semicolon(segment: BaseSegment) -> bool:
        """Check if a segment is a semicolon statement terminator."""
        return segment.is_type("statement_terminator") and segment.raw == ";"

    @classmethod
    def _closing_line_code_segments(
        cls, segments: Sequence[BaseSegment]
    ) -> Optional[list[BaseSegment]]:
        """Return the code segments if they form a closing-only line."""
        if not segments:
            return None
        seen_end = False
        for segment in segments:
            if segment.is_type("end_bracket"):
                continue
            raw = segment.raw.upper()
            if segment.is_type("keyword") and raw == "END":
                seen_end = True
                continue
            if seen_end and segment.is_type("keyword") and raw in cls._end_followers:
                continue
            return None
        return list(segments)

    def _semicolon_shares_closing_line(
        self, target_segment: RawSegment, parent_segment: BaseSegment
    ) -> bool:
        """Check whether the semicolon sits on a line of closing tokens."""
        assert target_segment.pos_marker
        line_no = target_segment.pos_marker.working_line_no
        line_code: list[BaseSegment] = []
        for raw_seg in parent_segment.raw_segments:
            if raw_seg is target_segment:
                break
            if not raw_seg.pos_marker or raw_seg.pos_marker.working_line_no != line_no:
                continue
            if raw_seg.is_code and not raw_seg.is_comment:
                line_code.append(raw_seg)
        return self._closing_line_code_segments(line_code) is not None

    def _statement_ends_with_closing_line(self, statement: BaseSegment) -> bool:
        """Check whether a statement's last line is only closing tokens."""
        last_code = next(
            (seg for seg in reversed(statement.raw_segments) if seg.is_code),
            None,
        )
        if last_code is None or not last_code.pos_marker:  # pragma: no cover
            return False
        line_no = last_code.pos_marker.working_line_no
        line_code = [
            seg
            for seg in statement.raw_segments
            if seg.is_code
            and not seg.is_comment
            and seg.pos_marker
            and seg.pos_marker.working_line_no == line_no
        ]
        return self._closing_line_code_segments(line_code) is not None

    @staticmethod
    def _get_last_statement(file_segment: BaseSegment) -> Optional[BaseSegment]:
        """Get the last statement from a file segment.

        A segment that isn't a statement but holds them, like a BigQuery
        script block, stands in for one.
        """
        for seg in reversed(file_segment.segments):
            if seg.is_type("batch"):
                for subseg in reversed(seg.segments):
                    if subseg.is_type("statement"):
                        return subseg
            elif seg.is_type("statement") or (
                seg.is_code
                and not seg.is_type("unparsable")
                and next(seg.recursive_crawl("statement"), None)
            ):
                return seg
        # If no direct statement found, look recursively (e.g., T-SQL batch structure)
        statements = list(file_segment.recursive_crawl("statement"))
        return statements[-1] if statements else None

    def _has_final_non_semicolon_terminator(self, file_segment: BaseSegment) -> bool:
        """Check if a statement has a non-semicolon terminator at the end."""
        last_statement = self._get_last_statement(file_segment)

        if last_statement is not None:
            statement_terminators = list(
                last_statement.recursive_crawl("statement_terminator")
            )
            if statement_terminators:
                last_terminator = statement_terminators[-1]
                return not self._is_segment_semicolon(last_terminator)
        return False

    @staticmethod
    def _handle_preceding_inline_comments(
        before_segment: Sequence[BaseSegment], anchor_segment: BaseSegment
    ):
        """Adjust segments to not move preceding inline comments.

        We don't want to move inline comments that are on the same line
        as the preceding code segment as they could contain noqa instructions.
        """
        # See if we have a preceding inline comment on the same line as the preceding
        # segment.
        same_line_comment = next(
            (
                s
                for s in before_segment
                if s.is_comment
                and not s.is_type("block_comment")
                and s.pos_marker
                and s.pos_marker.working_line_no
                # We don't need to handle the case where raw_segments is empty
                # because it never is. It's either a segment with raw children
                # or a raw segment which returns [self] as raw_segments.
                == anchor_segment.raw_segments[-1].pos_marker.working_line_no
            ),
            None,
        )
        # If so then make that our new anchor segment and adjust
        # before_segment accordingly.
        if same_line_comment:
            anchor_segment = same_line_comment
            before_segment = before_segment[: before_segment.index(same_line_comment)]

        return before_segment, anchor_segment

    @staticmethod
    def _handle_trailing_inline_comments(
        parent_segment: BaseSegment, anchor_segment: BaseSegment
    ) -> BaseSegment:
        """Adjust anchor_segment to not move trailing inline comment.

        We don't want to move inline comments that are on the same line
        as the preceding code segment as they could contain noqa instructions.
        """
        # See if we have a trailing inline comment on the same line as the preceding
        # segment.
        for comment_segment in parent_segment.recursive_crawl("comment"):
            assert comment_segment.pos_marker
            assert anchor_segment.pos_marker
            if (
                comment_segment.pos_marker.working_line_no
                == anchor_segment.pos_marker.working_line_no
            ) and (not comment_segment.is_type("block_comment")):
                anchor_segment = comment_segment

        return anchor_segment

    @staticmethod
    def _is_one_line_statement(
        parent_segment: BaseSegment, segment: BaseSegment
    ) -> bool:
        """Check if the statement containing the provided segment is one line."""
        # Find statement segment containing the current segment.
        path = [
            ps.segment
            for ps in parent_segment.path_to(segment) or []
            if ps.segment is not parent_segment
        ]
        statement_segment = next(
            (seg for seg in path if seg.is_type("statement")), None
        )
        if statement_segment is None and path:
            # A client command, like SOURCE in MySQL or SHOW in SQL*Plus, or a
            # BigQuery script block isn't a statement, so it stands in for one.
            statement_segment = path[0]
        if statement_segment is None:  # pragma: no cover
            # If we can't find a parent statement segment then don't try anything
            # special.
            return False

        if not any(statement_segment.recursive_crawl("newline")):
            # Statement segment has no newlines therefore starts and ends on the same
            # line.
            return True

        return False

    def _get_segment_move_context(
        self, target_segment: RawSegment, parent_segment: BaseSegment, target_idx: int
    ) -> SegmentMoveContext:
        # Locate the segment to be moved (i.e. context.segment) and search back
        # over the raw segments before it to find the end of the preceding
        # statement. The target is a direct child of the parent, so we walk
        # back through its earlier siblings rather than searching every raw
        # segment of the parent for each terminator.
        before_code_buff: list[BaseSegment] = []
        first_code: Optional[BaseSegment] = None
        for sibling_idx in range(target_idx - 1, -1, -1):
            for raw_seg in reversed(parent_segment.segments[sibling_idx].raw_segments):
                if raw_seg.is_code:
                    first_code = raw_seg
                    break
                before_code_buff.append(raw_seg)
            if first_code is not None:
                break
        before_code = Segments(*before_code_buff)
        before_segment = before_code.select(sp.not_(sp.is_meta()))
        # We're selecting from the raw segments, so we know that before_code is
        # made of RawSegment elements.
        anchor_segment = (
            cast(RawSegment, before_code[-1]) if before_code else target_segment
        )
        self.logger.debug("Semicolon: first_code: %s", first_code)
        is_one_line = (
            self._is_one_line_statement(parent_segment, first_code)
            if first_code is not None
            else False
        )

        # We can tidy up any whitespace between the segment
        # and the preceding code/comment segment.
        # Don't mess with comment spacing/placement.
        whitespace_deletions = before_segment.select(loop_while=sp.is_whitespace())
        return SegmentMoveContext(
            anchor_segment, is_one_line, before_segment, whitespace_deletions
        )

    def _handle_semicolon(
        self, target_segment: RawSegment, parent_segment: BaseSegment, target_idx: int
    ) -> Optional[LintResult]:
        info = self._get_segment_move_context(
            target_segment, parent_segment, target_idx
        )
        semicolon_newline = self.multiline_newline if not info.is_one_line else False
        self.logger.debug("Semicolon Newline: %s", semicolon_newline)

        # Closing tokens such as ")" or "END" may keep the semi-colon.
        if (
            semicolon_newline
            and self.allow_closing_tokens
            and self._semicolon_shares_closing_line(target_segment, parent_segment)
        ):
            semicolon_newline = False

        # Semi-colon on same line.
        if not semicolon_newline:
            return self._handle_semicolon_same_line(
                target_segment, parent_segment, info
            )
        # Semi-colon on new line.
        else:
            return self._handle_semicolon_newline(target_segment, parent_segment, info)

    def _handle_semicolon_same_line(
        self,
        target_segment: RawSegment,
        parent_segment: BaseSegment,
        info: SegmentMoveContext,
    ) -> Optional[LintResult]:
        if not info.before_segment:
            return None

        whitespace_deletions = info.whitespace_deletions
        if info.before_segment[len(whitespace_deletions) :].first().any(
            sp.is_type("inline_comment")
        ) and (
            Segments(*parent_segment.raw_segments).select(
                sp.not_(sp.or_(sp.is_whitespace(), sp.is_meta())),
                loop_while=sp.not_(sp.is_type("newline")),
                start_seg=target_segment,
            )
            # Another semicolon after this one moves too, maybe to where this
            # one was, so it would follow the comment.
            or Segments(*parent_segment.raw_segments)
            .select(
                sp.not_(sp.or_(sp.is_whitespace(), sp.is_meta())),
                start_seg=target_segment,
            )
            .first()
            .any(sp.is_type("statement_terminator"))
        ):
            # Keep the newline ending the comment, so that what follows the old
            # semicolon on its line, code or a comment, stays out of it.
            comment_newline = whitespace_deletions.last(sp.is_type("newline"))
            whitespace_deletions = whitespace_deletions.select(
                lambda seg: seg not in comment_newline
            )

        # If preceding segments are found then delete the old
        # semi-colon and its preceding whitespace and then insert
        # the semi-colon in the correct location.
        fixes = self._create_semicolon_and_delete_whitespace(
            target_segment,
            parent_segment,
            info.anchor_segment,
            whitespace_deletions,
            [
                SymbolSegment(raw=";", type="statement_terminator"),
            ],
        )
        # With no safe place for the semicolon, report it without a fix.
        return LintResult(
            anchor=info.anchor_segment,
            fixes=fixes,
            description="Semi-colon should be immediately after the statement.",
        )

    def _handle_semicolon_newline(
        self,
        target_segment: RawSegment,
        parent_segment: BaseSegment,
        info: SegmentMoveContext,
    ) -> Optional[LintResult]:
        # Adjust before_segment and anchor_segment for preceding inline
        # comments. Inline comments can contain noqa logic so we need to add the
        # newline after the inline comment.
        before_segment, anchor_segment = self._handle_preceding_inline_comments(
            info.before_segment, info.anchor_segment
        )

        if (len(before_segment) == 1) and all(
            s.is_type("newline") for s in before_segment
        ):
            return None

        # If preceding segment is not a single newline then delete the old
        # semi-colon/preceding whitespace and then insert the
        # semi-colon in the correct location.

        # This handles an edge case in which an inline comment comes after
        # the semi-colon.
        anchor_segment = self._handle_trailing_inline_comments(
            parent_segment, anchor_segment
        )
        whitespace_deletions = info.whitespace_deletions
        preceding_comment = info.before_segment.select(
            sp.not_(sp.is_whitespace())
        ).first()
        if (
            preceding_comment
            and preceding_comment[0].is_comment
            and not preceding_comment[0].is_type("block_comment")
            and preceding_comment[0] is not anchor_segment
            and Segments(*parent_segment.raw_segments).select(
                sp.not_(sp.or_(sp.is_whitespace(), sp.is_meta())),
                loop_while=sp.not_(sp.is_type("newline")),
                start_seg=target_segment,
            )
        ):
            # Moving the semicolon before a detached line comment must not
            # join that comment to the code/comment following the old semicolon.
            # The deletion list is reversed: keep the newline nearest the comment.
            comment_newline = next(
                (s for s in reversed(whitespace_deletions) if s.is_type("newline")),
                None,
            )
            whitespace_deletions = whitespace_deletions.select(
                lambda segment: segment is not comment_newline
            )
        fixes = []
        if anchor_segment is target_segment:
            fixes.append(
                LintFix.replace(
                    anchor_segment,
                    [
                        NewlineSegment(),
                        SymbolSegment(raw=";", type="statement_terminator"),
                    ],
                )
            )
        else:
            fixes.extend(
                self._create_semicolon_and_delete_whitespace(
                    target_segment,
                    parent_segment,
                    anchor_segment,
                    whitespace_deletions,
                    [
                        NewlineSegment(),
                        SymbolSegment(raw=";", type="statement_terminator"),
                    ],
                )
            )
        return LintResult(
            anchor=anchor_segment,
            fixes=fixes,
            description=(
                "Semi-colon should be on a new line after a multi-line statement."
            ),
        )

    def _create_semicolon_and_delete_whitespace(
        self,
        target_segment: BaseSegment,
        parent_segment: BaseSegment,
        anchor_segment: BaseSegment,
        whitespace_deletions: Segments,
        create_segments: list[BaseSegment],
    ) -> list[LintFix]:
        anchor_segment = self._choose_anchor_segment(
            parent_segment, "create_after", anchor_segment, filter_meta=True
        )
        if (
            anchor_segment.is_comment
            and not anchor_segment.is_type("block_comment")
            and not create_segments[0].is_type("newline")
        ):
            # A semicolon right after a line comment would be part of the comment,
            # and would take any code after it on that line into the comment.
            return []
        lintfix_fn = LintFix.create_after
        whitespace_deletion_set = set(whitespace_deletions)
        if anchor_segment in whitespace_deletion_set:
            # Can't delete() and create_after() the same segment. Use replace()
            # instead.
            lintfix_fn = LintFix.replace
            whitespace_deletions = whitespace_deletions.select(
                lambda seg: seg is not anchor_segment
            )
        fixes = [
            lintfix_fn(
                anchor_segment,
                create_segments,
            ),
            LintFix.delete(
                target_segment,
            ),
        ]
        fixes.extend(LintFix.delete(d) for d in whitespace_deletions)
        return fixes

    def _ensure_final_semicolon(
        self, parent_segment: BaseSegment
    ) -> Optional[LintResult]:
        # Get the last statement in the file (may be nested in a batch)
        last_statement = self._get_last_statement(parent_segment)
        if not last_statement:
            return None  # File does not contain any statements

        # Find the container segment that directly contains the last statement
        # (This could be the file itself or a batch segment in T-SQL)
        statement_container = None
        for seg in parent_segment.segments:
            if seg is last_statement:
                statement_container = parent_segment
                break
            elif seg.is_code:
                # Check if this code segment contains the last statement
                statements_in_seg = list(seg.recursive_crawl("statement"))
                if last_statement in statements_in_seg:
                    # The statement is inside this code segment
                    # Now find the direct container
                    for subseg in seg.segments:
                        if subseg is last_statement:
                            statement_container = seg
                            break
                    if not statement_container:  # pragma: no cover
                        # Statement is deeper, need to search recursively
                        # This is a defensive fallback for deeply nested structures
                        statement_container = seg
                    break

        if not statement_container:  # pragma: no cover
            return None

        # Check if there's a semicolon terminator after the last statement
        # or if the last statement itself ends with a semicolon.
        semi_colon_exist_flag = bool(
            last_statement.raw_segments
        ) and self._is_segment_semicolon(last_statement.raw_segments[-1])

        found_last_statement = False
        for seg in statement_container.segments:
            if seg is last_statement:
                found_last_statement = True
            elif found_last_statement:
                # Any terminator ends the statement. In MySQL it can be the
                # client's delimiter, set with DELIMITER, or `\g`, and a
                # semicolon after either would start another statement.
                # A slash ends it too: in Oracle's SQL*Plus it runs the
                # statement, which a semicolon would run again, and in Exasol
                # it ends a script, whose body a semicolon would change.
                if seg.is_type(
                    "statement_terminator",
                    "slash_buffer_executor",
                    "function_script_terminator",
                ):
                    semi_colon_exist_flag = True
                    break
                elif seg.is_code:
                    # Other code, like GO in T-SQL, isn't a terminator.
                    break

        if semi_colon_exist_flag:
            return None  # Semicolon already exists

        # Iterate backwards over complete stack to find anchor point
        # Start from the statement container, not the parent
        anchor_segment = statement_container.segments[-1]
        trigger_segment = statement_container.segments[-1]
        is_one_line = False
        before_segment: list[BaseSegment] = []
        statement_is_child = any(
            seg is last_statement for seg in statement_container.segments
        )
        for segment in statement_container.segments[::-1]:
            anchor_segment = segment
            if segment.is_code and (
                segment is last_statement or not statement_is_child
            ):
                is_one_line = self._is_one_line_statement(
                    parent_segment, last_statement
                )
                break
            elif segment.is_code:
                # The semicolon goes before code after the statement, like GO
                # in T-SQL, which ends the batch.
                before_segment.clear()
            elif not segment.is_meta:
                before_segment.append(segment)
            trigger_segment = segment

        self.logger.debug("Trigger on: %s", trigger_segment)
        self.logger.debug("Anchoring on: %s", anchor_segment)

        semicolon_newline = self.multiline_newline if not is_one_line else False
        if (
            semicolon_newline
            and self.allow_closing_tokens
            and self._statement_ends_with_closing_line(last_statement)
        ):
            semicolon_newline = False

        if not semi_colon_exist_flag:
            # Create the final semi-colon if it does not yet exist.

            # Semi-colon on same line.
            if not semicolon_newline:
                fixes = [
                    LintFix.create_after(
                        self._choose_anchor_segment(
                            parent_segment,
                            "create_after",
                            anchor_segment,
                            filter_meta=True,
                        ),
                        [
                            SymbolSegment(raw=";", type="statement_terminator"),
                        ],
                    )
                ]
            # Semi-colon on new line.
            else:
                # Adjust before_segment and anchor_segment for inline
                # comments.
                (
                    before_segment,
                    anchor_segment,
                ) = self._handle_preceding_inline_comments(
                    before_segment, anchor_segment
                )
                self.logger.debug("Revised anchor on: %s", anchor_segment)
                fixes = [
                    LintFix.create_after(
                        self._choose_anchor_segment(
                            parent_segment,
                            "create_after",
                            anchor_segment,
                            filter_meta=True,
                        ),
                        [
                            NewlineSegment(),
                            SymbolSegment(raw=";", type="statement_terminator"),
                        ],
                    )
                ]
            return LintResult(
                anchor=trigger_segment,
                fixes=fixes,
            )
        return None  # pragma: no cover

    def _eval(self, context: RuleContext) -> list[LintResult]:
        """Statements must end with a semi-colon."""
        # Config type hints
        self.multiline_newline: bool
        self.require_final_semicolon: bool
        self.allow_closing_tokens: bool

        # We should only be dealing with a root segment
        assert context.segment.is_type("file")
        results = []

        check_final = self.require_final_semicolon
        if context.dialect.name == "oracle":
            segments = context.segment.segments
            code_indices = [
                idx for idx, segment in enumerate(segments) if segment.is_code
            ]
            # A previous fix can place the final semicolon beside its Oracle batch.
            if code_indices and self._is_segment_semicolon(segments[code_indices[-1]]):
                check_final = False
            for before, after in pairwise(code_indices):
                batch, following = segments[before], segments[after]
                # A missing delimiter between statements ends an Oracle parser batch.
                # Check the trailing DML only, never statements nested in PL/SQL.
                if not (
                    batch.is_type("batch")
                    and following.is_type("batch")
                    and following.segments[0].is_type("statement")
                    and batch.segments[-1].get_child(
                        "select_statement",
                        "set_expression",
                        "with_compound_statement",
                        "insert_statement",
                        "update_statement",
                        "delete_statement",
                        "merge_statement",
                    )
                ):
                    continue

                statement = batch.segments[-1]
                anchor = next(
                    seg for seg in reversed(statement.raw_segments) if seg.is_code
                )
                fix_anchor = batch
                edit: list[RawSegment] = []
                if self.multiline_newline and any(statement.recursive_crawl("newline")):
                    _, fix_anchor = self._handle_preceding_inline_comments(
                        segments[before + 1 : after], batch
                    )
                    if not (
                        self.allow_closing_tokens
                        and self._statement_ends_with_closing_line(statement)
                    ):
                        edit.append(NewlineSegment())
                edit.append(SymbolSegment(raw=";", type="statement_terminator"))
                fix = LintFix.create_after(fix_anchor, edit)
                results.append(LintResult(anchor=anchor, fixes=[fix]))

        # Process file segments and any batch segments (for T-SQL)
        # Collect all containers that should be processed
        containers_to_process = []

        # Always process the file level
        containers_to_process.append(context.segment)

        # Also process any batch segments (T-SQL specific)
        for seg in context.segment.segments:
            if seg.is_type("batch"):
                containers_to_process.append(seg)

        for container in containers_to_process:
            for idx, seg in enumerate(container.segments):
                res = None
                # First we can simply handle the case of existing semi-colon alignment.
                if seg.is_type("statement_terminator"):
                    # If it's a terminator then we know it's a raw.
                    seg = cast(RawSegment, seg)
                    self.logger.debug("Handling semi-colon: %s", seg)

                    if self._is_segment_semicolon(seg):
                        res = self._handle_semicolon(seg, container, idx)
                # Otherwise handle the end of the container separately.
                # Only check for final semicolon at the file level, not batch level
                elif (
                    check_final
                    and container is context.segment  # Only for file, not batch
                    and idx == len(container.segments) - 1
                ):
                    self.logger.debug("Handling final segment: %s", seg)
                    has_final_non_semicolon_terminator = (
                        self._has_final_non_semicolon_terminator(container)
                    )

                    if not has_final_non_semicolon_terminator:
                        res = self._ensure_final_semicolon(container)
                if res:
                    results.append(res)

        return results
