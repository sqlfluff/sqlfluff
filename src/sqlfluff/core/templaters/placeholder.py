"""Defines the placeholder template."""

import logging
from typing import Any, Optional

import regex

from sqlfluff.core.config import FluffConfig
from sqlfluff.core.errors import SQLTemplaterError
from sqlfluff.core.formatter import FormatterInterface
from sqlfluff.core.helpers.slice import offset_slice
from sqlfluff.core.helpers.string import split_comma_separated_string
from sqlfluff.core.templaters.base import (
    RawFileSlice,
    RawTemplater,
    TemplatedFile,
    TemplatedFileSlice,
    large_file_check,
)

# Instantiate the templater logger
templater_logger = logging.getLogger("sqlfluff.templater")

KNOWN_STYLES = {
    # e.g. WHERE bla = :name
    "colon": regex.compile(r"(?<![:\w\x5c]):(?P<param_name>\w+)", regex.UNICODE),
    # e.g. SELECT :"column" FROM :table WHERE bla = :'name'
    "colon_optional_quotes": regex.compile(
        r"(?<![:\w\x5c]):(?P<quotation>['\"]?)(?P<param_name>[\w_]+)(?P=quotation)",
        regex.UNICODE,
    ),
    # e.g. WHERE bla = table:name - use with caution as more prone to false positives
    "colon_nospaces": regex.compile(r"(?<!:):(?P<param_name>\w+)", regex.UNICODE),
    # e.g. WHERE bla = :2
    "numeric_colon": regex.compile(
        r"(?<![:\w\x5c]):(?P<param_name>\d+)", regex.UNICODE
    ),
    # e.g. WHERE bla = %(name)s
    "pyformat": regex.compile(
        r"(?<![:\w\x5c])%\((?P<param_name>[\w_]+)\)s", regex.UNICODE
    ),
    # e.g. WHERE bla = $name or WHERE bla = ${name}
    "dollar": regex.compile(
        r"(?<![:\w\x5c])\${?(?P<param_name>[\w_]+)}?", regex.UNICODE
    ),
    # Databricks notebook widget and dashboard parameters:
    #   ${name}, ${dotted.name} and $name for widgets,
    #   {{ name }} for dashboard parameters.
    # The braced widget form may be empty (`${}`).
    "databricks": regex.compile(
        r"(?<![:\x5c])(?:\$\{(?P<param_name>[A-Za-z_][A-Za-z0-9_.]*)?\}"
        r"|(?<!\w)\{\{\s*(?P<param_name>[A-Za-z_][A-Za-z0-9_.]*)\s*\}\}"
        r"|(?<!\w)\$(?P<param_name>[A-Za-z_][A-Za-z0-9_]*))",
        regex.UNICODE,
    ),
    # Spark SQL variable substitution, e.g. ${name}, ${env:NAME}, ${system:name}.
    # Spark reads the `spark`, `sparkconf`, `hivevar` and `hiveconf` prefixes from
    # the same place as an unprefixed name, so they are not part of the name here.
    "spark": regex.compile(
        r"\$\{(?:(?:spark|sparkconf|hivevar|hiveconf):)?(?P<param_name>[^\s}]+)\}",
        regex.UNICODE,
    ),
    # e.g. WHERE bla = $name$ (DbUp compatible)
    "dollar_surround": regex.compile(
        r"(?<![:\w\x5c])\$(?P<param_name>[-\w]+)\$", regex.UNICODE
    ),
    # e.g. USE ${flyway:database}.schema_name;
    "flyway_var": regex.compile(r"\${(?P<param_name>\w[:\w]*)}", regex.UNICODE),
    # e.g. WHERE bla = ?
    "question_mark": regex.compile(r"(?<![:\w\x5c])\?", regex.UNICODE),
    # e.g. WHERE bla = $3 or WHERE bla = ${3}
    "numeric_dollar": regex.compile(
        r"(?<![:\w\x5c])\${?(?P<param_name>[\d]+)}?", regex.UNICODE
    ),
    # e.g. WHERE bla = %s
    "percent": regex.compile(r"(?<![:\w\x5c])%s", regex.UNICODE),
    # e.g. WHERE bla = &s or WHERE bla = &{s} or USE DATABASE {ENV}_MARKETING
    "ampersand": regex.compile(r"(?<!&)&{?(?P<param_name>[\w]+)}?", regex.UNICODE),
}


