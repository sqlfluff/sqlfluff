"""Implements the PositionMarker class.

This class is a construct to keep track of positions within a file.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Optional

from sqlfluff.core.helpers.slice import zero_slice

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.templaters import TemplatedFile
    from sqlfluffrs import RsPositionMarker


@dataclass(frozen=True)
class PositionMarker:
    """A reference to a position in a file.

    Things to note:
        - This combines the previous functionality of FilePositionMarker
          and EnrichedFilePositionMarker. Additionally it contains a reference
          to the original templated file.
        - It no longer explicitly stores a line number or line position in the
          source or template. This is extrapolated from the templated file as required.
        - Positions in the source and template are with slices and therefore identify
          ranges.
        - Positions within the fixed file are identified with a line number and line
          position, which identify a point.
        - Arithmetic comparisons are on the location in the fixed file.
    """

    source_slice: slice
    templated_slice: slice
    templated_file: "TemplatedFile"
    # If not set, these will be initialised in __init__.
    working_line_no: int = -1
    working_line_pos: int = -1

    def __init__(
        self,
        source_slice: slice,
        templated_slice: slice,
        templated_file: "TemplatedFile",
        working_line_no: int = -1,
        working_line_pos: int = -1,
    ) -> None:
        if working_line_no == -1 or working_line_pos == -1:
            working_line_no, working_line_pos = templated_file.get_line_pos_of_char_pos(
                templated_slice.start, source=False
            )
        # Write straight into __dict__ to avoid five object.__setattr__ calls
        # per instance on the frozen dataclass while keeping it immutable after
        # construction.
        d = self.__dict__
        d["source_slice"] = source_slice
        d["templated_slice"] = templated_slice
        d["templated_file"] = templated_file
        d["working_line_no"] = working_line_no
        d["working_line_pos"] = working_line_pos

    def __str__(self) -> str:
        return self.to_source_string()

    def __gt__(self, other: "PositionMarker") -> bool:
        return self.working_line_no > other.working_line_no or (
            self.working_line_no == other.working_line_no
            and self.working_line_pos > other.working_line_pos
        )

    def __lt__(self, other: "PositionMarker") -> bool:
        return self.working_line_no < other.working_line_no or (
            self.working_line_no == other.working_line_no
            and self.working_line_pos < other.working_line_pos
        )

    def __ge__(self, other: "PositionMarker") -> bool:
        return self.working_line_no > other.working_line_no or (
            self.working_line_no == other.working_line_no
            and self.working_line_pos >= other.working_line_pos
        )

    def __le__(self, other: "PositionMarker") -> bool:
        return self.working_line_no < other.working_line_no or (
            self.working_line_no == other.working_line_no
            and self.working_line_pos <= other.working_line_pos
        )

    def __eq__(self, other: Any) -> bool:
        if other is self:
            return True
        if not isinstance(other, PositionMarker):
            return False  # pragma: no cover
        return (
            self.working_line_no == other.working_line_no
            and self.working_line_pos == other.working_line_pos
        )

    @property
    def working_loc(self) -> tuple[int, int]:
        """Location tuple for the working position."""
        return self.working_line_no, self.working_line_pos

    def working_loc_after(self, raw: str) -> tuple[int, int]:
        """Location tuple for the working position."""
        return self.infer_next_position(
            raw,
            self.working_line_no,
            self.working_line_pos,
        )

    @classmethod
    def from_point(
        cls,
        source_point: int,
        templated_point: int,
        templated_file: "TemplatedFile",
        **kwargs: int,  # kwargs can only contain working_line positions
    ) -> "PositionMarker":
        """Convenience method for creating point markers."""
        return cls(
            zero_slice(source_point),
            zero_slice(templated_point),
            templated_file,
            **kwargs,
        )

    @classmethod
    def from_points(
        cls,
        start_point_marker: "PositionMarker",
        end_point_marker: "PositionMarker",
    ) -> "PositionMarker":
        """Construct a position marker from the section between two points."""
        return cls(
            slice(
                start_point_marker.source_slice.start,
                end_point_marker.source_slice.stop,
            ),
            slice(
                start_point_marker.templated_slice.start,
                end_point_marker.templated_slice.stop,
            ),
            # The templated file references from the point markers
            # should be the same, so we're just going to pick one.
            # TODO: If we assert that in this function, it's actually not
            # true - but preliminary debugging on this did not reveal why.
            start_point_marker.templated_file,
            # Line position should be of the _start_ of the section.
            start_point_marker.working_line_no,
            start_point_marker.working_line_pos,
        )

    @classmethod
    def from_child_markers(
        cls, markers: Sequence[Optional["PositionMarker"]]
    ) -> "PositionMarker":
        """Create a parent marker from it's children."""
        it = iter(markers)
        first = None
        for m in it:
            if m is not None:
                first = m
                break
        if first is None:
            raise ValueError("Attempted to make a parent marker from empty markers.")

        src_slice = first.source_slice
        tpl_slice = first.templated_slice
        src_start = src_slice.start
        src_stop = src_slice.stop
        tpl_start = tpl_slice.start
        tpl_stop = tpl_slice.stop
        templated_file = first.templated_file

        for m in it:
            if m is None:
                continue
            if m.templated_file != templated_file:  # pragma: no cover
                raise ValueError(
                    "Attempted to make a parent marker from multiple files."
                )
            ss = m.source_slice
            if ss.start < src_start:
                src_start = ss.start
            if ss.stop > src_stop:
                src_stop = ss.stop
            ts = m.templated_slice
            if ts.start < tpl_start:
                tpl_start = ts.start
            if ts.stop > tpl_stop:
                tpl_stop = ts.stop

        return cls(
            slice(src_start, src_stop),
            slice(tpl_start, tpl_stop),
            templated_file,
        )

    def source_position(self) -> tuple[int, int]:
        """Return the line and position of this marker in the source."""
        return self.templated_file.get_line_pos_of_char_pos(
            self.source_slice.start, source=True
        )

    def templated_position(self) -> tuple[int, int]:
        """Return the line and position of this marker in the source."""
        return self.templated_file.get_line_pos_of_char_pos(
            self.templated_slice.start, source=False
        )

    @property
    def line_no(self) -> int:
        """Return the line number in the source."""
        return self.source_position()[0]

    @property
    def line_pos(self) -> int:
        """Return the line position in the source."""
        return self.source_position()[1]

    def working_visual_column(self, tab_space_size: int = 4) -> int:
        """Calculate visual column position accounting for tab expansion.

        This calculates the visual column (how it appears on screen) by walking
        through the line content from the start and expanding tabs to their visual
        width based on tab stops (multiples of tab_space_size).

        Args:
            tab_space_size: Number of spaces per tab stop (default 4).

        Returns:
            Visual column position (0-indexed).
        """
        return self._visual_column(
            self.templated_file.templated_str,
            self.templated_slice.start,
            tab_space_size,
        )

    def source_visual_column(self, tab_space_size: int = 4) -> int:
        """Return the 0-indexed source column with tabs expanded."""
        return self._visual_column(
            self.templated_file.source_str, self.source_slice.start, tab_space_size
        )

    @staticmethod
    def _visual_column(content: str, position: int, tab_space_size: int) -> int:
        """Calculate a visual column in the given text."""
        line_start_idx = content.rfind("\n", 0, position) + 1
        line_content = content[line_start_idx:position]
        visual_col = 0
        for char in line_content:
            if char == "\t":
                visual_col = ((visual_col // tab_space_size) + 1) * tab_space_size
            else:
                visual_col += 1

        return visual_col

    def to_source_string(self) -> str:
        """Make a formatted string of this position."""
        line, pos = self.source_position()
        return f"[L:{line:3d}, P:{pos:3d}]"

    def start_point_marker(self) -> "PositionMarker":
        """Get a point marker from the start."""
        return self.__class__.from_point(
            self.source_slice.start,
            self.templated_slice.start,
            templated_file=self.templated_file,
            # Start points also pass on the working position.
            working_line_no=self.working_line_no,
            working_line_pos=self.working_line_pos,
        )

    def end_point_marker(self) -> "PositionMarker":
        """Get a point marker from the end."""
        return self.__class__.from_point(
            self.source_slice.stop,
            self.templated_slice.stop,
            templated_file=self.templated_file,
        )

    @staticmethod
    def slice_is_point(test_slice: slice) -> bool:
        """Is this slice a point."""
        is_point: bool = test_slice.start == test_slice.stop
        return is_point

    def is_point(self) -> bool:
        """A marker is a point if it has zero length in templated and source file."""
        return self.slice_is_point(self.source_slice) and self.slice_is_point(
            self.templated_slice
        )

    @staticmethod
    def infer_next_position(raw: str, line_no: int, line_pos: int) -> tuple[int, int]:
        """Using the raw string provided to infer the position of the next.

        NB: Line position in 1-indexed.
        """
        # No content?
        if not raw:
            return line_no, line_pos
        if "\n" not in raw:
            return line_no, line_pos + len(raw)
        return (
            line_no + raw.count("\n"),
            len(raw) - raw.rfind("\n"),
        )

    def with_working_position(self, line_no: int, line_pos: int) -> "PositionMarker":
        """Copy this position and replace the working position."""
        if (
            self.working_line_no == line_no
            and self.working_line_pos == line_pos
            and line_no != -1
            and line_pos != -1
        ):
            return self
        cls = self.__class__
        if cls is PositionMarker and line_no != -1 and line_pos != -1:
            new = object.__new__(PositionMarker)
            d = new.__dict__
            sd = self.__dict__
            d["source_slice"] = sd["source_slice"]
            d["templated_slice"] = sd["templated_slice"]
            d["templated_file"] = sd["templated_file"]
            d["working_line_no"] = line_no
            d["working_line_pos"] = line_pos
            return new
        return cls(
            source_slice=self.source_slice,
            templated_slice=self.templated_slice,
            templated_file=self.templated_file,
            working_line_no=line_no,
            working_line_pos=line_pos,
        )

    def is_literal(self) -> bool:
        """Infer literalness from context.

        is_literal should return True if a fix can be applied across this area
        in the templated file while being confident that the fix is still
        appropriate in the source file. This obviously applies to any slices
        which are the same in the source and the templated files. Slices which
        are zero-length in the source are also "literal" because they can't be
        "broken" by any fixes, because they don't exist in the source. This
        includes meta segments and any segments added during the fixing process.

        This value is used for:
        - Ignoring linting errors in templated sections.
        - Whether `_iter_templated_patches` can return without recursing.
        - Whether certain rules (such as JJ01) are triggered.
        """
        return self.templated_file.is_source_slice_literal(self.source_slice)

    def is_semantically_literal_templated(self) -> bool:
        """Whether all non-literal raw slices here are semantically literal.

        This applies to placeholder-tagged template slices which are
        semantically literal SQL (e.g. ``${catalog}``).
        """
        non_literal_slices = []
        for raw_slice in self.templated_file.raw_sliced:
            if raw_slice.end_source_idx() <= self.source_slice.start:
                continue
            if raw_slice.source_idx >= self.source_slice.stop:
                break
            if raw_slice.slice_type != "literal":
                non_literal_slices.append(raw_slice)
        return bool(non_literal_slices) and all(
            raw_slice.tag == "literal" for raw_slice in non_literal_slices
        )

    def source_str(self) -> str:
        """Returns the string in the source at this position."""
        return self.templated_file.source_str[self.source_slice]

    def to_source_dict(self) -> dict[str, int]:
        """Serialise the source position."""
        return self.templated_file.source_position_dict_from_slice(self.source_slice)

    @classmethod
    def from_rs_position_marker(
        cls,
        rs_position_marker: "RsPositionMarker",
        templated_file: "TemplatedFile",
    ) -> "PositionMarker":
        """Create a PositionMarker from an RsPositionMarker."""
        line_no = rs_position_marker.working_line_no
        line_pos = rs_position_marker.working_line_pos
        # Exact int check excludes bool, 0/unset sentinels, and unit-test Mocks.
        return cls(
            rs_position_marker.source_slice,
            rs_position_marker.templated_slice,
            templated_file,
            line_no if type(line_no) is int and line_no > 0 else -1,
            line_pos if type(line_pos) is int and line_pos > 0 else -1,
        )
