"""Methods to set up appropriate reflow config from file."""

# Until we have a proper structure this will work.
# TODO: Migrate this to the config file.
from dataclasses import dataclass, field
from typing import AbstractSet, Any, Optional, Union

from sqlfluff.core.config import FluffConfig
from sqlfluff.core.helpers.string import split_comma_separated_string
from sqlfluff.utils.reflow.depthmap import DepthInfo

ConfigElementType = dict[str, str]
ConfigDictType = dict[str, ConfigElementType]


@dataclass()
class BlockConfig:
    """Holds spacing config for a block and allows easy manipulation."""

    spacing_before: str = "single"
    spacing_after: str = "single"
    spacing_within: Optional[str] = None
    line_position: Optional[str] = None
    keyword_line_position: Optional[str] = None
    keyword_line_position_exclusions: Union[str, list[str], None] = None

    def incorporate(
        self,
        before: Optional[str] = None,
        after: Optional[str] = None,
        within: Optional[str] = None,
        line_position: Optional[str] = None,
        config: Optional[ConfigElementType] = None,
        keyword_line_position: Optional[str] = None,
        keyword_line_position_exclusions: Union[str, list[str], None] = None,
    ) -> None:
        """Mutate the config based on additional information."""
        config = config or {}
        self.spacing_before = (
            before or config.get("spacing_before", None) or self.spacing_before
        )
        self.spacing_after = (
            after or config.get("spacing_after", None) or self.spacing_after
        )
        self.spacing_within = (
            within or config.get("spacing_within", None) or self.spacing_within
        )
        self.line_position = (
            line_position or config.get("line_position", None) or self.line_position
        )
        self.keyword_line_position = (
            keyword_line_position
            or config.get("keyword_line_position", None)
            or self.keyword_line_position
        )
        self.keyword_line_position_exclusions = split_comma_separated_string(
            keyword_line_position_exclusions
            or config.get("keyword_line_position_exclusions", None)
            or self.keyword_line_position_exclusions
            or []
        )


# Shared read-only defaults returned by `get_parent_block_config()` and
# `_get_block_config(..., allow_default=True)`. Callers must never mutate them.
_DEFAULT_BLOCK_CONFIG = BlockConfig()
_EMPTY_LIST_BLOCK_CONFIG = BlockConfig(keyword_line_position_exclusions=[])