def _compile_param_styles(param_style: Any) -> regex.Pattern[str]:
    """Resolve one or more named placeholder styles into a compiled regex."""
    raw_styles: list[Any]
    if isinstance(param_style, str):
        raw_styles = split_comma_separated_string(param_style)
    elif isinstance(param_style, list):
        raw_styles = param_style
    else:
        raise ValueError(
            'Unknown param_style "{}", available are: {}'.format(
                param_style, list(KNOWN_STYLES.keys())
            )
        )

    if not raw_styles:
        raise ValueError(
            'Unknown param_style "{}", available are: {}'.format(
                param_style, list(KNOWN_STYLES.keys())
            )
        )

    unique_styles: list[str] = []
    for style in raw_styles:
        style_name = style.strip() if isinstance(style, str) else style
        if not isinstance(style_name, str) or style_name not in KNOWN_STYLES:
            raise ValueError(
                'Unknown param_style "{}", available are: {}'.format(
                    style, list(KNOWN_STYLES.keys())
                )
            )
        if style_name not in unique_styles:
            unique_styles.append(style_name)

    if len(unique_styles) == 1:
        return KNOWN_STYLES[unique_styles[0]]

    combined_pattern = "|".join(
        f"(?:{KNOWN_STYLES[style].pattern})" for style in unique_styles
    )
    return regex.compile(combined_pattern, regex.UNICODE)


def _get_param_value(context: dict[str, Any], param_name: str) -> str:
    """Get the sample value of a parameter, or its name if no value is set.

    Config files nest option names on dots, so the value of `a.b` can be
    stored as either `{"a.b": value}` or `{"a": {"b": value}}`.
    """
    value: Any = context
    if param_name in context:
        value = context[param_name]
    else:
        for part in param_name.split("."):
            if not isinstance(value, dict) or part not in value:
                return param_name
            value = value[part]
    # A section is not a value, e.g. `a` when only `a.b` is set.
    return param_name if isinstance(value, dict) else str(value)


