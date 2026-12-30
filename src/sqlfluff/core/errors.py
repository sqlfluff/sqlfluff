"""Errors - these are closely linked to what used to be called violations.

NOTE: The BaseException class, which ValueError inherits from, defines
a custom __reduce__() method for picking and unpickling exceptions.
For the SQLBaseError, and it's dependent classes, we define properties
of these exceptions which don't work well with that method, which is
why we redefine __reduce__() on each of these classes. Given the
circumstances in which they are called, they don't show up on coverage
tracking.

https://stackoverflow.com/questions/49715881/how-to-pickle-inherited-exceptions
"""

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Optional, Union, cast

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.parser import BaseSegment, PositionMarker
    from sqlfluff.core.rules import BaseRule, LintFix

    try:
        from sqlfluffrs import RsParseError, RsSQLLexerError
    except ImportError:
        ...


CheckTuple = tuple[str, int, int]
SerializedObject = dict[str, Union[str, int, bool, list["SerializedObject"]]]


def _extract_position(
    segment: Optional[Union["BaseSegment", "_ArenaAnchor", "_SerializedAnchor"]],
) -> dict[str, int]:
    """Return the source span, including the source of templated segments."""
    if segment:
        position = segment.pos_marker
        assert position
        return position.to_source_dict()
    return {}


class _SerializedAnchor:
    """Plain-data segment stand-in for IPC without ``BaseSegment`` or ``TemplatedFile``."""

    __slots__ = ("_source_dict", "_line_no", "_line_pos")

    def __init__(
        self,
        source_dict: dict[str, int],
        line_no: int = 0,
        line_pos: int = 0,
    ) -> None:
        self._source_dict = source_dict
        self._line_no = line_no
        self._line_pos = line_pos

    @property
    def pos_marker(self) -> "_SerializedAnchor":
        return self

    def source_position(self) -> tuple[int, int]:
        return (self._line_no, self._line_pos)

    def to_source_dict(self) -> dict[str, int]:
        return dict(self._source_dict)

    def __reduce__(
        self,
    ) -> tuple[type["_SerializedAnchor"], tuple[dict[str, int], int, int]]:
        return type(self), (self._source_dict, self._line_no, self._line_pos)

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, _SerializedAnchor):
            return False
        return (
            self._source_dict == other._source_dict
            and self._line_no == other._line_no
            and self._line_pos == other._line_pos
        )


class _SerializedRule:
    """Plain-data rule stand-in for IPC without pickling a ``BaseRule`` instance."""

    __slots__ = ("code", "name")

    def __init__(self, code: str, name: str) -> None:
        self.code = code
        self.name = name

    def __reduce__(self) -> tuple[type["_SerializedRule"], tuple[str, str]]:
        return type(self), (self.code, self.name)

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, _SerializedRule):
            return False
        return self.code == other.code and self.name == other.name


class _SerializedLintFix:
    """Plain-data ``LintFix`` stand-in for IPC without ``BaseSegment`` trees."""

    __slots__ = ("_dict",)

    def __init__(self, data: dict[str, Any]) -> None:
        self._dict = data

    def to_dict(self) -> dict[str, Any]:
        return dict(self._dict)

    def __reduce__(self) -> tuple[type["_SerializedLintFix"], tuple[dict[str, Any]]]:
        return type(self), (self._dict,)

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, _SerializedLintFix):
            return False
        return self._dict == other._dict

    def __repr__(self) -> str:
        return (
            f"<LintFix: {self._dict.get('type', '?')} {self._dict.get('edit', '')!r}>"
        )


class _ArenaAnchor:
    """Lightweight ``PositionMarker``-backed segment stand-in for arena violations."""

    __slots__ = ("pos_marker", "raw")
    source_fixes: tuple[Any, ...] = ()

    def __init__(self, pos_marker: "PositionMarker", raw: str = "") -> None:
        self.pos_marker = pos_marker
        self.raw = raw

    def __reduce__(
        self,
    ) -> tuple[type["_ArenaAnchor"], tuple["PositionMarker", str]]:
        return type(self), (self.pos_marker, self.raw)

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, _ArenaAnchor):
            return False
        return self.pos_marker == other.pos_marker and self.raw == other.raw


