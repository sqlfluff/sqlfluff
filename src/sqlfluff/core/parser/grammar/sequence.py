"""Sequence and Bracketed Grammars."""

# NOTE: We rename the typing.Sequence here so it doesn't collide
# with the grammar class that we're defining.
from collections.abc import Sequence as SequenceType
from os import getenv
from typing import Optional, Union, cast
from uuid import UUID

from sqlfluff.core.errors import SQLParseError
from sqlfluff.core.parser.context import ParseContext
from sqlfluff.core.parser.grammar.base import (
    BaseGrammar,
    Nothing,
    Ref,
    cached_method_for_parse_context,
)
from sqlfluff.core.parser.grammar.conditional import Conditional
from sqlfluff.core.parser.match_algorithms import (
    skip_start_index_forward_to_code,
    skip_stop_index_backward_to_code,
    trim_to_terminator,
)
from sqlfluff.core.parser.match_result import MatchResult
from sqlfluff.core.parser.matchable import Matchable
from sqlfluff.core.parser.parsers import BaseParser
from sqlfluff.core.parser.segments import (
    BaseSegment,
    BracketedSegment,
    Dedent,
    Indent,
    MetaSegment,
    TemplateSegment,
    UnparsableSegment,
)
from sqlfluff.core.parser.types import ParseMode, SimpleHintType

_PrepruneHint = tuple[
    frozenset[str],
    frozenset[str],
    Optional[tuple[type[BaseSegment], ...]],
]
_SeqPlanItem = tuple[
    int,
    Matchable,
    bool,
    Optional[frozenset[str]],
    Optional[frozenset[str]],
    Optional[tuple[type[BaseSegment], ...]],
]


def _get_preprune_hint(
    elem: Matchable,
    parse_context: ParseContext,
    crumbs: tuple[str, ...] = (),
) -> Optional[_PrepruneHint]:
    """Return a sound simple-hint tuple if elem cannot match when simple() fails.

    Returns ``(simple_raws, simple_types, seg_classes)`` only when it is
    guaranteed that ``elem.match()`` returns an empty/falsy MatchResult whenever
    the next non-whitespace segment matches neither ``simple_raws`` nor
    ``simple_types`` (and is not an instance of ``seg_classes``). Returns
    ``None`` conservatively for greedy grammars, custom matchers, or elements
    without a ``simple()`` hint.
    """
    if isinstance(elem, Ref):
        dialect = parse_context.dialect
        if (
            elem._ref in crumbs
            or not dialect
            or not dialect.expanded
            or elem._ref not in dialect._library
        ):
            return None
        try:
            target = elem._get_elem(dialect)
        except (KeyError, ReferenceError, RuntimeError, ValueError):
            return None
        return _get_preprune_hint(target, parse_context, crumbs + (elem._ref,))

    if isinstance(elem, BaseParser):
        simple = elem.simple(parse_context)
        return (simple[0], simple[1], None) if simple is not None else None

    if isinstance(elem, Nothing):
        return (frozenset(), frozenset(), None)

    if isinstance(elem, Bracketed):
        if elem.start_bracket is not None or not parse_context.dialect:
            return None
        try:
            simple = elem.simple(parse_context)
        except (KeyError, ReferenceError, RuntimeError, ValueError, RecursionError):
            return None
        return (simple[0], simple[1], None) if simple is not None else None

    if isinstance(elem, Sequence):
        if elem.parse_mode == ParseMode.GREEDY:
            return None
        found_required = False
        seg_classes_list: list[type[BaseSegment]] = []
        for sub in elem._elements:
            if isinstance(sub, Conditional) or (
                isinstance(sub, type) and issubclass(sub, Indent)
            ):
                return None
            sub_hint = _get_preprune_hint(sub, parse_context, crumbs)
            if sub_hint is None:
                return None
            if sub_hint[2] is not None:
                seg_classes_list.extend(sub_hint[2])
            if not sub.is_optional():
                found_required = True
                break
        if elem.parse_mode == ParseMode.GREEDY_ONCE_STARTED and not found_required:
            return None
        try:
            simple = elem.simple(parse_context)
        except (KeyError, ReferenceError, RuntimeError, ValueError, RecursionError):
            return None
        if simple is None:
            return None
        seg_classes = tuple(seg_classes_list) if seg_classes_list else None
        return (simple[0], simple[1], seg_classes)

    if isinstance(elem, BaseGrammar):
        if elem.parse_mode != ParseMode.STRICT:
            return None
        dialect = parse_context.dialect
        for sub in elem._elements:
            if isinstance(sub, Ref) and (
                not dialect or not dialect.expanded or sub._ref not in dialect._library
            ):
                return None
        try:
            simple = elem.simple(parse_context)
        except (KeyError, ReferenceError, RuntimeError, ValueError, RecursionError):
            return None
        return (simple[0], simple[1], None) if simple is not None else None

    if isinstance(elem, type) and issubclass(elem, BaseSegment):
        # Only pre-prune segments using the standard BaseSegment.match.
        match_grammar = getattr(elem, "match_grammar", None)
        if (
            getattr(elem.match, "__func__", None)
            is not getattr(BaseSegment.match, "__func__", None)
            or match_grammar is None
        ):
            return None
        inner = _get_preprune_hint(match_grammar, parse_context, crumbs)
        if inner is None:
            return None
        sr, st, inner_classes = inner
        seg_classes = (elem,) if inner_classes is None else (elem, *inner_classes)
        return (sr, st, seg_classes)

    return None


