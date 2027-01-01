"""Defines small container classes to hold intermediate results during linting."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple, Optional, Union

from sqlfluff.core.config import FluffConfig
from sqlfluff.core.errors import (
    SQLBaseError,
    SQLLexError,
    SQLParseError,
    SQLTemplaterError,
)
from sqlfluff.core.parser.segments.base import BaseSegment
from sqlfluff.core.templaters import TemplatedFile


class RuleTuple(NamedTuple):
    """Rule Tuple object for describing rules."""

    code: str
    name: str
    description: str
    groups: tuple[str, ...]
    aliases: tuple[str, ...]


class RenderedFile(NamedTuple):
    """An object to store the result of a templated file/string.

    This is notable as it's the intermediate state between what happens
    in the main process and the child processes when running in parallel mode.
    """

    templated_variants: list[TemplatedFile]
    templater_violations: list[SQLTemplaterError]
    config: FluffConfig
    time_dict: dict[str, float]
    fname: str
    encoding: str
    source_str: str


class DeferredRenderTask(NamedTuple):
    """A minimal task packet sent to workers when templating is deferred.

    Instead of templating in the main process and shipping the full
    RenderedFile (~200 KB) across the IPC boundary, we ship only the
    filename and let the worker call render_file itself. Each worker
    gets the root config once, when the pool starts.
    """

    fname: str
    fix: bool


@dataclass
class ParsedVariant:
    """An object to store the result of parsing a single TemplatedFile.

    Supports lazy materialization of ``tree`` from a Rust ``RsTree`` arena so
    pure-Rust lint passes can avoid constructing Python ``BaseSegment`` trees
    until needed (Model A on-demand interop).
    """

    templated_file: TemplatedFile
    _tree: Optional[BaseSegment]
    lexing_violations: list[SQLLexError]
    parsing_violations: list[SQLParseError]
    _rs_tree: Optional[Any] = None
    _materialize_tree: Optional[Callable[[Any], BaseSegment]] = None

    def __init__(
        self,
        templated_file: TemplatedFile,
        tree: Optional[BaseSegment],
        lexing_violations: list[SQLLexError],
        parsing_violations: list[SQLParseError],
        *,
        rs_tree: Optional[Any] = None,
        materialize_tree: Optional[Callable[[Any], BaseSegment]] = None,
    ) -> None:
        self.templated_file = templated_file
        self._tree = tree
        self.lexing_violations = lexing_violations
        self.parsing_violations = parsing_violations
        self._rs_tree = rs_tree
        self._materialize_tree = materialize_tree

    def has_tree(self) -> bool:
        """Return True if a parsed tree (materialized or lazy arena) exists."""
        return self._tree is not None or self._rs_tree is not None

    @property
    def tree(self) -> Optional[BaseSegment]:
        """Return the Python ``BaseSegment`` tree, materializing lazily if needed."""
        if (
            self._tree is None
            and self._rs_tree is not None
            and self._materialize_tree is not None
        ):
            self._tree = self._materialize_tree(self._rs_tree)
        return self._tree

    def violations(self) -> list[Union[SQLLexError, SQLParseError]]:
        """Returns the combined lexing and parsing violations for this variant."""
        return [*self.lexing_violations, *self.parsing_violations]


class ParsedString(NamedTuple):
    """An object to store the result of parsing a string.

    Args:
        parsed_variants (:obj:`list` of :obj:`ParsedVariant`): The parsed
            variants of this file. Empty if parsing or templating failed.
        templating_violations (:obj:`list` of :obj:`SQLTemplaterError`):
            Any violations raised during the templating phase. Any violations
            raised during lexing or parsing can be found in the
            `parsed_variants`, or accessed using the `.violations()` method
            which combines all the violations.
        time_dict (:obj:`dict`): Contains timings for how long each step
            took in the process.
        config (:obj:`FluffConfig`): The active config for this file,
            including any parsed in-file directives.
        fname (str): The name of the file. Used mostly for user feedback.
        source_str (str): The raw content of the source file.
    """

    parsed_variants: list[ParsedVariant]
    templating_violations: list[SQLTemplaterError]
    time_dict: dict[str, Any]
    config: FluffConfig
    fname: str
    source_str: str

    @property
    def violations(self) -> list[SQLBaseError]:
        """Returns the combination of violations for this variant.

        NOTE: This is implemented as a property for backward compatibility.
        """
        root_variant = self.root_variant()
        if root_variant:
            return [*self.templating_violations, *root_variant.violations()]
        return [
            *self.templating_violations,
            *(v for variant in self.parsed_variants for v in variant.violations()),
        ]

    def root_variant(self) -> Optional[ParsedVariant]:
        """Returns the root variant if successfully parsed, otherwise None."""
        if not self.parsed_variants:
            # In the case of a fatal templating error, there will be no valid
            # variants. Return None.
            return None
        root_variant = self.parsed_variants[0]
        if not root_variant.has_tree():
            # In the case of a parsing fail, there will be a variant, but it will
            # have failed to parse and so will have a null tree. Count this as
            # an inappropriate variant to return, so return None.
            return None
        return root_variant

    @property
    def tree(self) -> BaseSegment:
        """Return the main variant tree.

        NOTE: This method is primarily for testing convenience and therefore
        asserts that parsing has been successful. If this isn't appropriate
        for the given use case, then don't use this property.
        """
        assert self.parsed_variants, "No successfully parsed variants."
        root_variant = self.parsed_variants[0]
        assert root_variant.tree, "Root variant not successfully parsed."
        return root_variant.tree