class _ArenaEdit:
    """Lightweight raw-only segment stand-in for unmaterialized ``LintFix.edit``."""

    __slots__ = ("raw",)
    source_fixes: tuple[Any, ...] = ()

    def __init__(self, raw: str) -> None:
        self.raw = raw

    def __reduce__(self) -> tuple[type["_ArenaEdit"], tuple[str]]:
        return type(self), (self.raw,)


class _ArenaLintFix:
    """Lightweight ``PositionMarker``-backed fix stand-in for arena violations.

    Mirrors ``LintFix.to_dict()`` and ``SQLLintError.source_signature()`` without
    materializing Python ``BaseSegment`` trees.
    """

    __slots__ = ("edit_type", "anchor", "_edit_raws")

    def __init__(
        self,
        edit_type: str,
        anchor: _ArenaAnchor,
        edit_raws: Optional[tuple[str, ...]] = None,
    ) -> None:
        self.edit_type = edit_type
        self.anchor = anchor
        self._edit_raws = edit_raws

    def __reduce__(
        self,
    ) -> tuple[
        type["_ArenaLintFix"],
        tuple[str, _ArenaAnchor, Optional[tuple[str, ...]]],
    ]:
        return type(self), (self.edit_type, self.anchor, self._edit_raws)

    @property
    def edit(self) -> Optional[list[_ArenaEdit]]:
        """Return lightweight raw-only edit stand-ins (or ``None`` for deletes)."""
        if self._edit_raws is None:
            return None
        return [_ArenaEdit(r) for r in self._edit_raws]

    def to_dict(self) -> dict[str, Any]:
        """Serialise this fix identically to ``LintFix.to_dict``."""
        _src_loc = self.anchor.pos_marker.to_source_dict()
        if self.edit_type == "delete":
            return {
                "type": self.edit_type,
                "edit": "",
                **_src_loc,
            }
        _edit = "".join(self._edit_raws) if self._edit_raws else ""
        if self.edit_type == "create_before":
            _src_loc["end_line_no"] = _src_loc["start_line_no"]
            _src_loc["end_line_pos"] = _src_loc["start_line_pos"]
            _src_loc["end_file_pos"] = _src_loc["start_file_pos"]
        elif self.edit_type == "create_after":
            _src_loc["start_line_no"] = _src_loc["end_line_no"]
            _src_loc["start_line_pos"] = _src_loc["end_line_pos"]
            _src_loc["start_file_pos"] = _src_loc["end_file_pos"]
        return {
            "type": self.edit_type,
            "edit": _edit,
            **_src_loc,
        }

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, _ArenaLintFix):
            return False
        return (
            self.edit_type == other.edit_type
            and self.anchor == other.anchor
            and self._edit_raws == other._edit_raws
        )

    def __repr__(self) -> str:
        detail = (
            "delete"
            if self.edit_type == "delete"
            else f"{''.join(self._edit_raws or ())!r}"
        )
        return f"<LintFix: {self.edit_type}@{self.anchor.pos_marker} {detail}>"