def _flush_metas(
    pre_nc_idx: int,
    post_nc_idx: int,
    meta_buffer: SequenceType[type["MetaSegment"]],
    segments: SequenceType[BaseSegment],
) -> tuple[tuple[int, type[MetaSegment]], ...]:
    """Position any new meta segments relative to the non code section.

    It's important that we position the new meta segments appropriately
    around any templated sections and any whitespace so that indentation
    behaviour works as expected.

    There are four valid locations (which may overlap).
    1. Before any non-code
    2. Before the first block templated section (if it's a block opener).
    3. After the last block templated section (if it's a block closer).
    4. After any non code.

    If all the metas have a positive indent value then they should go in
    position 1 or 3, otherwise we're in position 2 or 4. Within each of
    those scenarios it depends on whether an appropriate block end exists.
    """
    if all(m.indent_val >= 0 for m in meta_buffer):
        for _idx in range(post_nc_idx, pre_nc_idx, -1):
            if segments[_idx - 1].is_type("placeholder"):
                _seg = cast(TemplateSegment, segments[_idx - 1])
                if _seg.block_type == "block_end":
                    meta_idx = _idx
                else:
                    meta_idx = pre_nc_idx
                break
        else:
            meta_idx = pre_nc_idx
    else:
        for _idx in range(pre_nc_idx, post_nc_idx):
            if segments[_idx].is_type("placeholder"):
                _seg = cast(TemplateSegment, segments[_idx])
                if _seg.block_type == "block_start":
                    meta_idx = _idx
                else:
                    meta_idx = post_nc_idx
                break
        else:
            meta_idx = post_nc_idx
    return tuple((meta_idx, meta) for meta in meta_buffer)