@dataclass(frozen=True)
class ReflowConfig:
    """An interface onto the configuration of how segments should reflow.

    This acts as the primary translation engine between configuration
    held either in dicts for testing, or in the FluffConfig in live
    usage, and the configuration used during reflow operations.
    """

    _config_dict: ConfigDictType
    config_types: set[str]
    # In production, these values are almost _always_ set because we
    # use `.from_fluff_config`, but the defaults are here to aid in
    # testing.
    tab_space_size: int = 4
    indent_unit: str = "space"
    max_line_length: int = 80
    hanging_indents: bool = False
    skip_indentation_in: frozenset[str] = frozenset()
    skip_implicit_indents_in: frozenset[str] = frozenset()
    implicit_indents: str = "forbid"
    trailing_comments: str = "before"
    list_wrapping: str = "one_per_line"
    ignore_comment_lines: bool = False
    # Cache for `get_parent_block_config()`.
    _parent_block_configs: dict[tuple[str, ...], BlockConfig] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )
    _rust_config: Any = field(default=None, init=False, repr=False, compare=False)

    @classmethod
    def from_dict(cls, config_dict: ConfigDictType, **kwargs: Any) -> "ReflowConfig":
        """Construct a ReflowConfig from a dict."""
        config_types = set(config_dict.keys())
        # Copy, so that the caller's dict (often shared config) isn't changed.
        config_dict = {seg_type: dict(cfg) for seg_type, cfg in config_dict.items()}
        # Enrich any of the "align" keys with what they're aligning with.
        for seg_type in config_dict:
            for key in ("spacing_before", "spacing_after"):
                if config_dict[seg_type].get(key, None) == "align":
                    new_key = "align:" + seg_type
                    # Is there a limiter or boundary?
                    # NOTE: A `boundary` is only applicable if `within` is present.
                    if config_dict[seg_type].get("align_within", None):
                        new_key += ":" + config_dict[seg_type]["align_within"]
                        if config_dict[seg_type].get("align_scope", None):
                            new_key += ":" + config_dict[seg_type]["align_scope"]
                    # Optional coordinate space override
                    if config_dict[seg_type].get("alignment_coordinate_space", None):
                        new_key += (
                            ":" + config_dict[seg_type]["alignment_coordinate_space"]
                        )
                    config_dict[seg_type][key] = new_key
        return cls(_config_dict=config_dict, config_types=config_types, **kwargs)

    @classmethod
    def from_fluff_config(cls, config: FluffConfig) -> "ReflowConfig":
        """Constructs a ReflowConfig from a FluffConfig."""
        cached = getattr(config, "_reflow_config", None)
        if cached is not None:
            return cached
        reflow_config = cls.from_dict(
            config.get_section(["layout", "type"]),
            indent_unit=config.get("indent_unit", ["indentation"]),
            tab_space_size=config.get("tab_space_size", ["indentation"]),
            hanging_indents=config.get("hanging_indents", ["indentation"]),
            max_line_length=config.get("max_line_length"),
            skip_indentation_in=frozenset(
                split_comma_separated_string(
                    config.get("skip_indentation_in", ["indentation"])
                )
            ),
            skip_implicit_indents_in=frozenset(
                split_comma_separated_string(
                    config.get("skip_implicit_indents_in", ["indentation"])
                )
            ),
            implicit_indents=config.get("implicit_indents", ["indentation"]),
            trailing_comments=config.get("trailing_comments", ["indentation"]),
            list_wrapping=config.get("list_wrapping", ["indentation"]),
            ignore_comment_lines=config.get("ignore_comment_lines", ["indentation"]),
        )
        config.__dict__["_reflow_config"] = reflow_config
        return reflow_config

    def get_layout_config(self) -> ConfigDictType:
        """Return the expanded layout config in a form usable by native rules."""
        return {
            segment_type: {
                key: ",".join(map(str, value)) if isinstance(value, list) else value
                for key, value in config.items()
            }
            for segment_type, config in self._config_dict.items()
        }

    def get_rust_config(self) -> Any:
        """Return a cached Rust-native representation of this reflow config."""
        if self._rust_config is None:
            import sqlfluffrs

            object.__setattr__(self, "_rust_config", sqlfluffrs.RsReflowConfig(self))
        return self._rust_config

    def _get_block_config(
        self,
        block_class_types: AbstractSet[str],
        depth_info: Optional[DepthInfo] = None,
        allow_default: bool = False,
    ) -> BlockConfig:
        config_types = self.config_types
        config_dict = self._config_dict
        block_config: Optional[BlockConfig] = None
        had_configured_parent = False

        # Update with the config from any specific classes.

        # First: With the types of any parent segments where
        # we're at one end (if depth info provided).
        if depth_info:
            parent_start, parent_end = True, True
            stack_hashes = depth_info.stack_hashes
            stack_positions = depth_info.stack_positions
            stack_class_types = depth_info.stack_class_types
            for idx in range(len(stack_hashes) - 1, -1, -1):
                # Work out if we're allowed to claim the parent.
                pos_type = stack_positions[stack_hashes[idx]].type
                if pos_type == "solo":
                    pass
                elif pos_type == "start":
                    parent_end = False
                elif pos_type == "end":
                    parent_start = False
                else:
                    break
                if not (parent_start or parent_end):
                    break
                # Get corresponding classes.
                parent_classes = stack_class_types[idx]
                if not config_types.isdisjoint(parent_classes):
                    had_configured_parent = True
                    configured_parent_types = config_types.intersection(parent_classes)
                    # Claim the _before_ config if at the start.
                    if parent_start:
                        for seg_type in configured_parent_types:
                            before = config_dict[seg_type].get("spacing_before")
                            if before:
                                if block_config is None:
                                    block_config = BlockConfig(
                                        keyword_line_position_exclusions=[]
                                    )
                                block_config.spacing_before = before
                    # Claim the _after_ config if at the end.
                    if parent_end:
                        for seg_type in configured_parent_types:
                            after = config_dict[seg_type].get("spacing_after")
                            if after:
                                if block_config is None:
                                    block_config = BlockConfig(
                                        keyword_line_position_exclusions=[]
                                    )
                                block_config.spacing_after = after

        # Second: With the types of the raw segment itself.
        # Unless someone is doing something complicated with their configuration
        # there should only be one.
        # TODO: Extend (or at least harden) this code to handle multiple
        # configured (and matched) types much better.
        if block_config is None and allow_default:
            if not config_types.isdisjoint(block_class_types):
                key = (
                    block_class_types
                    if isinstance(block_class_types, frozenset)
                    else frozenset(block_class_types)
                )
                return self.get_parent_block_config(key)
            return (
                _EMPTY_LIST_BLOCK_CONFIG
                if had_configured_parent
                else _DEFAULT_BLOCK_CONFIG
            )
        if not config_types.isdisjoint(block_class_types):
            if block_config is None:
                block_config = BlockConfig()
            for seg_type in config_types.intersection(block_class_types):
                block_config.incorporate(config=config_dict[seg_type])
        if block_config is None:
            return BlockConfig(
                keyword_line_position_exclusions=[] if had_configured_parent else None
            )
        return block_config

    def get_block_config(
        self,
        block_class_types: AbstractSet[str],
        depth_info: Optional[DepthInfo] = None,
    ) -> BlockConfig:
        """Given the class types of a ReflowBlock return spacing config.

        When fetching the config for a single class type for a simple block
        we should just get an appropriate simple config back.
        >>> cfg = ReflowConfig.from_dict({"comma": {"spacing_before": "touch"}})
        >>> cfg.get_block_config({"comma"})  # doctest: +ELLIPSIS
        BlockConfig(spacing_before='touch', spacing_after='single', ...)
        """
        return self._get_block_config(block_class_types, depth_info)

    def get_parent_block_config(self, class_types: frozenset[str]) -> BlockConfig:
        """Get the block config for a parent segment's class types.

        The same as `get_block_config()` without depth info. Building a
        `ReflowBlock` needs this for every parent of the block, and the answer
        only depends on the class types, so it's cached. Callers share the
        result, so they must not modify it.
        """
        if self.config_types.isdisjoint(class_types):
            return _DEFAULT_BLOCK_CONFIG
        # NOTE: The key is a tuple rather than the set itself. If more than one
        # of the types is configured, the result can depend on the set's
        # iteration order (see `get_block_config()`), and equal sets can
        # iterate in different orders.
        key = tuple(class_types)
        try:
            return self._parent_block_configs[key]
        except KeyError:
            block_config = self.get_block_config(class_types)
            self._parent_block_configs[key] = block_config
            return block_config
