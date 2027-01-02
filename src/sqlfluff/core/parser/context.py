"""The parser context.

This mirrors some of the same design of the flask
context manager. https://flask.palletsprojects.com/en/1.1.x/

The context acts as a way of keeping track of state, references
to common configuration and dialects, logging and also the parse
and match depth of the current operation.
"""

import logging
import uuid
from collections import defaultdict
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from types import TracebackType
from typing import TYPE_CHECKING, Any, NoReturn, Optional

from tqdm import tqdm

from sqlfluff.core.config import progress_bar_configuration
from sqlfluff.core.errors import SQLParseBudgetError
from sqlfluff.core.plugin.host import is_main_process

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.config import FluffConfig
    from sqlfluff.core.dialects.base import Dialect
    from sqlfluff.core.parser.match_result import MatchResult
    from sqlfluff.core.parser.matchable import Matchable

# Get the parser logger
parser_logger = logging.getLogger("sqlfluff.parser")


class _DeeperMatchContext:
    """Lightweight context manager for :meth:`ParseContext.deeper_match`.

    Implemented as a ``__slots__`` class rather than ``@contextmanager`` to
    avoid generator frame allocation on the parser's hottest call path.
    """

    __slots__ = (
        "_ctx",
        "_name",
        "_clear_terminators",
        "_push_terminators",
        "_track_progress",
        "_saved_terminators",
        "_saved_track_progress",
        "_entered",
    )

    def __init__(
        self,
        ctx: "ParseContext",
        name: str,
        clear_terminators: bool,
        push_terminators: Optional[Sequence["Matchable"]],
        track_progress: Optional[bool],
    ) -> None:
        self._ctx = ctx
        self._name = name
        self._clear_terminators = clear_terminators
        self._push_terminators = push_terminators
        self._track_progress = track_progress
        self._saved_terminators: Optional[tuple["Matchable", ...]] = None
        self._saved_track_progress: Optional[bool] = None
        self._entered = False

    def __enter__(self) -> "ParseContext":
        if self._entered:
            raise RuntimeError("_DeeperMatchContext is not re-entrant")
        ctx = self._ctx
        next_depth = ctx.match_depth + 1
        if ctx.max_parse_depth > 0 and next_depth > ctx.max_parse_depth:
            raise SQLParseBudgetError(
                f"Maximum parse depth exceeded (limit {ctx.max_parse_depth}). "
                "This may indicate deeply nested SQL or a malicious input."
            )
        track_progress = self._track_progress
        if track_progress is not None:
            if track_progress:
                # We can't go from False to True. Raise an issue if not.
                assert ctx.track_progress is True, (
                    "Cannot set tracking from False to True"
                )
            else:
                self._saved_track_progress = ctx.track_progress
                ctx.track_progress = False
        ctx._match_stack.append(ctx.match_segment)
        ctx.match_segment = self._name
        ctx.match_depth = next_depth
        clear_terminators = self._clear_terminators
        push_terminators = self._push_terminators
        if clear_terminators or push_terminators:
            current = ctx.terminators
            if clear_terminators and current:
                ctx.terminators = tuple(push_terminators) if push_terminators else ()
                self._saved_terminators = current
            elif push_terminators:
                # Hot path: avoid list/tuple allocations when pushing a single
                # terminator or when all pushed terminators are already present.
                if len(push_terminators) == 1:
                    t = push_terminators[0]
                    if t not in current:
                        ctx.terminators = (*current, t)
                        self._saved_terminators = current
                else:
                    new_terms: Optional[list[Matchable]] = None
                    for terminator in push_terminators:
                        if terminator not in current and (
                            new_terms is None or terminator not in new_terms
                        ):
                            if new_terms is None:
                                new_terms = [terminator]
                            else:
                                new_terms.append(terminator)
                    if new_terms is not None:
                        ctx.terminators = current + tuple(new_terms)
                        self._saved_terminators = current
        self._entered = True
        return ctx

    def __exit__(
        self,
        exc_type: Optional[type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> None:
        ctx = self._ctx
        self._entered = False
        if self._saved_terminators is not None:
            ctx.terminators = self._saved_terminators
            self._saved_terminators = None
        ctx.match_depth -= 1
        ctx.match_segment = ctx._match_stack.pop()
        if self._saved_track_progress is not None:
            ctx.track_progress = self._saved_track_progress
            self._saved_track_progress = None


class ParseContext:
    """Object to handle the context at hand during parsing.

    Holds two tiers of references.
    1. Persistent config, like references to the dialect or
       the current verbosity and logger.
    2. Stack config, like the parse and match depth.

    The manipulation of the stack config is done using a context
    manager and layered config objects inside the context.

    NOTE: We use context managers here to avoid _copying_
    the context, just to mutate it safely. This is significantly
    more performant than the copy operation, but does require some
    care to use properly.

    When fetching elements from the context, we first look
    at the top level stack config object and the persistent
    config values (stored as attributes of the ParseContext
    itself).
    """

    __slots__ = (
        "dialect",
        "indentation_config",
        "_config",
        "max_parse_depth",
        "max_parse_nodes",
        "current_parse_nodes",
        "logger",
        "uuid",
        "_parse_cache",
        "parse_stats",
        "match_segment",
        "_match_stack",
        "_parse_stack",
        "match_depth",
        "parse_depth",
        "terminators",
        "_tqdm",
        "track_progress",
        "_current_char",
    )

    def __init__(
        self,
        dialect: "Dialect",
        max_parse_depth: int,
        max_parse_nodes: int = 0,
        indentation_config: Optional[dict[str, Any]] = None,
    ) -> None:
        """Initialize a new instance of the class.

        Args:
            dialect (Dialect): The dialect used for parsing.
            max_parse_depth (int): Maximum match depth; ``0`` to disable.
            max_parse_nodes (int): Maximum number of parse tree nodes; ``0`` to
                disable.
            indentation_config (Optional[dict[str, Any]], optional): The indentation
                configuration used by Indent and Dedent to control the intended
                indentation of certain features. Defaults to None.
        """
        self.dialect = dialect
        # Source settings for optional dialect policies before AST creation.
        # Directly constructed contexts need no source configuration.
        self._config: Optional["FluffConfig"] = None
        # Indentation config is used by Indent and Dedent and used to control
        # the intended indentation of certain features. Specifically it is
        # used in the Conditional grammar.
        self.indentation_config = indentation_config or {}
        self.max_parse_depth = max_parse_depth
        self.max_parse_nodes = max_parse_nodes
        self.current_parse_nodes = 0
        # This is the logger that child objects will latch onto.
        self.logger = parser_logger
        # A uuid for this parse context to enable cache invalidation
        self.uuid = uuid.uuid4()
        # A dict for parse caching. This is reset for each file,
        # but persists for the duration of an individual file parse.
        self._parse_cache: dict[tuple[Any, ...], "MatchResult"] = {}
        # A dictionary for keeping track of some statistics on parsing
        # for performance optimisation.
        # Focused around BaseGrammar._longest_trimmed_match().
        # Initialise only with "next_counts", the rest will be int
        # and are dealt with in .increment().
        self.parse_stats: dict[str, Any] = {"next_counts": defaultdict(int)}
        # The following attributes are only accessible via a copy
        # and not in the init method.
        # NOTE: We default to the name `File` which is not
        # particularly informative, does indicate the root segment.
        self.match_segment: str = "File"
        self._match_stack: list[str] = []
        self._parse_stack: list[str] = []
        self.match_depth = 0
        self.parse_depth = 0
        # self.terminators is a tuple to afford some level of isolation
        # and protection from edits to outside the context. This introduces
        # a little more overhead than a list, but we manage this by only
        # copying it when necessary.
        # NOTE: Includes inherited parent terminators.
        self.terminators: tuple["Matchable", ...] = ()
        # Value for holding a reference to the progress bar.
        self._tqdm: Optional[tqdm[NoReturn]] = None
        # Variable to store whether we're tracking progress. When looking
        # ahead to terminators or suchlike, we set this to False so as not
        # to confuse the progress bar.
        self.track_progress = True
        # The current character, to store where the progress bar is at.
        self._current_char = 0

    @classmethod
    def from_config(cls, config: "FluffConfig") -> "ParseContext":
        """Construct a `ParseContext` from a `FluffConfig`.

        Args:
            config (FluffConfig): The configuration object.

        Returns:
            ParseContext: The constructed ParseContext object.
        """
        dialect = config.get("dialect_obj")
        indentation_config = (
            dialect.get_root_segment().get_indentation_config(config)
            if dialect
            else config.get_section("indentation") or {}
        )
        try:
            indentation_config = {k: bool(v) for k, v in indentation_config.items()}
        except TypeError:  # pragma: no cover
            raise TypeError(
                "One of the configuration keys in the `indentation` section is not "
                "True or False: {!r}".format(indentation_config)
            )
        max_parse_depth = config.get("max_parse_depth")
        max_parse_nodes = config.get("max_parse_nodes")
        assert isinstance(max_parse_depth, int)
        assert isinstance(max_parse_nodes, int)
        context = cls(
            dialect=dialect,
            indentation_config=indentation_config,
            max_parse_depth=max_parse_depth,
            max_parse_nodes=max_parse_nodes,
        )
        context._config = config
        return context

    def increment_parse_nodes(self, count: int = 1) -> None:
        """Increment the number of materialized parse nodes.

        Args:
            count (int): Number of nodes to add to the current budget.
        """
        assert count >= 0
        self.current_parse_nodes += count
        if self.max_parse_nodes > 0 and self.current_parse_nodes > self.max_parse_nodes:
            raise SQLParseBudgetError(
                f"Maximum parse node count exceeded (limit {self.max_parse_nodes}). "
                "This may indicate unusually large SQL or a malicious input."
            )

    def seed_parse_nodes(self, count: int) -> None:
        """Seed the current node budget from an existing segment count."""
        self.increment_parse_nodes(count)

    def deeper_match(
        self,
        name: str,
        clear_terminators: bool = False,
        push_terminators: Optional[Sequence["Matchable"]] = None,
        track_progress: Optional[bool] = None,
    ) -> _DeeperMatchContext:
        """Increment match depth.

        Args:
            name (:obj:`str`): Name of segment we are starting to parse.
                NOTE: This value is entirely used for tracking and logging
                purposes.
            clear_terminators (:obj:`bool`, optional): Whether to force
                clear any inherited terminators. This is useful in structures
                like brackets, where outer terminators shouldn't apply while
                within. Terminators are stashed until we return back out of
                this context.
            push_terminators (:obj:`Sequence` of :obj:`Matchable`): Additional
                terminators to add to the environment while in this context.
            track_progress (:obj:`bool`, optional): Whether to pause progress
                tracking for deeper matches. This avoids having the linting
                progress bar jump forward when performing greedy matches on
                terminators.
        """
        return _DeeperMatchContext(
            self,
            name,
            clear_terminators,
            push_terminators,
            track_progress,
        )

    @contextmanager
    def progress_bar(self, last_char: int) -> Iterator["ParseContext"]:
        """Set up the progress bar (if it's not already set up).

        Args:
            last_char (:obj:`int`): The templated character position of the
                final segment in the sequence. This is usually populated
                from the end of `templated_slice` on the final segment.
                We require this on initialising the progress bar so that
                we know how far there is to go as we track progress through
                the file.
        """
        assert not self._tqdm, "Attempted to re-initialise progressbar."
        # Skip tqdm when disabled or inside a worker: tqdm.__new__ creates a
        # multiprocessing.RLock semaphore even when disable=True, which leaks
        # if a worker is terminated.
        if (
            progress_bar_configuration.disable_progress_bar is True
            or not is_main_process.get()
        ):
            yield self
            return

        self._tqdm = tqdm(
            # Progress is character by character in the *templated* file.
            total=last_char,
            desc="parsing",
            miniters=1,
            mininterval=0.2,
            disable=progress_bar_configuration.disable_progress_bar,
            leave=False,
        )

        try:
            yield self
        finally:
            self._tqdm.close()
            self._tqdm = None

    def update_progress(self, char_idx: int) -> None:
        """Update the progress bar if configured.

        If progress isn't configured, we do nothing.
        If `track_progress` is false we do nothing.
        """
        if not self._tqdm or not self.track_progress:
            return None
        if char_idx <= self._current_char:
            return None
        self._tqdm.update(char_idx - self._current_char)
        self._current_char = char_idx
        return None

    def stack(self) -> tuple[tuple[str, ...], tuple[str, ...]]:  # pragma: no cover
        """Return stacks as a tuples so that it can't be edited."""
        return tuple(self._parse_stack), tuple(self._match_stack)

    def check_parse_cache(
        self, loc_key: tuple[Any, ...], matcher_key: str
    ) -> Optional["MatchResult"]:
        """Check against the parse cache for a pre-existing match.

        If no match is found in the cache, this returns None.
        """
        return self._parse_cache.get((loc_key, matcher_key))

    def put_parse_cache(
        self, loc_key: tuple[Any, ...], matcher_key: str, match: "MatchResult"
    ) -> None:
        """Store a match in the cache for later retrieval."""
        self._parse_cache[(loc_key, matcher_key)] = match