class Sequence(BaseGrammar):
    """Match a specific sequence of elements."""

    supported_parse_modes = {
        ParseMode.STRICT,
        ParseMode.GREEDY,
        ParseMode.GREEDY_ONCE_STARTED,
    }
    test_env = getenv("SQLFLUFF_TESTENV", "")

    def _get_elem_plan(self, parse_context: ParseContext) -> tuple[_SeqPlanItem, ...]:
        """Return pre-classified elements with sound simple hints for this context."""
        ctx_uuid = parse_context.uuid
        cache: Optional[tuple[UUID, list[Matchable], tuple[_SeqPlanItem, ...]]] = (
            self.__dict__.get("_elem_plan_cache")
        )
        if cache is not None and cache[0] is ctx_uuid and cache[1] is self._elements:
            return cache[2]

        plan_items: list[_SeqPlanItem] = []
        for elem in self._elements:
            if isinstance(elem, Conditional):
                plan_items.append((0, elem, False, None, None, None))
            elif isinstance(elem, type) and issubclass(elem, Indent):
                plan_items.append((1, elem, False, None, None, None))
            else:
                hint = _get_preprune_hint(elem, parse_context)
                if hint is not None:
                    plan_items.append(
                        (2, elem, elem.is_optional(), hint[0], hint[1], hint[2])
                    )
                else:
                    plan_items.append((2, elem, elem.is_optional(), None, None, None))
        plan = tuple(plan_items)
        self.__dict__["_elem_plan_cache"] = (ctx_uuid, self._elements, plan)
        return plan

    @cached_method_for_parse_context
    def simple(
        self, parse_context: ParseContext, crumbs: Optional[tuple[str]] = None
    ) -> SimpleHintType:
        """Does this matcher support a uppercase hash matching route?

        Sequence does provide this, as long as the *first* non-optional
        element does, *AND* and optional elements which preceded it also do.
        """
        simple_raws: set[str] = set()
        simple_types: set[str] = set()
        for opt in self._elements:
            simple = opt.simple(parse_context=parse_context, crumbs=crumbs)
            if not simple:
                return None
            simple_raws.update(simple[0])
            simple_types.update(simple[1])

            if not opt.is_optional():
                # We found our first non-optional element!
                return frozenset(simple_raws), frozenset(simple_types)
        # If *all* elements are optional AND simple, I guess it's also simple.
        return frozenset(simple_raws), frozenset(simple_types)

    def match(
        self,
        segments: SequenceType["BaseSegment"],
        idx: int,
        parse_context: "ParseContext",
    ) -> MatchResult:
        """Match a specific sequence of elements.

        When returning incomplete matches in one of the greedy parse
        modes, we don't return any new meta segments (whether from conditionals
        or otherwise). This is because we meta segments (typically indents)
        may only make sense in the context of a full sequence, as their
        corresponding pair may be later (and yet unrendered).

        Partial matches should however still return the matched (mutated)
        versions of any segments which _have_ been processed to provide
        better feedback to the user.
        """
        start_idx = idx  # Where did we start
        matched_idx = idx  # Where have we got to
        seg_len = len(segments)
        max_idx = seg_len  # What is the limit
        insert_segments: tuple[tuple[int, type[MetaSegment]], ...] = ()
        child_matches: tuple[MatchResult, ...] = ()
        first_match = True
        parse_mode = self.parse_mode
        allow_gaps = self.allow_gaps
        # Metas with a negative indent value come AFTER
        # the whitespace. Positive or neutral come BEFORE.
        # HOWEVER: If one is already there, we must preserve
        # the order. This forced ordering is fine if there's
        # a positive followed by a negative in the sequence,
        # but if by design a positive arrives *after* a
        # negative then we should insert it after the positive
        # instead.
        # https://github.com/sqlfluff/sqlfluff/issues/3836
        meta_buffer: list[type[MetaSegment]] = []

        if parse_mode == ParseMode.GREEDY:
            # In the GREEDY mode, we first look ahead to find a terminator
            # before matching any code.
            max_idx = trim_to_terminator(
                segments,
                idx,
                terminators=[*self.terminators, *parse_context.terminators],
                parse_context=parse_context,
            )

        working_segments = segments if max_idx == seg_len else segments[:max_idx]
        seq_name: Optional[str] = None
        ctx_uuid = parse_context.uuid
        plan_cache: Optional[tuple[UUID, list[Matchable], tuple[_SeqPlanItem, ...]]] = (
            self.__dict__.get("_elem_plan_cache")
        )
        if (
            plan_cache is not None
            and plan_cache[0] is ctx_uuid
            and plan_cache[1] is self._elements
        ):
            elem_plan = plan_cache[2]
        else:
            elem_plan = self._get_elem_plan(parse_context)

        # Iterate elements
        for kind, elem, is_opt, simple_raws, simple_types, seg_cls in elem_plan:
            # 1. Handle any metas or conditionals.
            # We do this first so that it's the same whether we've run
            # out of segments or not.
            # If it's a conditional, evaluate it.
            # In both cases, we don't actually add them as inserts yet
            # because their position will depend on what types we accrue.
            if kind == 0:
                # A conditional grammar will only ever return insertions.
                # If it's not enabled it returns an empty match.
                # NOTE: No deeper match here, it seemed unnecessary.
                _match = elem.match(segments, matched_idx, parse_context)
                # Rather than taking them as a match at this location, we
                # requeue them for addition later.
                if _match.insert_segments:
                    for _, submatch in _match.insert_segments:
                        meta_buffer.append(submatch)
                continue
            # If it's a raw meta, just add it to our list.
            if kind == 1:
                meta_buffer.append(cast(type[MetaSegment], elem))
                continue

            # 2. Match Segments.
            # At this point we know there are segments left to match
            # on and that the current element isn't a meta or conditional.
            _idx = matched_idx
            # TODO: Need test cases to cover overmatching non code properly
            # especially around optional elements.
            if allow_gaps and _idx < max_idx and not segments[_idx].is_code:
                # First, if we're allowing gaps, consume any non-code.
                # NOTE: This won't consume from the end of a sequence
                # because this happens only in the run up to matching
                # another element. This is as designed.
                _idx = skip_start_index_forward_to_code(segments, _idx + 1, max_idx)

            # Have we prematurely run out of segments?
            if _idx >= max_idx:
                # If the current element is optional, carry on.
                if is_opt:
                    continue
                # Otherwise we have a problem. We've already consumed
                # any metas, optionals and conditionals.
                # This is a failed match because we couldn't complete
                # the sequence.

                if (
                    # In a strict mode, running out a segments to match
                    # on means that we don't match anything.
                    parse_mode == ParseMode.STRICT
                    # If nothing has been matched _anyway_ then just bail out.
                    or matched_idx == start_idx
                ):
                    return MatchResult.empty_at(idx)

                # On any of the other modes (GREEDY or GREEDY_ONCE_STARTED)
                # we've effectively already claimed the segments, we've
                # just failed to match. In which case it's unparsable.
                if meta_buffer:
                    insert_segments += tuple(
                        (matched_idx, meta) for meta in meta_buffer
                    )
                return MatchResult(
                    matched_slice=slice(start_idx, matched_idx),
                    insert_segments=insert_segments,
                    child_matches=child_matches,
                ).wrap(
                    UnparsableSegment,
                    segment_kwargs={
                        "expected": (
                            f"{elem} after {segments[matched_idx - 1]}. Found nothing."
                        )
                    },
                )

            # Match the current element against the current position.
            elem_match: Optional[MatchResult]
            if simple_raws is not None:
                seg = working_segments[_idx]
                if (
                    (allow_gaps or seg.is_code)
                    and (seg_raw := seg.first_non_whitespace_segment_raw_upper)
                    and seg_raw not in simple_raws
                    and (not simple_types or seg.class_types.isdisjoint(simple_types))
                    and (seg_cls is None or not isinstance(seg, seg_cls))
                ):
                    elem_match = None
                else:
                    if seq_name is None:
                        seq_name = f"Sequence-@{idx}"
                    with parse_context.deeper_match(name=seq_name) as ctx:
                        elem_match = elem.match(working_segments, _idx, ctx)
            else:
                if seq_name is None:
                    seq_name = f"Sequence-@{idx}"
                with parse_context.deeper_match(name=seq_name) as ctx:
                    elem_match = elem.match(working_segments, _idx, ctx)

            # Did we fail to match? (totally or un-cleanly)
            if elem_match is None or (
                elem_match.matched_slice.stop == elem_match.matched_slice.start
                and not elem_match.insert_segments
            ):
                # If we can't match an element, we should ascertain whether it's
                # required. If so then fine, move on, but otherwise we should
                # crash out without a match. We have not matched the sequence.
                if is_opt:
                    # Pass this one and move onto the next element.
                    continue

                if parse_mode == ParseMode.STRICT:
                    # In a strict mode, failing to match an element means that
                    # we don't match anything.
                    return MatchResult.empty_at(idx)

                if (
                    parse_mode == ParseMode.GREEDY_ONCE_STARTED
                    and matched_idx == start_idx
                ):
                    # If it's only greedy once started, and we haven't matched
                    # anything yet, then we also don't match anything.
                    return MatchResult.empty_at(idx)

                # On any of the other modes (GREEDY or GREEDY_ONCE_STARTED)
                # we've effectively already claimed the segments, we've
                # just failed to match. In which case it's unparsable.

                # Handle the simple case where we haven't even started the
                # sequence yet first:
                if matched_idx == start_idx:
                    return MatchResult(
                        matched_slice=slice(start_idx, max_idx),
                        matched_class=UnparsableSegment,
                        segment_kwargs={
                            "expected": (
                                f"{elem} to start sequence. Found {segments[_idx]}"
                            )
                        },
                    )

                # Then handle the case of a partial match.
                _start_idx = skip_start_index_forward_to_code(
                    segments, matched_idx, max_idx
                )
                return MatchResult(
                    # NOTE: We use the already matched segments in the
                    # return value so that if any have already been
                    # matched, the user can see that. Those are not
                    # part of the unparsable section.
                    # NOTE: The unparsable section is _included_ in the span
                    # of the parent match.
                    # TODO: Make tests to assert that child matches sit within
                    # the parent!!!
                    matched_slice=slice(start_idx, max_idx),
                    insert_segments=insert_segments,
                    child_matches=child_matches
                    + (
                        MatchResult(
                            # The unparsable section is just the remaining
                            # segments we were unable to match from the
                            # sequence.
                            matched_slice=slice(_start_idx, max_idx),
                            matched_class=UnparsableSegment,
                            segment_kwargs={
                                "expected": (
                                    f"{elem} after {segments[matched_idx - 1]}. "
                                    f"Found {segments[_idx]}"
                                )
                            },
                        ),
                    ),
                )

            # Flush any metas...
            if meta_buffer:
                insert_segments += _flush_metas(
                    matched_idx, _idx, meta_buffer, segments
                )
                meta_buffer = []

            # Otherwise we _do_ have a match. Update the position.
            matched_idx = elem_match.matched_slice.stop
            parse_context.update_progress(matched_idx)

            if first_match and parse_mode == ParseMode.GREEDY_ONCE_STARTED:
                # In the GREEDY_ONCE_STARTED mode, we first look ahead to find a
                # terminator after the first match (and only the first match).
                max_idx = trim_to_terminator(
                    segments,
                    matched_idx,
                    terminators=[*self.terminators, *parse_context.terminators],
                    parse_context=parse_context,
                )
                working_segments = (
                    segments if max_idx == seg_len else segments[:max_idx]
                )
                first_match = False

            # How we deal with child segments depends on whether it had a matched
            # class or not.
            # If it did, then just add it as a child match and we're done. Move on.
            if elem_match.matched_class:
                child_matches += (elem_match,)
                continue
            # Otherwise, we un-nest the returned structure, adding any inserts and
            # children into the inserts and children of this sequence.
            if elem_match.child_matches:
                child_matches = (
                    child_matches + elem_match.child_matches
                    if child_matches
                    else elem_match.child_matches
                )
            if elem_match.insert_segments:
                insert_segments = (
                    insert_segments + elem_match.insert_segments
                    if insert_segments
                    else elem_match.insert_segments
                )

        # If we get to here, we've matched all of the elements (or skipped them).
        if meta_buffer:
            insert_segments += tuple((matched_idx, meta) for meta in meta_buffer)

        # Finally if we're in one of the greedy modes, and there's anything
        # left as unclaimed, mark it as unparsable.
        if parse_mode in (ParseMode.GREEDY, ParseMode.GREEDY_ONCE_STARTED):
            if max_idx > matched_idx:
                _idx = skip_start_index_forward_to_code(segments, matched_idx, max_idx)
                _stop_idx = skip_stop_index_backward_to_code(segments, max_idx, _idx)

                if _stop_idx > _idx:
                    child_matches += (
                        MatchResult(
                            # The unparsable section is just the remaining
                            # segments we were unable to match from the
                            # sequence.
                            matched_slice=slice(_idx, _stop_idx),
                            matched_class=UnparsableSegment,
                            # Every required element matched, so name the
                            # first unexpected token rather than just saying
                            # "Nothing here.".
                            segment_kwargs={
                                "expected": f"Nothing here. Found {segments[_idx]}"
                            },
                        ),
                    )
                    # Match up to the end.
                    matched_idx = _stop_idx

        return MatchResult(
            matched_slice=slice(start_idx, matched_idx),
            insert_segments=insert_segments,
            child_matches=child_matches,
        )