class PlaceholderTemplater(RawTemplater):
    """A templater for generic placeholders.

    Different libraries and tools use different styles of placeholders in
    order to escape them when running queries.

    In order to perform parsing of those templated queries, it's necessary to
    replace these placeholders with user-provided values, which is the job
    of this templater.

    See https://www.python.org/dev/peps/pep-0249/#paramstyle for the
    specifications for Python, they cover most cases.

    """

    name = "placeholder"

    def __init__(self, override_context: Optional[dict[str, Any]] = None):
        self.default_context = dict(test_value="__test__")
        self.override_context = override_context or {}

    # copy of the Python templater
    def get_context(
        self,
        fname: Optional[str],
        config: Optional[FluffConfig],
    ) -> dict[str, Any]:
        """Get the templating context from the config."""
        live_context = super().get_context(fname, config)
        # None allows a nested config to clear an inherited style or regex.
        param_regex = live_context.get("param_regex")
        param_style = live_context.get("param_style")

        if param_regex is not None and param_style is not None:
            raise ValueError(
                "Either param_style or param_regex must be provided, not both"
            )
        if param_regex is not None:
            live_context["__bind_param_regex"] = regex.compile(param_regex)
        elif param_style is not None:
            live_context["__bind_param_regex"] = _compile_param_styles(param_style)
        else:
            raise ValueError(
                "No param_regex nor param_style was provided to the placeholder "
                "templater!"
            )

        return live_context

    @large_file_check
    def process(
        self,
        *,
        in_str: str,
        fname: str,
        config: Optional[FluffConfig] = None,
        formatter: Optional[FormatterInterface] = None,
    ) -> tuple[TemplatedFile, list[SQLTemplaterError]]:
        """Process a string and return a TemplatedFile.

        Note that the arguments are enforced as keywords
        because Templaters can have differences in their
        `process` method signature.
        A Templater that only supports reading from a file
        would need the following signature:
            process(*, fname, in_str=None, config=None)
        (arguments are swapped)

        Args:
            in_str (:obj:`str`): The input string.
            fname (:obj:`str`, optional): The filename of this string. This is
                mostly for loading config files at runtime.
            config (:obj:`FluffConfig`): A specific config to use for this
                templating operation. Only necessary for some templaters.
            formatter (:obj:`CallbackFormatter`): Optional object for output.

        """
        context = self.get_context(fname, config)
        template_slices = []
        raw_slices = []
        last_pos_raw, last_pos_templated = 0, 0
        out_str = ""

        regex = context["__bind_param_regex"]
        # when the param has no name, use a 1-based index
        param_counter = 1
        for found_param in regex.finditer(in_str):
            span = found_param.span()
            # A style may have no named group at all (e.g. `question_mark`),
            # or match one without a name (e.g. an empty Databricks widget
            # `${}`). Both fall back to a 1-based index.
            param_name = found_param.groupdict().get("param_name")
            if param_name is None:
                param_name = str(param_counter)
                param_counter += 1
            last_literal_length = span[0] - last_pos_raw
            replacement = _get_param_value(context, param_name)
            quotation = found_param.groupdict().get("quotation")
            if quotation:
                replacement = quotation + replacement + quotation
            # add the literal to the slices
            template_slices.append(
                TemplatedFileSlice(
                    slice_type="literal",
                    source_slice=slice(last_pos_raw, span[0], None),
                    templated_slice=offset_slice(
                        last_pos_templated,
                        last_literal_length,
                    ),
                )
            )
            raw_slices.append(
                RawFileSlice(
                    raw=in_str[last_pos_raw : span[0]],
                    slice_type="literal",
                    source_idx=last_pos_raw,
                )
            )
            out_str += in_str[last_pos_raw : span[0]]
            # add the current replaced element
            start_template_pos = last_pos_templated + last_literal_length
            template_slices.append(
                TemplatedFileSlice(
                    slice_type="templated",
                    source_slice=slice(span[0], span[1]),
                    templated_slice=offset_slice(start_template_pos, len(replacement)),
                )
            )
            raw_slices.append(
                RawFileSlice(
                    raw=in_str[span[0] : span[1]],
                    slice_type="templated",
                    source_idx=span[0],
                    # Tagged as semantically literal, allowing lint filtering
                    # to keep violations that only overlap placeholder params.
                    tag="literal",
                )
            )
            out_str += replacement
            # update the indexes
            last_pos_raw = span[1]
            last_pos_templated = start_template_pos + len(replacement)
        # add the last literal, if any
        if len(in_str) > last_pos_raw:
            template_slices.append(
                TemplatedFileSlice(
                    slice_type="literal",
                    source_slice=slice(last_pos_raw, len(in_str)),
                    templated_slice=offset_slice(
                        last_pos_templated,
                        (len(in_str) - last_pos_raw),
                    ),
                )
            )
            raw_slices.append(
                RawFileSlice(
                    raw=in_str[last_pos_raw:],
                    slice_type="literal",
                    source_idx=last_pos_raw,
                )
            )
            out_str += in_str[last_pos_raw:]
        return (
            TemplatedFile(
                # original string
                source_str=in_str,
                # string after all replacements
                templated_str=out_str,
                # filename
                fname=fname,
                # list of TemplatedFileSlice
                sliced_file=template_slices,
                # list of RawFileSlice, same size
                raw_sliced=raw_slices,
            ),
            [],  # violations, always empty
        )