class SQLBaseError(ValueError):
    """Base Error Class for all violations."""

    _code: Optional[str] = None
    _name: Optional[str] = None
    _identifier = "base"
    _warning = False  # The default value for `warning`

    def __init__(
        self,
        description: Optional[str] = None,
        pos: Optional["PositionMarker"] = None,
        line_no: int = 0,
        line_pos: int = 0,
        ignore: bool = False,
        fatal: bool = False,
        warning: Optional[bool] = None,
    ) -> None:
        self.fatal = fatal
        self.ignore = ignore
        self.warning: bool = warning if warning is not None else self._warning
        self.description = description
        if pos:
            self.line_no, self.line_pos = pos.source_position()
        else:
            self.line_no = line_no
            self.line_pos = line_pos
        super().__init__(self.desc())

    def __eq__(self, other: Any) -> bool:
        """Errors compare equal if they are the same type and same content."""
        if not isinstance(other, self.__class__):
            return False
        return self.__dict__ == other.__dict__

    def __reduce__(
        self,
    ) -> tuple[type["SQLBaseError"], tuple[Any, ...]]:
        """Prepare the SQLBaseError for pickling."""
        return type(self), (
            self.description,
            None,
            self.line_no,
            self.line_pos,
            self.ignore,
            self.fatal,
            self.warning,
        )

    @property
    def fixable(self) -> bool:
        """Should this error be considered fixable?"""
        return False

    def rule_code(self) -> str:
        """Fetch the code of the rule which cause this error."""
        return self._code or "????"

    def rule_name(self) -> str:
        """Fetch the name of the rule which cause this error."""
        return self._name or "????"

    def desc(self) -> str:
        """Fetch a description of this violation."""
        if self.description:
            return self.description

        return self.__class__.__name__  # pragma: no cover

    def to_dict(self) -> SerializedObject:
        """Return a dict of properties.

        This is useful in the API for outputting violations.
        """
        return {
            "start_line_no": self.line_no,
            "start_line_pos": self.line_pos,
            "code": self.rule_code(),
            "description": self.desc(),
            "name": getattr(self, "rule").name if hasattr(self, "rule") else "",
            "warning": self.warning,
        }

    def check_tuple(self) -> CheckTuple:
        """Get a tuple representing this error. Mostly for testing."""
        return (
            self.rule_code(),
            self.line_no,
            self.line_pos,
        )

    def source_signature(self) -> tuple[Any, ...]:
        """Return hashable source signature for deduplication."""
        return (self.check_tuple(), self.desc())

    def ignore_if_in(self, ignore_iterable: list[str]) -> None:
        """Ignore this violation if it matches the iterable."""
        if self._identifier in ignore_iterable:
            self.ignore = True

    def warning_if_in(self, warning_iterable: list[str]) -> None:
        """Warning only for this violation if it matches the iterable.

        Designed for rule codes so works with L001, LL0X but also TMP or PRS
        for templating and parsing errors.

        Args:
            warning_iterable (list[str]): A list of strings representing the warning
                codes to check.

        Returns:
            None
        """
        if self.rule_code() in warning_iterable or self.rule_name() in warning_iterable:
            self.warning = True


class SQLTemplaterError(SQLBaseError):
    """An error which occurred during templating.

    Args:
        pos (:obj:`PosMarker`, optional): The position which the error
            occurred at.

    """

    _code = "TMP"
    _identifier = "templating"


class SQLFluffSkipFile(RuntimeError):
    """Signal a skipped file and carry its logging preference back to the caller."""

    def __init__(self, *args: Any, warn: bool = True) -> None:
        super().__init__(*args)
        self.warn = warn

    def log(self, logger: logging.Logger) -> None:
        """Report the skip using the setting from the file that was skipped."""
        logger.log(logging.WARNING if self.warn else logging.DEBUG, "%s", self)


class SQLLexError(SQLBaseError):
    """An error which occurred during lexing.

    Args:
        pos (:obj:`PosMarker`, optional): The position which the error
            occurred at.

    """

    _code = "LXR"
    _identifier = "lexing"

    @classmethod
    def from_rs_error(cls, rs_error: "RsSQLLexerError") -> "SQLLexError":
        """Create a SQLLexError from a RsSQLLexerError."""
        return cls(
            description=rs_error.desc,
            line_no=rs_error.line_no,
            line_pos=rs_error.line_pos,
            ignore=rs_error.ignore,
            fatal=rs_error.fatal,
            warning=rs_error.warning,
        )


