"""AnyNumberOf, OneOf, OptionallyBracketed & AnySetOf."""

from collections.abc import Sequence as SequenceType
from typing import Optional, Union, cast
from uuid import UUID

from sqlfluff.core.parser.context import ParseContext
from sqlfluff.core.parser.grammar.base import (
    BaseGrammar,
    cached_method_for_parse_context,
)
from sqlfluff.core.parser.grammar.sequence import Bracketed, Sequence
from sqlfluff.core.parser.match_algorithms import (
    _longest_match_pruned,
    first_non_whitespace,
    skip_start_index_forward_to_code,
    trim_to_terminator,
)
from sqlfluff.core.parser.match_result import MatchResult
from sqlfluff.core.parser.matchable import Matchable
from sqlfluff.core.parser.segments import BaseSegment, UnparsableSegment
from sqlfluff.core.parser.types import ParseMode, SimpleHintType


def _parse_mode_match_result(
    segments: SequenceType[BaseSegment],
    current_match: MatchResult,
    max_idx: int,
    parse_mode: ParseMode,
) -> MatchResult:
    """A helper function for the return values of AnyNumberOf.

    This method creates UnparsableSegments as appropriate
    depending on the parse mode and return values.
    """
    # If we're being strict, just return.
    if parse_mode == ParseMode.STRICT:
        return current_match

    # Nothing in unmatched anyway?
    _stop_idx = current_match.matched_slice.stop
    if _stop_idx == max_idx or all(not s.is_code for s in segments[_stop_idx:max_idx]):
        return current_match

    _trim_idx = skip_start_index_forward_to_code(segments, _stop_idx)

    # Create an unmatched segment
    _expected = "Nothing else"
    if len(segments) > max_idx:
        _expected += f" before {segments[max_idx].raw!r}"

    unmatched_match = MatchResult(
        matched_slice=slice(_trim_idx, max_idx),
        matched_class=UnparsableSegment,
        segment_kwargs={"expected": _expected},
    )

    return current_match.append(unmatched_match)


