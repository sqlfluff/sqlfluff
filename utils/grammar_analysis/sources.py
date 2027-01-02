"""Record where expanded grammar matchers and their arguments came from."""

import ast
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from inspect import getframeinfo
from pathlib import Path
from types import FrameType

from sqlfluff.core.parser.grammar import Delimited, OptionallyBracketed, Ref
from sqlfluff.core.parser.grammar.base import BaseGrammar
from sqlfluff.core.parser.matchable import Matchable
from sqlfluff.core.parser.parsers import BaseParser
from utils.grammar_analysis.structure import positional_children

_REPO_ROOT = Path(__file__).resolve().parents[2]
_GRAMMAR_INIT = getattr(BaseGrammar.__init__, "__code__", None)
_PARSER_INIT = getattr(BaseParser.__init__, "__code__", None)
_GRAMMAR_COPY = getattr(BaseGrammar.copy, "__code__", None)
_REF_KEYWORD = getattr(Ref.keyword, "__code__", None)


@dataclass(frozen=True)
class SourceLocation:
    """An inclusive one-based line range in a repository-relative source file."""

    file: str
    line: int
    end_line: int | None = None

    @classmethod
    def from_node(cls, file: str, node: ast.expr) -> "SourceLocation":
        """Get the range of a Python expression."""
        return cls(file, node.lineno, node.end_lineno)


@dataclass(frozen=True)
class KeywordShorthand:
    """An explicit keyword reference in a position that accepts a string."""

    field: str
    keyword: str
    source: SourceLocation


def _explicit_keyword(
    file: str, expression: ast.expr | None, field: str = ""
) -> KeywordShorthand | None:
    if not (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Attribute)
        and isinstance(expression.func.value, ast.Name)
        and expression.func.value.id == "Ref"
        and expression.func.attr == "keyword"
    ):
        return None
    if len(expression.args) == 1 and not expression.keywords:
        argument = expression.args[0]
    elif (
        not expression.args
        and len(expression.keywords) == 1
        and expression.keywords[0].arg == "keyword"
    ):
        argument = expression.keywords[0].value
    else:
        return None
    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
        return KeywordShorthand(
            field, argument.value, SourceLocation.from_node(file, expression)
        )
    return None


def _literal_items(expression: ast.expr | None) -> list[ast.expr]:
    if isinstance(expression, (ast.List, ast.Tuple)) and not any(
        isinstance(item, ast.Starred) for item in expression.elts
    ):
        return expression.elts
    return []


@dataclass
class _MatcherSource:
    # Keep the matcher alive so its identity cannot be reused during loading.
    matcher: Matchable
    location: SourceLocation | None
    arguments: dict[int, SourceLocation] = field(default_factory=dict)
    copied_from: BaseGrammar | None = None
    keyword_shorthands: tuple[KeywordShorthand, ...] = ()