class SQLParseError(SQLBaseError):
    """An error which occurred during parsing.

    Args:
        segment (:obj:`BaseSegment`, optional): The segment which is relevant
            for the failure in parsing. This is likely to be a subclass of
            `BaseSegment` rather than the parent class itself. This is mostly
            used for logging and for referencing position.

    """

    _code = "PRS"
    _identifier = "parsing"

    def __init__(
        self,
        description: Optional[str] = None,
        segment: Optional[Union["BaseSegment", _ArenaAnchor]] = None,
        line_no: int = 0,
        line_pos: int = 0,
        ignore: bool = False,
        fatal: bool = False,
        warning: Optional[bool] = None,
    ) -> None:
        # Store the segment on creation - we might need it later
        self.segment: Optional[Union["BaseSegment", _ArenaAnchor]] = segment
        super().__init__(
            description=description,
            pos=segment.pos_marker if segment else None,
            line_no=line_no,
            line_pos=line_pos,
            ignore=ignore,
            fatal=fatal,
            warning=warning,
        )

    @classmethod
    def from_rs_parse_error(
        cls,
        rs_error: "RsParseError",
        segments: tuple["BaseSegment", ...],
    ) -> "SQLParseError":
        """Convert a Rust RsParseError to SQLParseError.

        Args:
            rs_error: The RsParseError exception from Rust parser
            segments: The segment array being parsed

        Returns:
            SQLParseError with position information extracted from rs_error
        """
        error_msg = str(rs_error)
        error_pos = int(getattr(rs_error, "pos", 0) or 0)
        error_segment: Optional["BaseSegment"] = (
            segments[error_pos] if 0 <= error_pos < len(segments) else None
        )

        return cls(
            description=error_msg,
            segment=error_segment,
        )

    def __reduce__(
        self,
    ) -> tuple[type["SQLParseError"], tuple[Any, ...]]:
        """Prepare the SQLParseError for pickling."""
        return type(self), (
            self.description,
            self.segment,
            self.line_no,
            self.line_pos,
            self.ignore,
            self.fatal,
            self.warning,
        )

    def to_dict(self) -> SerializedObject:
        """Return a dict of properties.

        This is useful in the API for outputting violations.

        For parsing errors we additionally add the length of the unparsable segment.
        """
        _base_dict = super().to_dict()
        _base_dict.update(
            **_extract_position(self.segment),
        )
        return _base_dict


class SQLParseBudgetError(SQLParseError):
    """An error raised when a parser safety budget is exceeded.

    Used for ``max_parse_nodes``, ``max_parse_depth``, and
    ``rust_parser_max_iterations`` limits so callers and ``ignore = parsing``
    can distinguish budget exhaustion from ordinary SQL syntax errors.
    """

    _code = "PRS"
    _identifier = "parse_budget"

    # How each limit's message starts. The Rust parser reports these as plain
    # strings, so the start of the message is all we have to tell them apart.
    _message_prefixes = (
        "Maximum parse node count exceeded",
        "Maximum parse depth exceeded",
        "Parser exceeded maximum iteration limit (",
    )

    @classmethod
    def matches(cls, description: str) -> bool:
        """Return True if an error message comes from a parser safety budget."""
        return description.startswith(cls._message_prefixes)