class AnyNumberOf(BaseGrammar):
    """A more configurable version of OneOf."""

    supported_parse_modes = {
        ParseMode.STRICT,
        ParseMode.GREEDY,
    }

    def __init__(
        self,
        *args: Union[Matchable, str],
        max_times: Optional[int] = None,
        min_times: int = 0,
        max_times_per_element: Optional[int] = None,
        exclude: Optional[Matchable] = None,
        terminators: SequenceType[Union[Matchable, str]] = (),
        reset_terminators: bool = False,
        allow_gaps: bool = True,
        optional: bool = False,
        parse_mode: ParseMode = ParseMode.STRICT,
    ) -> None:
        self.max_times = max_times
        self.min_times = min_times
        self.max_times_per_element = max_times_per_element
        # Any patterns to _prevent_ a match.
        self.exclude = exclude
        # Per-ParseContext option pruning cache:
        # (ctx_uuid, elements_ref, opt_simples, all_raws, prune_cache).
        self._prune_state: Optional[
            tuple[
                UUID,
                list[Matchable],
                tuple[tuple[Matchable, SimpleHintType], ...],
                frozenset[str],
                dict[tuple[Optional[str], frozenset[str]], tuple[Matchable, ...]],
            ]
        ] = None
        super().__init__(
            *args,
            allow_gaps=allow_gaps,
            optional=optional,
            terminators=terminators,
            reset_terminators=reset_terminators,
            parse_mode=parse_mode,
        )

    @cached_method_for_parse_context
    def simple(
        self, parse_context: ParseContext, crumbs: Optional[tuple[str]] = None
    ) -> SimpleHintType:
        """Does this matcher support a uppercase hash matching route?

        AnyNumberOf does provide this, as long as *all* the elements *also* do.
        """
        option_simples: list[SimpleHintType] = [
            opt.simple(parse_context=parse_context, crumbs=crumbs)
            for opt in self._elements
        ]
        if any(elem is None for elem in option_simples):
            return None
        # We now know that there are no Nones.
        simple_buff = cast(list[tuple[frozenset[str], frozenset[str]]], option_simples)
        # Combine the lists
        simple_raws = [simple[0] for simple in simple_buff if simple[0]]
        simple_types = [simple[1] for simple in simple_buff if simple[1]]
        return (
            frozenset.union(*simple_raws) if simple_raws else frozenset(),
            frozenset.union(*simple_types) if simple_types else frozenset(),
        )

    def is_optional(self) -> bool:
        """Return whether this element is optional.

        This is mostly set in the init method, but also in this
        case, if min_times is zero then this is also optional.
        """
        return self.optional or self.min_times == 0

    def _prune_elements(
        self,
        segments: SequenceType["BaseSegment"],
        idx: int,
        parse_context: "ParseContext",
    ) -> SequenceType[Matchable]:
        """Prune self._elements using a per-ParseContext simple-hint cache."""
        if not self._elements:
            return ()
        seg = segments[idx]
        first_raw = seg.first_non_whitespace_segment_raw_upper
        if first_raw:
            first_types = seg.class_types
        else:
            first = first_non_whitespace(segments, idx + 1)
            if first is None:
                return self._elements
            first_raw, first_types = first
        ctx_uuid = parse_context.uuid
        state = self._prune_state
        if state is not None and state[0] is ctx_uuid and state[1] is self._elements:
            _, _, opt_simples, all_raws, prune_cache = state
        else:
            opt_simples = tuple(
                (opt, opt.simple(parse_context)) for opt in self._elements
            )
            raw_sets = [s[0] for _, s in opt_simples if s is not None and s[0]]
            all_raws = frozenset().union(*raw_sets) if raw_sets else frozenset()
            prune_cache = {}
            self._prune_state = (
                ctx_uuid,
                self._elements,
                opt_simples,
                all_raws,
                prune_cache,
            )

        cache_key = (first_raw if first_raw in all_raws else None, first_types)
        cached = prune_cache.get(cache_key)
        if cached is not None:
            return cached

        isdisjoint = first_types.isdisjoint
        avail = tuple(
            opt
            for opt, simple in opt_simples
            if simple is None
            or (simple[0] and first_raw in simple[0])
            or (simple[1] and not isdisjoint(simple[1]))
        )
        if len(prune_cache) < 512:
            prune_cache[cache_key] = avail
        return avail

    def match(
        self,
        segments: SequenceType["BaseSegment"],
        idx: int,
        parse_context: "ParseContext",
    ) -> MatchResult:
        """Match against any of the elements a relevant number of times.

        If it matches multiple, it returns the longest, and if any are the same
        length it returns the first (unless we explicitly just match first).
        """
        if self.exclude:
            with parse_context.deeper_match(
                name=self.__class__.__name__ + "-Exclude"
            ) as ctx:
                if self.exclude.match(segments, idx, ctx):
                    return MatchResult.empty_at(idx)

        n_matches = 0
        # Lazily track option counts only when max_times_per_element is set.
        max_times_per_element = self.max_times_per_element
        option_counter: Optional[dict[str, int]] = {} if max_times_per_element else None
        # Keep track of how far we've got.
        matched_idx = idx
        # The working index is to cover non-code elements which aren't
        # claimed yet, but we should conditionally claim if the next
        # match is successful.
        working_idx = idx
        matched: Optional[MatchResult] = None
        seg_len = len(segments)
        max_idx = seg_len  # What is the limit
        parse_mode = self.parse_mode
        is_strict = parse_mode == ParseMode.STRICT

        if parse_mode == ParseMode.GREEDY:
            max_idx = trim_to_terminator(
                segments,
                idx,
                terminators=(
                    # Only pass through the context terminators if not resetting.
                    self.terminators
                    if self.reset_terminators
                    else [*self.terminators, *parse_context.terminators]
                ),
                parse_context=parse_context,
            )

        working_segments = segments if max_idx == seg_len else segments[:max_idx]
        min_times = self.min_times
        max_times = self.max_times
        allow_gaps = self.allow_gaps
        cls_name = self.__class__.__name__

        while True:
            if n_matches >= min_times:
                if (
                    # Either nothing left to match...
                    matched_idx >= max_idx
                    # ...Or we've matched as many times as allowed.
                    or (max_times and n_matches >= max_times)
                ):
                    result = (
                        matched if matched is not None else MatchResult.empty_at(idx)
                    )
                    if is_strict:
                        return result
                    return _parse_mode_match_result(
                        segments,
                        result,
                        max_idx,
                        parse_mode,
                    )

            # Is there nothing left to match?
            if matched_idx >= max_idx:
                # Return unsuccessful as we didn't meet the hurdle.
                # The positive exhausted return is above.
                return MatchResult.empty_at(idx)

            if working_idx >= max_idx:
                available_options: SequenceType[Matchable] = ()
            else:
                available_options = self._prune_elements(
                    working_segments, working_idx, parse_context
                )

            if not available_options:
                result = (
                    matched
                    if matched is not None and n_matches >= min_times
                    else MatchResult.empty_at(idx)
                )
                if is_strict:
                    return result
                return _parse_mode_match_result(
                    segments,
                    result,
                    max_idx,
                    parse_mode,
                )

            with parse_context.deeper_match(
                name=cls_name,
                clear_terminators=self.reset_terminators,
                push_terminators=self.terminators,
            ) as ctx:
                match, matched_option = _longest_match_pruned(
                    working_segments,
                    available_options,
                    working_idx,
                    ctx,
                    max_idx,
                )

            # Did we fail to match?
            if matched_option is None:
                # If we haven't already met the hurdle rate, act as though
                # no match at all.
                result = (
                    matched
                    if matched is not None and n_matches >= min_times
                    else MatchResult.empty_at(idx)
                )
                if is_strict:
                    return result
                return _parse_mode_match_result(
                    segments,
                    result,
                    max_idx,
                    parse_mode,
                )

            # Update counts of each option in case we've hit limits.
            if option_counter is not None and max_times_per_element:
                matched_key = matched_option.cache_key()
                count = option_counter.get(matched_key, 0) + 1
                option_counter[matched_key] = count
                if count > max_times_per_element:
                    # Return the match so far, without the most recent match.
                    result = (
                        matched if matched is not None else MatchResult.empty_at(idx)
                    )
                    if is_strict:
                        return result
                    return _parse_mode_match_result(
                        segments,
                        result,
                        max_idx,
                        parse_mode,
                    )

            # If we haven't hit limits then consume and move on.
            matched = match if matched is None else matched.append(match)
            matched_idx = matched.matched_slice.stop
            parse_context.update_progress(matched_idx)
            n_matches += 1
            if matched_idx < max_idx and (not max_times or n_matches < max_times):
                working_idx = (
                    skip_start_index_forward_to_code(segments, matched_idx)
                    if allow_gaps
                    else matched_idx
                )
            else:
                working_idx = matched_idx
            # Continue around the loop...