class Bracketed(Sequence):
    """Match if a bracketed sequence, with content that matches one of the elements.

    Note that the contents of the Bracketed Expression are treated as an expected
    sequence.

    Changelog:
    - Post 0.3.2: Bracketed inherits from Sequence and anything within
      the `Bracketed()` expression is treated as a sequence. For the
      content of the Brackets, we call the `match()` method of the sequence
      grammar.
    - Post 0.1.0: Bracketed was separate from sequence, and the content
      of the expression were treated as options (like OneOf).
    - Pre 0.1.0: Bracketed inherited from Sequence and simply added
      brackets to that sequence.
    """

    def __init__(
        self,
        *args: Union[Matchable, str],
        bracket_type: str = "round",
        bracket_pairs_set: str = "bracket_pairs",
        start_bracket: Optional[Matchable] = None,
        end_bracket: Optional[Matchable] = None,
        allow_gaps: bool = True,
        optional: bool = False,
        parse_mode: ParseMode = ParseMode.STRICT,
    ) -> None:
        """Initialize the object.

        Args:
            *args (Union[Matchable, str]): Variable length arguments which
                can be of type 'Matchable' or 'str'.
            bracket_type (str, optional): The type of bracket used.
                Defaults to 'round'.
            bracket_pairs_set (str, optional): The set of bracket pairs.
                Defaults to 'bracket_pairs'.
            start_bracket (Optional[Matchable], optional): The start bracket.
                Defaults to None.
            end_bracket (Optional[Matchable], optional): The end bracket.
                Defaults to None.
            allow_gaps (bool, optional): Whether to allow gaps. Defaults to True.
            optional (bool, optional): Whether optional. Defaults to False.
            parse_mode (ParseMode, optional): The parse mode. Defaults to
                ParseMode.STRICT.
        """
        # Store the bracket type. NB: This is only
        # hydrated into segments at runtime.
        self.bracket_type = bracket_type
        self.bracket_pairs_set = bracket_pairs_set
        # Allow optional override for special bracket-like things
        self.start_bracket = start_bracket
        self.end_bracket = end_bracket
        super().__init__(
            *args,
            allow_gaps=allow_gaps,
            optional=optional,
            parse_mode=parse_mode,
        )

    @cached_method_for_parse_context
    def simple(
        self, parse_context: ParseContext, crumbs: Optional[tuple[str]] = None
    ) -> SimpleHintType:
        """Check if the matcher supports an uppercase hash matching route.

        Bracketed does this easily, we just look for the bracket.
        """
        start_bracket, _, _ = self.get_bracket_from_dialect(parse_context)
        return start_bracket.simple(parse_context=parse_context, crumbs=crumbs)

    def get_bracket_from_dialect(
        self, parse_context: ParseContext
    ) -> tuple[Matchable, Matchable, bool]:
        """Rehydrate the bracket segments in question."""
        bracket_pairs = parse_context.dialect.bracket_sets(self.bracket_pairs_set)
        for bracket_type, start_ref, end_ref, persists in bracket_pairs:
            if bracket_type == self.bracket_type:
                start_bracket = parse_context.dialect.ref(start_ref)
                end_bracket = parse_context.dialect.ref(end_ref)
                break
        else:  # pragma: no cover
            raise ValueError(
                "bracket_type {!r} not found in bracket_pairs of {!r} dialect.".format(
                    self.bracket_type, parse_context.dialect.name
                )
            )
        return start_bracket, end_bracket, persists

    def match(
        self,
        segments: SequenceType["BaseSegment"],
        idx: int,
        parse_context: "ParseContext",
    ) -> MatchResult:
        """Match a bracketed sequence of elements.

        This implementation matches a bracketed expression without recursion
        or seeking ahead.
        It simply matches: start bracket, content, end bracket in sequence.

        How the grammar behaves on different content depends on the `parse_mode`:

        - If the parse mode is `GREEDY`, this returns a match if the
          opening and closing brackets are found, with anything unexpected
          within the brackets marked as `unparsable`. The exception is an
          empty bracket body when the content grammar contains required
          elements: that returns no match (in *any* parse mode), so that
          any other grammars which *can* match empty brackets may be
          tried, or so the surrounding grammar can mark the section as
          unparsable.
        - If the parse mode is `STRICT`, then this only returns a match if
          the content of the brackets matches (and matches *completely*)
          one of the elements of the grammar. Otherwise no match.
        """
        # Rehydrate the bracket segments in question (cached per ParseContext).
        ctx_uuid = parse_context.uuid
        bracket_cache: Optional[tuple[UUID, Matchable, Matchable, bool]] = (
            self.__dict__.get("_bracket_cache")
        )
        if bracket_cache is not None and bracket_cache[0] is ctx_uuid:
            _, start_bracket, end_bracket, bracket_persists = bracket_cache
        else:
            start_bracket, end_bracket, bracket_persists = (
                self.get_bracket_from_dialect(parse_context)
            )
            start_bracket = self.start_bracket or start_bracket
            end_bracket = self.end_bracket or end_bracket
            self.__dict__["_bracket_cache"] = (
                ctx_uuid,
                start_bracket,
                end_bracket,
                bracket_persists,
            )

        # Try to match the first bracket
        with parse_context.deeper_match(name="Bracketed-StartBracket") as ctx:
            start_match = start_bracket.match(segments, idx, ctx)

        if not start_match:
            return MatchResult.empty_at(idx)

        # Starting position for content matching after the start bracket
        content_start_idx = start_match.matched_slice.stop

        # Skip whitespace if allowed
        if self.allow_gaps:
            content_start_idx = skip_start_index_forward_to_code(
                segments, content_start_idx
            )

        # Match the content with the end bracket as a terminator
        with parse_context.deeper_match(
            name="Bracketed-Content",
            clear_terminators=True,
            push_terminators=[end_bracket],
        ) as ctx:
            content_match = super().match(segments, content_start_idx, ctx)

        # If the content grammar contains required (i.e. non-optional)
        # elements, then it cannot validly match an empty bracket body.
        # In that case a zero length content match means the content
        # didn't match, and we shouldn't continue on to match the end
        # bracket (which would otherwise allow empty brackets `()` to
        # match regardless of the content grammar). By returning no
        # match (in any parse mode), we allow any other grammars which
        # *can* match empty brackets to be tried, or the surrounding
        # grammar to mark the section as unparsable.
        # https://github.com/sqlfluff/sqlfluff/issues/8368
        content_slice = content_match.matched_slice
        content_is_zero = content_slice.stop == content_slice.start
        if content_is_zero and any(
            not elem.is_optional()
            for elem in self._elements
            if not isinstance(elem, Conditional)
            and not (isinstance(elem, type) and issubclass(elem, Indent))
        ):
            return MatchResult.empty_at(idx)

        # Get position after content for end bracket check
        end_bracket_idx = content_slice.stop

        # Skip whitespace if allowed
        if self.allow_gaps:
            end_bracket_idx = skip_start_index_forward_to_code(
                segments, end_bracket_idx
            )

        # Assemble the child matches: start bracket, content, end bracket.
        # NOTE: Any non-code between the start bracket and the content, or
        # between the content and the end bracket, is deliberately *not*
        # represented by a child match. `MatchResult.apply()` passes any
        # segments not covered by a child match through unchanged, so an
        # empty "gap" match would add nothing. The Rust implementation
        # (`sqlfluffrs_parser::parser::table_driven::bracketed`) leaves
        # those gaps uncovered in the same way, so the two stay in step.
        # See https://github.com/sqlfluff/sqlfluff/issues/6925
        child_matches: tuple[MatchResult, ...] = (start_match,)
        if not content_is_zero:
            if content_match.matched_class:
                child_matches += (content_match,)
            else:
                child_matches += content_match.child_matches

        # Check if we've run out of segments
        if end_bracket_idx >= len(segments):
            # No end bracket found
            if self.parse_mode == ParseMode.STRICT:
                return MatchResult.empty_at(idx)
            raise SQLParseError(
                "Couldn't find closing bracket for opening bracket.",
                segment=segments[start_match.matched_slice.start],
            )

        # Try to match the end bracket
        with parse_context.deeper_match(name="Bracketed-EndBracket") as ctx:
            end_match = end_bracket.match(segments, end_bracket_idx, ctx)

        if not end_match:
            # No end bracket found
            if self.parse_mode == ParseMode.STRICT:
                return MatchResult.empty_at(idx)
            raise SQLParseError(
                "Couldn't find closing bracket for opening bracket.",
                segment=segments[start_match.matched_slice.start],
            )

        # Add end bracket match
        child_matches += (end_match,)

        # Create the final match result
        result = MatchResult(
            matched_slice=slice(idx, end_match.matched_slice.stop),
            matched_class=None,
            segment_kwargs={},
            insert_segments=(
                (start_match.matched_slice.stop, Indent),
                (end_match.matched_slice.start, Dedent),
            ),
            child_matches=child_matches,
        )

        # Wrap in a BracketedSegment if needed
        if bracket_persists:
            result = result.wrap(
                BracketedSegment,
                segment_kwargs={
                    "start_bracket": (segments[idx],),
                    "end_bracket": (segments[end_bracket_idx],),
                },
            )
        return result