class SQLLintError(SQLBaseError):
    """An error which occurred during linting.

    In particular we reference the rule here to do extended logging based on
    the rule in question which caused the fail.

    Args:
        segment (:obj:`BaseSegment`, optional): The segment which is relevant
            for the failure in parsing. This is likely to be a subclass of
            `BaseSegment` rather than the parent class itself. This is mostly
            used for logging and for referencing position.

    """

    _identifier = "linting"

    def __init__(
        self,
        description: str,
        segment: Union["BaseSegment", _ArenaAnchor],
        rule: "BaseRule",
        fixes: Optional[Sequence[Union["LintFix", _ArenaLintFix]]] = None,
        ignore: bool = False,
        fatal: bool = False,
        warning: Optional[bool] = None,
        defer_to_fix: bool = False,
    ) -> None:
        self.segment: Union["BaseSegment", _ArenaAnchor] = segment
        self.rule = rule
        self.fixes: list[Union["LintFix", _ArenaLintFix]] = list(fixes) if fixes else []
        self.defer_to_fix = defer_to_fix
        super().__init__(
            description=description,
            pos=segment.pos_marker if segment else None,
            ignore=ignore,
            fatal=fatal,
            warning=warning,
        )

    def strip_for_ipc(self) -> "SQLLintError":
        """Return a copy with plain-data stand-ins for ``segment``, ``rule``, and ``fixes``.

        Used at the multiprocessing worker boundary when the main process only
        needs reporting/serialization metadata (``line_no``, ``rule_code()``,
        ``fixable``, ``to_dict()``) and not AST segments or ``BaseRule`` instances.
        """
        segment: Any
        if (
            self.segment is None
            or isinstance(self.segment, _SerializedAnchor)
            or self.segment.pos_marker is None
        ):
            segment = self.segment
        else:
            segment = _SerializedAnchor(
                _extract_position(self.segment),
                line_no=self.line_no,
                line_pos=self.line_pos,
            )
        rule: Any = (
            self.rule
            if isinstance(self.rule, _SerializedRule)
            else _SerializedRule(self.rule.code, self.rule.name)
        )
        fixes: list[Any] = [
            f if isinstance(f, _SerializedLintFix) else _SerializedLintFix(f.to_dict())
            for f in self.fixes
        ]
        stripped = type(self)(
            description=self.description or "",
            segment=cast(Union["BaseSegment", _ArenaAnchor], segment),
            rule=cast("BaseRule", rule),
            fixes=cast(Sequence[Union["LintFix", _ArenaLintFix]], fixes),
            ignore=self.ignore,
            fatal=self.fatal,
            warning=self.warning,
        )
        stripped.defer_to_fix = self.defer_to_fix
        return stripped

    def __reduce__(
        self,
    ) -> tuple[type["SQLLintError"], tuple[Any, ...]]:
        """Prepare the SQLLintError for pickling.

        `defer_to_fix` is only passed when it is set, so a subclass which
        keeps the older seven argument `__init__` still unpickles.
        """
        args: tuple[Any, ...] = (
            self.description,
            self.segment,
            self.rule,
            self.fixes,
            self.ignore,
            self.fatal,
            self.warning,
        )
        if self.defer_to_fix:
            args += (self.defer_to_fix,)
        return type(self), args

    def to_dict(self) -> SerializedObject:
        """Return a dict of properties.

        This is useful in the API for outputting violations.

        For linting errors we additionally add details of any fixes.
        """
        _base_dict = super().to_dict()
        _base_dict.update(
            fixes=[fix.to_dict() for fix in self.fixes],
            **_extract_position(self.segment),
        )
        return _base_dict

    @property
    def fixable(self) -> bool:
        """Should this error be considered fixable?"""
        if self.fixes:
            return True
        return False

    def rule_code(self) -> str:
        """Fetch the code of the rule which cause this error."""
        return self.rule.code

    def rule_name(self) -> str:
        """Fetch the name of the rule which cause this error."""
        return self.rule.name

    def source_signature(self) -> tuple[Any, ...]:
        """Return hashable source signature for deduplication.

        For linting errors we need to dedupe on more than just location and
        description, we also need to check the edits potentially made, both
        in the templated file but also in the source.
        """
        fix_raws = tuple(
            (
                f._edit_raws
                if isinstance(f, _ArenaLintFix)
                else (
                    (f._dict.get("edit", ""),)
                    if isinstance(f, _SerializedLintFix)
                    else (tuple(e.raw for e in f.edit) if f.edit else None)
                )
            )
            for f in self.fixes
        )
        _source_fixes: list[tuple[str, int, int]] = []
        for fix in self.fixes:
            if isinstance(fix, (_ArenaLintFix, _SerializedLintFix)) or not fix.edit:
                continue
            for edit in fix.edit:
                for source_edit in edit.source_fixes:
                    # NOTE: It's important that we don't dedupe on the
                    # templated slice for the source fix, because that will
                    # be different for different locations in any loop.
                    _source_fixes.append(
                        (
                            source_edit.edit,
                            source_edit.source_slice.start,
                            source_edit.source_slice.stop,
                        )
                    )
        return (self.check_tuple(), self.description, fix_raws, tuple(_source_fixes))

    def __repr__(self) -> str:
        return "<SQLLintError: rule {} pos:{!r}, #fixes: {}, description: {}>".format(
            self.rule_code(),
            (self.line_no, self.line_pos),
            len(self.fixes),
            self.description,
        )


class _SQLRuleError(SQLLintError):
    """An internal rule failure, retained even when its anchor is templated."""


class SQLUnusedNoQaWarning(SQLBaseError):
    """A warning about an unused noqa directive."""

    _code = "NOQA"
    _identifier = "noqa"
    _warning = True


class SQLFluffUserError(ValueError):
    """An error which should be fed back to the user."""