class OneOf(AnyNumberOf):
    """Match any of the elements given once.

    If it matches multiple, it returns the longest, and if any are the same
    length it returns the first (unless we explicitly just match first).
    """

    def __init__(
        self,
        *args: Union[Matchable, str],
        exclude: Optional[Matchable] = None,
        terminators: SequenceType[Union[Matchable, str]] = (),
        reset_terminators: bool = False,
        allow_gaps: bool = True,
        optional: bool = False,
        parse_mode: ParseMode = ParseMode.STRICT,
    ) -> None:
        super().__init__(
            *args,
            max_times=1,
            min_times=1,
            exclude=exclude,
            terminators=terminators,
            reset_terminators=reset_terminators,
            allow_gaps=allow_gaps,
            optional=optional,
            parse_mode=parse_mode,
        )

    def match(
        self,
        segments: SequenceType["BaseSegment"],
        idx: int,
        parse_context: "ParseContext",
    ) -> MatchResult:
        """Match against any of the elements once."""
        if self.exclude:
            with parse_context.deeper_match(
                name=self.__class__.__name__ + "-Exclude"
            ) as ctx:
                if self.exclude.match(segments, idx, ctx):
                    return MatchResult.empty_at(idx)

        seg_len = len(segments)
        max_idx = seg_len
        parse_mode = self.parse_mode
        if parse_mode == ParseMode.GREEDY:
            max_idx = trim_to_terminator(
                segments,
                idx,
                terminators=(
                    self.terminators
                    if self.reset_terminators
                    else [*self.terminators, *parse_context.terminators]
                ),
                parse_context=parse_context,
            )

        if idx >= max_idx:
            return MatchResult.empty_at(idx)

        working_segments = segments if max_idx == seg_len else segments[:max_idx]
        available_options = self._prune_elements(working_segments, idx, parse_context)
        if not available_options:
            empty = MatchResult.empty_at(idx)
            if parse_mode == ParseMode.STRICT:
                return empty
            return _parse_mode_match_result(segments, empty, max_idx, parse_mode)

        with parse_context.deeper_match(
            name=self.__class__.__name__,
            clear_terminators=self.reset_terminators,
            push_terminators=self.terminators,
        ) as ctx:
            match, matched_option = _longest_match_pruned(
                working_segments,
                available_options,
                idx,
                ctx,
                max_idx,
            )

        if matched_option is None:
            if parse_mode == ParseMode.STRICT:
                return match
            return _parse_mode_match_result(segments, match, max_idx, parse_mode)

        parse_context.update_progress(match.matched_slice.stop)
        if parse_mode == ParseMode.STRICT:
            return match
        return _parse_mode_match_result(segments, match, max_idx, parse_mode)


class OptionallyBracketed(OneOf):
    """Hybrid of Bracketed and Sequence: allows brackets but they aren't required.

    NOTE: This class is greedy on brackets so if they *can* be claimed, then
    they will be.
    """

    def __init__(
        self,
        *args: Union[Matchable, str],
        exclude: Optional[Matchable] = None,
        terminators: SequenceType[Union[Matchable, str]] = (),
        reset_terminators: bool = False,
        optional: bool = False,
        parse_mode: ParseMode = ParseMode.STRICT,
    ) -> None:
        super().__init__(
            Bracketed(*args),
            # In the case that there is only one argument, no sequence is required.
            args[0] if len(args) == 1 else Sequence(*args),
            exclude=exclude,
            terminators=terminators,
            reset_terminators=reset_terminators,
            optional=optional,
            parse_mode=parse_mode,
        )


class AnySetOf(AnyNumberOf):
    """Match any number of the elements but each element can only be matched once."""

    def __init__(
        self,
        *args: Union[Matchable, str],
        max_times: Optional[int] = None,
        min_times: int = 0,
        exclude: Optional[Matchable] = None,
        terminators: SequenceType[Union[Matchable, str]] = (),
        reset_terminators: bool = False,
        allow_gaps: bool = True,
        optional: bool = False,
        parse_mode: ParseMode = ParseMode.STRICT,
    ) -> None:
        super().__init__(
            *args,
            max_times_per_element=1,
            max_times=max_times,
            min_times=min_times,
            exclude=exclude,
            terminators=terminators,
            reset_terminators=reset_terminators,
            allow_gaps=allow_gaps,
            optional=optional,
            parse_mode=parse_mode,
        )