class GrammarSources:
    """Trace grammar provenance while the dialect modules execute."""

    def __init__(
        self, source_directory: Path | None = None, *, root: Path = _REPO_ROOT
    ) -> None:
        self._root = root.resolve()
        self._source_directory = (
            source_directory or self._root / "src/sqlfluff/dialects"
        ).resolve()
        self._files: dict[str, str | None] = {}
        self._matchers: dict[int, _MatcherSource] = {}
        self._calls: dict[str, dict[tuple[int, str], list[ast.Call]]] = {}

    @contextmanager
    def capture(self) -> Iterator[None]:
        """Record sources during loading while leaving an active profiler alone."""
        if sys.getprofile() is not None:
            yield
            return
        sys.setprofile(self._profile)
        try:
            yield
        finally:
            sys.setprofile(None)

    def child_location(self, parent: Matchable, index: int) -> SourceLocation | None:
        """Prefer the argument's use site, falling back to its construction site."""
        parent_source = self._matchers.get(id(parent))
        if parent_source and index in parent_source.arguments:
            return parent_source.arguments[index]
        elements = positional_children(parent)
        child = elements[index]
        child_source = self._matchers.get(id(child))
        if child_source is None or child_source.location is None:
            return None
        # A shared matcher can be used on multiple lines. Its construction
        # site alone cannot identify which occurrence the finding refers to.
        for sibling_index, sibling in enumerate(elements):
            if sibling_index == index:
                continue
            sibling_source = self._matchers.get(id(sibling))
            if sibling is child or (
                child_source.copied_from is not None
                and sibling_source is not None
                and sibling_source.copied_from is child_source.copied_from
            ):
                return None
        return child_source.location

    def location(self, matcher: Matchable) -> SourceLocation | None:
        """Return the range of the containing matcher expression, if tracked."""
        source = self._matchers.get(id(matcher))
        return source.location if source else None

    def keyword_shorthands(self, matcher: Matchable) -> tuple[KeywordShorthand, ...]:
        """Return keyword calls that can be written as plain strings."""
        source = self._matchers.get(id(matcher))
        return source.keyword_shorthands if source else ()

    def _record_keyword_arguments(
        self, file: str, expressions: Sequence[ast.expr], matchers: Sequence[Matchable]
    ) -> None:
        if len(expressions) != len(matchers):
            return
        for expression, matcher in zip(expressions, matchers):
            source = self._matchers.get(id(matcher))
            if source and isinstance(matcher, Ref):
                if shorthand := _explicit_keyword(file, expression):
                    source.keyword_shorthands = (shorthand,)

    def _location(self, frame: FrameType | None) -> SourceLocation | None:
        if frame is None:
            return None
        filename = frame.f_code.co_filename
        if filename not in self._files:
            path = Path(filename).resolve()
            self._files[filename] = (
                path.relative_to(self._root).as_posix()
                if path.is_relative_to(self._source_directory)
                and path.is_relative_to(self._root)
                else None
            )
        file = self._files[filename]
        return SourceLocation(file, frame.f_lineno) if file else None

    def _call(
        self, location: SourceLocation, name: str, caller: FrameType | None
    ) -> ast.Call | None:
        if location.file not in self._calls:
            calls: dict[tuple[int, str], list[ast.Call]] = {}
            path = self._root / location.file
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except (OSError, SyntaxError, UnicodeError):
                self._calls[location.file] = calls
                return None
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name):
                        callee = node.func.id
                    elif isinstance(node.func, ast.Attribute):
                        callee = node.func.attr
                    else:
                        continue
                    # For chained calls, Python 3.10 reports the start of the
                    # whole expression. Newer versions point at the method.
                    line = node.lineno
                    if sys.version_info >= (3, 11) and node.func.end_lineno is not None:
                        line = node.func.end_lineno
                    calls.setdefault((line, callee), []).append(node)
            self._calls[location.file] = calls
        matches = self._calls[location.file].get((location.line, name), [])
        if len(matches) == 1:
            return matches[0]
        if not matches or caller is None:
            return None
        # Multiple calls can share a line. Python 3.11+ exposes the end
        # position of the executing call, which distinguishes them.
        positions = getattr(getframeinfo(caller, context=0), "positions", None)
        if positions is None:
            return None
        return next(
            (
                node
                for node in matches
                if (node.end_lineno, node.end_col_offset)
                == (positions.end_lineno, positions.end_col_offset)
            ),
            None,
        )

    def _record_constructor(self, frame: FrameType, matcher: Matchable) -> None:
        caller = frame.f_back
        # Walk through super().__init__() calls on this matcher only. Calls on
        # internally generated matchers have no dialect call site of their own.
        while (
            caller
            and caller.f_code.co_name == "__init__"
            and caller.f_locals.get("self") is matcher
        ):
            caller = caller.f_back
        if caller and caller.f_code is _REF_KEYWORD:
            caller = caller.f_back
        location = self._location(caller)
        if location is None:
            return

        source = _MatcherSource(matcher, location)
        self._matchers[id(matcher)] = source
        if not isinstance(matcher, BaseGrammar):
            return
        call = self._call(location, type(matcher).__name__, caller)
        if call is None:
            return
        source.location = SourceLocation.from_node(location.file, call)
        if not any(isinstance(arg, ast.Starred) for arg in call.args):
            if isinstance(matcher, OptionallyBracketed):
                # The generated bracketed branch preserves the original arguments.
                elements = positional_children(matcher._elements[0])
            else:
                elements = matcher._elements
            self._record_keyword_arguments(location.file, call.args, elements)
            if not isinstance(matcher, OptionallyBracketed) and len(call.args) == len(
                elements
            ):
                source.arguments = {
                    index: SourceLocation.from_node(location.file, arg)
                    for index, arg in enumerate(call.args)
                }
        for keyword in call.keywords:
            if keyword.arg == "terminators":
                self._record_keyword_arguments(
                    location.file, _literal_items(keyword.value), matcher.terminators
                )
            elif keyword.arg == "delimiter" and isinstance(matcher, Delimited):
                self._record_keyword_arguments(
                    location.file, [keyword.value], [matcher.delimiter]
                )

    def _record_copy(
        self, frame: FrameType, original: BaseGrammar, result: BaseGrammar
    ) -> None:
        original_source = self._matchers.get(id(original))
        location = self._location(frame.f_back)
        if original_source is None and location is None:
            # An implicit keyword reference can have a location on its parent
            # argument without having its own constructor location.
            self._matchers[id(result)] = _MatcherSource(
                result, location=None, copied_from=original
            )
            return

        # BaseGrammar.copy() clones nested grammars, then inserts or removes
        # alternatives. Match surviving children by identity rather than index.
        original_ids = [id(child) for child in original._elements]
        original_counts = Counter(original_ids)
        original_arguments = {
            child_id: original_source.arguments[index]
            for index, child_id in enumerate(original_ids)
            if original_source
            and original_counts[child_id] == 1
            and index in original_source.arguments
        }
        # Older parser versions already supply matchers as `insert` without
        # normalisation. The review workflow also scans those versions.
        inserted = frame.f_locals.get("resolved_insert", frame.f_locals.get("insert"))
        inserted = inserted or ()
        inserted_counts = Counter(map(id, inserted))
        inserted_arguments: dict[int, SourceLocation] = {}
        shorthands = list(original_source.keyword_shorthands if original_source else ())
        if location:
            call = self._call(location, "copy", frame.f_back)
            if call:
                location = SourceLocation.from_node(location.file, call)
                arguments = {}
                if not any(isinstance(arg, ast.Starred) for arg in call.args):
                    arguments.update(
                        zip(
                            ("insert", "at", "before", "remove", "terminators"),
                            call.args,
                        )
                    )
                arguments.update(
                    (keyword.arg, keyword.value)
                    for keyword in call.keywords
                    if keyword.arg is not None
                )
                insertion = arguments.get("insert")
                if isinstance(insertion, ast.Constant) and isinstance(
                    insertion.value, str
                ):
                    items = [insertion]
                else:
                    items = _literal_items(insertion)
                if len(items) == len(inserted):
                    self._record_keyword_arguments(location.file, items, inserted)
                    for child, item in zip(inserted, items):
                        if inserted_counts[id(child)] == 1:
                            inserted_arguments[id(child)] = SourceLocation.from_node(
                                location.file, item
                            )
                terminators = _literal_items(arguments.get("terminators"))
                if terminators:
                    self._record_keyword_arguments(
                        location.file,
                        terminators,
                        result.terminators[-len(terminators) :],
                    )
                if shorthand := _explicit_keyword(
                    location.file, arguments.get("before"), "before"
                ):
                    shorthands.append(shorthand)
                for index, item in enumerate(_literal_items(arguments.get("remove"))):
                    if shorthand := _explicit_keyword(
                        location.file, item, f"remove[{index}]"
                    ):
                        shorthands.append(shorthand)

        source = _MatcherSource(
            result,
            location or (original_source.location if original_source else None),
            copied_from=original,
            keyword_shorthands=tuple(shorthands),
        )
        for index, child in enumerate(result._elements):
            child_id = id(child)
            child_source = self._matchers.get(id(child))
            original_id = (
                id(child_source.copied_from)
                if child_source is not None and child_source.copied_from is not None
                else None
            )
            if child_id in inserted_counts:
                if child_id in inserted_arguments:
                    source.arguments[index] = inserted_arguments[child_id]
            elif child_id in original_arguments:
                source.arguments[index] = original_arguments[child_id]
            elif original_id is not None and original_id in original_arguments:
                source.arguments[index] = original_arguments[original_id]
        self._matchers[id(result)] = source

    def _profile(self, frame: FrameType, event: str, result: object) -> None:
        if event != "return":
            return
        code = frame.f_code
        if code in (_GRAMMAR_INIT, _PARSER_INIT):
            self._record_constructor(frame, frame.f_locals["self"])
        elif code is _GRAMMAR_COPY and isinstance(result, BaseGrammar):
            self._record_copy(frame, frame.f_locals["self"], result)
