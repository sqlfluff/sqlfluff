"""Contains the CLI."""

# Standard library imports
import hashlib
import json
import logging
import os
import re
import sys
import time
from itertools import chain
from logging import LogRecord
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Union, cast

# Third-party imports
import click
import colorama
import yaml
from tqdm import tqdm

# Local imports
from sqlfluff.cli import EXIT_ERROR, EXIT_FAIL, EXIT_SUCCESS
from sqlfluff.cli.autocomplete import dialect_shell_complete, shell_completion_enabled
from sqlfluff.cli.formatters import OutputStreamFormatter, format_linting_result_header
from sqlfluff.cli.helpers import LazySequence, get_package_version
from sqlfluff.cli.outputstream import (
    OutputKind,
    OutputPolicy,
    OutputStream,
    make_output_stream,
)

# Import from sqlfluff core.
from sqlfluff.core import (
    FluffConfig,
    Linter,
    SQLBaseError,
    SQLFluffUserError,
    SQLLintError,
    SQLParseError,
    SQLTemplaterError,
    dialect_readout,
    dialect_selector,
)
from sqlfluff.core.config import progress_bar_configuration
from sqlfluff.core.errors import SQLFluffSkipFile
from sqlfluff.core.linter import LintingResult, ParsedString
from sqlfluff.core.linter.linted_file import TMP_PRS_ERROR_TYPES
from sqlfluff.core.plugin.host import get_plugin_manager
from sqlfluff.core.rules.noqa import IgnoreMask
from sqlfluff.core.types import Color, FormatType


# --- Recursion Limit Helper ---
def apply_recursion_limit(
    recursion_limit: Optional[int],
    extra_config_path: Optional[str] = None,
    ignore_local_config: bool = False,
    kwargs: Optional[dict] = None,
    min_limit: int = 100,
    max_limit: int = 1000000,
) -> None:
    """Set the Python recursion limit from CLI flag or config, with validation."""
    # If CLI flag is not set, check config for recursion_limit
    if recursion_limit is None:
        config = get_config(
            extra_config_path,
            ignore_local_config,
            require_dialect=False,
            **(kwargs or {}),
        )
        config_limit = config.get("recursion_limit", section="core", default=None)
        if config_limit is not None:
            try:
                recursion_limit = int(config_limit)
            except ValueError:
                recursion_limit = None
    if recursion_limit is not None:
        try:
            if not (min_limit <= recursion_limit <= max_limit):
                raise ValueError(
                    f"recursion_limit must be between {min_limit} and {max_limit}."
                )
            sys.setrecursionlimit(recursion_limit)
        except ValueError as ve:
            click.echo(
                f"Invalid recursion_limit: {ve}",
                err=True,
            )
        except Exception as e:
            click.echo(
                f"Failed to set recursion_limit: {e}",
                err=True,
            )


if TYPE_CHECKING:  # pragma: no cover
    from mypy_extensions import mypyc_attr
else:
    # mypy_extensions isn't a runtime dependency, and the decorator only
    # matters to mypyc, which reads it from the TYPE_CHECKING import above.
    def mypyc_attr(*attrs: str, **kwattrs: object) -> Callable[[type], type]:
        """Leave the class unchanged when running uncompiled."""
        return lambda cls: cls


# mypyc can't compile a native class that inherits from a class known only
# from a stub (here logging.StreamHandler): it doesn't know the instance
# layout. mypy 2.5 made that an error, and suggests this decorator.
@mypyc_attr(native_class=False)
class StreamHandlerTqdm(logging.StreamHandler):
    """Modified StreamHandler which takes care of writing within `tqdm` context.

    It uses `tqdm` write which takes care of conflicting prints with progressbar.
    Without it, there were left artifacts in DEBUG mode (not sure about another ones,
    but probably would happen somewhere).
    """

    def emit(self, record: LogRecord) -> None:
        """Behaves like original one except uses `tqdm` to write."""
        try:
            msg = self.format(record)
            tqdm.write(msg, file=self.stream)
            self.flush()
        except Exception:  # pragma: no cover
            self.handleError(record)


def _get_filtered_parse_violations(
    parsed_string: ParsedString,
    linter: Linter,
    allowed_rules_ref_map_cache: Optional[dict[int, dict[str, set[str]]]] = None,
) -> list[SQLBaseError]:
    """Return parse and templating violations after applying ignore settings."""
    violations = list(parsed_string.violations)
    for violation in violations:
        violation.ignore_if_in(parsed_string.config.get("ignore"))
        violation.warning_if_in(parsed_string.config.get("warnings"))

    disable_noqa_except: Optional[str] = parsed_string.config.get("disable_noqa_except")
    if parsed_string.config.get("disable_noqa") and not disable_noqa_except:
        return [v for v in violations if not v.ignore and not v.warning]

    cache_key = id(parsed_string.config)
    if (
        allowed_rules_ref_map_cache is not None
        and cache_key in allowed_rules_ref_map_cache
    ):
        allowed_rules_ref_map = allowed_rules_ref_map_cache[cache_key]
    else:
        allowed_rules_ref_map = Linter.allowed_rule_ref_map(
            linter.get_rulepack(config=parsed_string.config).reference_map,
            disable_noqa_except,
        )
        if allowed_rules_ref_map_cache is not None:
            allowed_rules_ref_map_cache[cache_key] = allowed_rules_ref_map

    root_variant = parsed_string.root_variant()
    if root_variant:
        assert root_variant.tree
        ignore_mask, ignore_violations = IgnoreMask.from_tree(
            root_variant.tree,
            allowed_rules_ref_map,
            dialect=parsed_string.config.get("dialect_obj"),
        )
    else:
        ignore_mask, ignore_violations = IgnoreMask.from_source_with_dialect(
            parsed_string.source_str,
            parsed_string.config.get("dialect_obj"),
            allowed_rules_ref_map,
        )

    for violation in ignore_violations:
        violation.ignore_if_in(parsed_string.config.get("ignore"))
        violation.warning_if_in(parsed_string.config.get("warnings"))

    filtered_violations = [*violations, *ignore_violations]
    filtered_violations = [v for v in filtered_violations if not v.ignore]
    filtered_violations = ignore_mask.ignore_masked_violations(filtered_violations)
    return [v for v in filtered_violations if not v.warning]


def set_logging_level(
    verbosity: int,
    formatter: OutputStreamFormatter,
    logger: Optional[logging.Logger] = None,
    stderr_output: bool = False,
) -> None:
    """Set up logging for the CLI.

    We either set up global logging based on the verbosity
    or, if `logger` is specified, we only limit to a single
    sqlfluff logger. Verbosity is applied in the same way.

    Implementation: If `logger` is not specified, the handler
    is attached to the `sqlfluff` logger. If it is specified
    then it attaches the logger in question. In addition
    if `logger` is specified, then that logger will also
    not propagate.
    """
    fluff_logger = logging.getLogger("sqlfluff")
    # Don't propagate logging
    fluff_logger.propagate = False

    # Enable colorama. Respect explicit --color/--nocolor decisions so
    # colorama does not strip forced ANSI output from piped stdout.
    colorama.init(strip=formatter.plain_output)

    # Set up the log handler which is able to print messages without overlapping
    # with progressbars.
    handler = StreamHandlerTqdm(stream=sys.stderr if stderr_output else sys.stdout)
    # NB: the unicode character at the beginning is to squash any badly
    # tamed ANSI colour statements, and return us to normality.
    handler.setFormatter(logging.Formatter("\u001b[0m%(levelname)-10s %(message)s"))

    # Set up a handler to colour warnings red.
    # See: https://docs.python.org/3/library/logging.html#filter-objects
    def red_log_filter(record: logging.LogRecord) -> bool:
        if record.levelno >= logging.WARNING:
            record.msg = f"{formatter.colorize(record.msg, Color.red)} "
        return True

    handler.addFilter(red_log_filter)

    if logger:
        focus_logger = logging.getLogger(f"sqlfluff.{logger}")
        focus_logger.addHandler(handler)
    else:
        fluff_logger.addHandler(handler)

    # NB: We treat the parser logger slightly differently because it's noisier.
    # It's important that we set levels for all each time so
    # that we don't break tests by changing the granularity
    # between tests.
    parser_logger = logging.getLogger("sqlfluff.parser")
    if verbosity < 3:
        fluff_logger.setLevel(logging.WARNING)
        parser_logger.setLevel(logging.NOTSET)
    elif verbosity == 3:
        fluff_logger.setLevel(logging.INFO)
        parser_logger.setLevel(logging.WARNING)
    elif verbosity == 4:
        fluff_logger.setLevel(logging.DEBUG)
        parser_logger.setLevel(logging.INFO)
    elif verbosity > 4:
        fluff_logger.setLevel(logging.DEBUG)
        parser_logger.setLevel(logging.DEBUG)


class PathAndUserErrorHandler:
    """Make an API call but with error handling for the CLI."""

    def __init__(self, formatter: OutputStreamFormatter) -> None:
        self.formatter = formatter

    def __enter__(self) -> "PathAndUserErrorHandler":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is SQLFluffUserError:
            click.echo(
                "\nUser Error: "
                + self.formatter.colorize(
                    str(exc_val),
                    Color.red,
                ),
                err=True,
            )
            sys.exit(EXIT_ERROR)


def common_options(f: Callable) -> Callable:
    """Add common options to commands via a decorator.

    These are applied to all of the cli commands.
    """
    f = click.version_option()(f)
    f = click.option(
        "-v",
        "--verbose",
        count=True,
        default=None,
        help=(
            "Verbosity, how detailed should the output be. This is *stackable*, so "
            "`-vv` is more verbose than `-v`. For the most verbose option try `-vvvv` "
            "or `-vvvvv`."
        ),
    )(f)
    f = click.option(
        "-n/ ",
        "--nocolor/--color",
        default=None,
        help="No color - output will be without ANSI color codes.",
    )(f)

    return f


def core_options(f: Callable) -> Callable:
    """Add core operation options to commands via a decorator.

    These are applied to the main (but not all) cli commands like
    `parse`, `lint` and `fix`.
    """
    # Only enable dialect completion if on version of click
    # that supports it
    if shell_completion_enabled:
        f = click.option(
            "-d",
            "--dialect",
            default=None,
            help="The dialect of SQL to lint",
            shell_complete=dialect_shell_complete,
        )(f)
    else:  # pragma: no cover
        f = click.option(
            "-d",
            "--dialect",
            default=None,
            help="The dialect of SQL to lint",
        )(f)
    f = click.option(
        "-t",
        "--templater",
        default=None,
        help="The templater to use (default=jinja)",
        type=click.Choice(
            # Use LazySequence so that we don't load templaters until required.
            LazySequence(
                lambda: [
                    templater.name
                    for templater in chain.from_iterable(
                        get_plugin_manager().hook.get_templaters()
                    )
                ]
            )
        ),
    )(f)
    f = click.option(
        "-r",
        "--rules",
        default=None,
        help=(
            "Narrow the search to only specific rules. For example "
            "specifying `--rules LT01` will only search for rule `LT01` (Unnecessary "
            "trailing whitespace). Multiple rules can be specified with commas e.g. "
            "`--rules LT01,LT02` will specify only looking for violations of rule "
            "`LT01` and rule `LT02`."
        ),
    )(f)
    f = click.option(
        "-e",
        "--exclude-rules",
        default=None,
        help=(
            "Exclude specific rules. For example "
            "specifying `--exclude-rules LT01` will remove rule `LT01` (Unnecessary "
            "trailing whitespace) from the set of considered rules. This could either "
            "be the allowlist, or the general set if there is no specific allowlist. "
            "Multiple rules can be specified with commas e.g. "
            "`--exclude-rules LT01,LT02` will exclude violations of rule "
            "`LT01` and rule `LT02`."
        ),
    )(f)
    f = click.option(
        "--config",
        "extra_config_path",
        default=None,
        help=(
            "Include additional config file. By default the config is generated "
            "from the standard configuration files described in the documentation. "
            "This argument allows you to specify an additional configuration file that "
            "overrides the standard configuration files. N.B. cfg format is required."
        ),
        type=click.Path(),
    )(f)
    f = click.option(
        "--ignore-local-config",
        is_flag=True,
        help=(
            "Ignore config files in default search path locations. "
            "This option allows the user to lint with the default config "
            "or can be used in conjunction with --config to only "
            "reference the custom config file."
        ),
    )(f)
    f = click.option(
        "--encoding",
        default=None,
        help=(
            "Specify encoding to use when reading and writing files. Defaults to "
            "autodetect."
        ),
    )(f)
    f = click.option(
        "-i",
        "--ignore",
        default=None,
        help=(
            "Ignore particular families of errors so that they don't cause a failed "
            "run. For example `--ignore parsing` would mean that any parsing errors "
            "are ignored and don't influence the success or fail of a run. "
            "`--ignore` behaves somewhat like `noqa` comments, except it "
            "applies globally. Multiple options are possible if comma separated: "
            "e.g. `--ignore parsing,templating`."
        ),
    )(f)
    f = click.option(
        "--bench",
        is_flag=True,
        help="Set this flag to engage the benchmarking tool output.",
    )(f)
    f = click.option(
        "--logger",
        default=None,
        type=click.Choice(
            ["templater", "lexer", "parser", "linter", "rules", "config"],
            case_sensitive=False,
        ),
        help="Choose to limit the logging to one of the loggers.",
    )(f)
    f = click.option(
        "--disable-noqa",
        is_flag=True,
        default=None,
        help="Set this flag to ignore inline noqa comments.",
    )(f)
    f = click.option(
        "--disable-noqa-except",
        default=None,
        help="Ignore all but the listed rules inline noqa comments.",
    )(f)
    f = click.option(
        "--library-path",
        default=None,
        help=(
            "Override the `library_path` value from the [sqlfluff:templater:jinja]"
            " configuration value. Set this to 'none' to disable entirely."
            " This overrides any values set by users in configuration files or"
            " inline directives."
        ),
    )(f)
    f = click.option(
        "--stdin-filename",
        default=None,
        help=(
            "When using stdin as an input, load the configuration as if the contents"
            " of stdin was in a file in the listed location."
            " This is useful for some editors that pass file contents from the editor"
            " that might not match the content on disk."
        ),
        type=click.Path(allow_dash=False),
    )(f)
    return f


def lint_options(f: Callable) -> Callable:
    """Add lint operation options to commands via a decorator.

    These are cli commands that do linting, i.e. `lint`, `fix`, and `format`.
    """
    f = click.option(
        "-q",
        "--quiet",
        is_flag=True,
        help=(
            "Suppresses routine status and progress output while preserving "
            "diagnostics and command results. NOTE: It cannot be used together "
            "with -v/--verbose."
        ),
    )(f)
    f = click.option(
        "-p",
        "--processes",
        type=int,
        default=None,
        help=(
            "The number of parallel processes to run. Positive numbers work as "
            "expected. Zero and negative numbers will work as number_of_cpus - "
            "number. e.g  -1 means all cpus except one. 0 means all cpus."
        ),
    )(f)
    f = click.option(
        "--disable-progress-bar",
        is_flag=True,
        help="Disables progress bars.",
    )(f)
    f = click.option(
        "--persist-timing",
        default=None,
        help=(
            "A filename to persist the timing information for a linting run to "
            "in csv format for external analysis. NOTE: This feature should be "
            "treated as beta, and the format of the csv file may change in "
            "future releases without warning."
        ),
    )(f)
    f = click.option(
        "--warn-unused-ignores",
        is_flag=True,
        default=False,
        help="Warn about unneeded '-- noqa:' comments.",
    )(f)
    f = click.option(
        "--disregard-sqlfluffignores",
        is_flag=True,
        help="Perform the operation regardless of .sqlfluffignore configurations",
    )(f)
    return f


def _apply_quiet_option(quiet: bool, kwargs: dict[str, Any]) -> None:
    """Validate quiet and override configured verbosity."""
    if not quiet:
        return
    if kwargs["verbose"]:
        click.echo(
            "ERROR: The --quiet flag can only be used if --verbose is not set.",
        )
        sys.exit(EXIT_ERROR)
    kwargs["verbose"] = 0


def get_config(
    extra_config_path: Optional[str] = None,
    ignore_local_config: bool = False,
    **kwargs,
) -> FluffConfig:
    """Get a config object from kwargs."""
    plain_output = OutputStreamFormatter.should_produce_plain_output(kwargs["nocolor"])
    if kwargs.get("dialect"):
        try:
            # We're just making sure it exists at this stage.
            # It will be fetched properly in the linter.
            dialect_selector(kwargs["dialect"])
        except SQLFluffUserError as err:
            click.echo(
                OutputStreamFormatter.colorize_helper(
                    plain_output,
                    f"Error loading dialect '{kwargs['dialect']}': {str(err)}",
                    color=Color.red,
                )
            )
            sys.exit(EXIT_ERROR)
        except KeyError:
            click.echo(
                OutputStreamFormatter.colorize_helper(
                    plain_output,
                    f"Error: Unknown dialect '{kwargs['dialect']}'",
                    color=Color.red,
                )
            )
            sys.exit(EXIT_ERROR)

    library_path = kwargs.pop("library_path", None)

    if not kwargs.get("warn_unused_ignores", True):
        # If it's present AND True, then keep it, otherwise remove this so
        # that we default to the root config.
        del kwargs["warn_unused_ignores"]

    # Instantiate a config object (filtering out the nulls)
    overrides = {k: kwargs[k] for k in kwargs if kwargs[k] is not None}
    if library_path is not None:
        # Check for a null value
        if library_path.lower() == "none":
            library_path = None  # Set an explicit None value.
        # Set the global override
        overrides["library_path"] = library_path
    try:
        return FluffConfig.from_root(
            extra_config_path=extra_config_path,
            ignore_local_config=ignore_local_config,
            overrides=overrides,
            require_dialect=kwargs.pop("require_dialect", True),
        )
    except SQLFluffUserError as err:  # pragma: no cover
        click.echo(
            OutputStreamFormatter.colorize_helper(
                plain_output,
                f"Error loading config: {str(err)}",
                color=Color.red,
            )
        )
        sys.exit(EXIT_ERROR)


def get_linter_and_formatter(
    cfg: FluffConfig,
    output_stream: Optional[OutputStream] = None,
    show_lint_violations: bool = False,
    output_policy: Optional[OutputPolicy] = None,
) -> tuple[Linter, OutputStreamFormatter]:
    """Get a linter object given a config."""
    try:
        # We're just making sure it exists at this stage.
        # It will be fetched properly in the linter.
        dialect = cfg.get("dialect")
        if dialect:
            dialect_selector(dialect)
    except KeyError:  # pragma: no cover
        click.echo(f"Error: Unknown dialect '{cfg.get('dialect')}'")
        sys.exit(EXIT_ERROR)
    output_policy = output_policy or OutputPolicy(verbosity=cfg.get("verbose"))
    formatter = OutputStreamFormatter(
        output_stream=output_stream or make_output_stream(cfg),
        nocolor=cfg.get("nocolor"),
        output_policy=output_policy,
        output_line_length=cfg.get("output_line_length"),
        show_lint_violations=show_lint_violations,
    )
    return Linter(config=cfg, formatter=formatter), formatter


@click.group(
    context_settings={"help_option_names": ["-h", "--help"]},
    # NOTE: The code-block directive here looks a little odd in the CLI
    # but is a good balance between what appears in the CLI and what appears
    # in the auto generated docs for the CLI by sphinx.
    epilog="""Examples:\n
.. code-block:: sh

   sqlfluff lint --dialect postgres .\n
   sqlfluff lint --dialect mysql --rules ST05 my_query.sql\n
   sqlfluff fix --dialect sqlite --rules LT10,ST05 src/queries\n
   sqlfluff parse --dialect duckdb --templater jinja path/my_query.sql\n\n
""",
)
@click.version_option()
def cli() -> None:
    """SQLFluff is a modular SQL linter for humans."""


@cli.command()
@common_options
def version(**kwargs) -> None:
    """Show the version of sqlfluff."""
    c = get_config(**kwargs, require_dialect=False)
    if c.get("verbose") > 0:
        # Instantiate the linter
        lnt, formatter = get_linter_and_formatter(c)
        # Dispatch the detailed config from the linter.
        formatter.dispatch_config(lnt)
    else:
        # Otherwise just output the package version.
        click.echo(get_package_version(), color=c.get("color"))


@cli.command()
@common_options
def rules(**kwargs) -> None:
    """Show the current rules in use."""
    c = get_config(**kwargs, dialect="ansi")
    lnt, formatter = get_linter_and_formatter(c)
    try:
        click.echo(formatter.format_rules(lnt), color=c.get("color"))
    # No cover for clause covering poorly formatted rules.
    # Without creating a poorly formed plugin, these are hard to
    # test.
    except (SQLFluffUserError, AssertionError) as err:  # pragma: no cover
        click.echo(
            OutputStreamFormatter.colorize_helper(
                c.get("color"),
                f"Error loading rules: {str(err)}",
                color=Color.red,
            )
        )
        sys.exit(EXIT_ERROR)


@cli.command()
@common_options
def dialects(**kwargs) -> None:
    """Show the current dialects available."""
    c = get_config(**kwargs, require_dialect=False)
    _, formatter = get_linter_and_formatter(c)
    click.echo(formatter.format_dialects(dialect_readout), color=c.get("color"))


def dump_file_payload(filename: Optional[str], payload: str) -> None:
    """Write the output file content to stdout or file."""
    # If there's a file specified to write to, write to it.
    if filename:
        with open(filename, "w", encoding="utf-8") as out_file:
            out_file.write(payload)
    # Otherwise write to stdout
    else:
        click.echo(payload)


def _use_rust_engine(
    config: "FluffConfig", fmt: Optional[str]
) -> bool:  # pragma: no cover
    """Whether Rust should drive orchestration (discover/render/lex/parse).

    Gated by ``core.use_rust_engine`` (``False``/``auto``/``True``, default
    ``False``), and only for machine-readable output — the ``human`` format
    still uses the Python formatter path. ``auto`` degrades to Python when
    ``sqlfluffrs`` is missing; ``True`` warns if it's unavailable. Distinct
    from ``use_rust_parser`` (which gates only the parse *algorithm*).
    """
    val = config.get("use_rust_engine")
    if val in (False, "False", "false", 0, "0"):
        return False
    if fmt == FormatType.human.value:
        return False
    try:
        import sqlfluffrs

        has_rust = hasattr(sqlfluffrs, "engine_parse_paths")
    except ImportError:  # pragma: no cover
        has_rust = False
    if val in (True, "True", "true", 1, "1"):
        if not has_rust:  # pragma: no cover
            click.echo(
                "WARNING: use_rust_engine is set but the sqlfluffrs engine is "
                "unavailable; falling back to the Python path.",
                err=True,
            )
        return has_rust
    # "auto": use it when available.
    return has_rust


@cli.command()
@common_options
@core_options
@lint_options
@click.option(
    "-f",
    "--format",
    "format",
    default="human",
    type=click.Choice([ft.value for ft in FormatType], case_sensitive=False),
    help="What format to return the lint result in (default=human).",
)
@click.option(
    "--write-output",
    default=None,
    help=(
        "Optionally provide a filename to write the results to, mostly used in "
        "tandem with --format. NB: Setting an output file re-enables normal "
        "stdout logging."
    ),
)
@click.option(
    "--annotation-level",
    default="warning",
    type=click.Choice(["notice", "warning", "failure", "error"], case_sensitive=False),
    help=(
        'When format is set to "github-annotation" or "github-annotation-native", '
        'default annotation level (default="warning"). "failure" and "error" '
        "are equivalent. Any rules configured only as warnings will always come "
        'through with type "notice" regardless of this option.'
    ),
)
@click.option(
    "--nofail",
    is_flag=True,
    help=(
        "If set, the exit code will always be zero, regardless of violations "
        "found. This is potentially useful during rollout."
    ),
)
@click.option(
    "--recursion-limit",
    type=int,
    default=None,
    help="Set the Python recursion limit before linting.",
)
@click.argument("paths", nargs=-1, type=click.Path(allow_dash=True))
def lint(
    paths: tuple[str],
    format: str,
    write_output: Optional[str],
    annotation_level: str,
    nofail: bool,
    recursion_limit: Optional[int],
    disregard_sqlfluffignores: bool,
    quiet: bool = False,
    logger: Optional[logging.Logger] = None,
    bench: bool = False,
    processes: Optional[int] = None,
    disable_progress_bar: Optional[bool] = False,
    persist_timing: Optional[str] = None,
    extra_config_path: Optional[str] = None,
    ignore_local_config: bool = False,
    stdin_filename: Optional[str] = None,
    **kwargs,
) -> None:
    """Lint SQL files via passing a list of files or using stdin.

    PATH is the path to a sql file or directory to lint. This can be either a
    file ('path/to/file.sql'), a path ('directory/of/sql/files'), a single ('-')
    character to indicate reading from *stdin* or a dot/blank ('.'/' ') which will
    be interpreted like passing the current working directory as a path argument.

    Linting SQL files:

        sqlfluff lint path/to/file.sql
        sqlfluff lint directory/of/sql/files

    Linting a file via stdin (note the lone '-' character):

        cat path/to/file.sql | sqlfluff lint -
        echo 'select col from tbl' | sqlfluff lint -

    """
    _apply_quiet_option(quiet, kwargs)
    apply_recursion_limit(
        recursion_limit,
        extra_config_path=extra_config_path,
        ignore_local_config=ignore_local_config,
        kwargs=kwargs,
    )
    config = get_config(
        extra_config_path, ignore_local_config, require_dialect=False, **kwargs
    )
    non_human_output = (format != FormatType.human.value) or (write_output is not None)
    verbose = config.get("verbose")
    output_policy = OutputPolicy(
        verbosity=verbose,
        quiet=quiet,
        machine_output=format != FormatType.human.value,
    )
    file_output = None
    output_stream = make_output_stream(config, format, write_output)
    lnt, formatter = get_linter_and_formatter(
        config, output_stream, output_policy=output_policy
    )

    progress_bar_configuration.disable_progress_bar = bool(
        disable_progress_bar
    ) or not output_policy.allows(OutputKind.PROGRESS)

    formatter.dispatch_config(lnt)

    # Set up logging.
    set_logging_level(
        verbosity=verbose,
        formatter=formatter,
        logger=logger,
        stderr_output=non_human_output,
    )

    # Output the results as we go
    if not non_human_output:
        formatter.dispatch_message(
            format_linting_result_header(),
            OutputKind.VERBOSE,
            minimum_verbosity=1,
        )

    with lnt, PathAndUserErrorHandler(formatter):
        # add stdin if specified via lone '-'
        if ("-",) == paths:
            if stdin_filename:
                lnt.config = lnt.config.make_child_from_path(
                    stdin_filename, require_dialect=False
                )
            result = lnt.lint_string_wrapped(
                sys.stdin.read(), fname="stdin", stdin_filename=stdin_filename
            )
        else:
            result = lnt.lint_paths(
                paths,
                ignore_non_existent_files=False,
                ignore_files=not disregard_sqlfluffignores,
                processes=processes,
                # If we're just linting in the CLI, we don't need to retain the
                # raw file content. This allows us to reduce memory overhead.
                retain_files=False,
            )

    # Output the final stats
    if not non_human_output:
        formatter.dispatch_message(
            formatter.format_linting_stats(result),
            OutputKind.VERBOSE,
            minimum_verbosity=1,
        )

    if format == FormatType.json.value:
        file_output = json.dumps(result.as_records())
    elif format == FormatType.yaml.value:
        file_output = yaml.dump(
            result.as_records(),
            sort_keys=False,
            allow_unicode=True,
        )
    elif format == FormatType.none.value:
        file_output = ""
    elif format == FormatType.github_annotation.value:
        if annotation_level == "error":
            annotation_level = "failure"

        github_result = []
        for record in result.as_records():
            filepath = record["filepath"]
            for violation in record["violations"]:
                # NOTE: The output format is designed for this GitHub action:
                # https://github.com/yuzutech/annotations-action
                # It is similar, but not identical, to the native GitHub format:
                # https://docs.github.com/en/rest/reference/checks#annotations-items
                github_result.append(
                    {
                        "file": filepath,
                        "start_line": violation["start_line_no"],
                        "start_column": violation["start_line_pos"],
                        # NOTE: There should always be a start, there _may_ not be an
                        # end, so in that case we default back to just reusing
                        # the start.
                        "end_line": violation.get(
                            "end_line_no", violation["start_line_no"]
                        ),
                        "end_column": violation.get(
                            "end_line_pos", violation["start_line_pos"]
                        ),
                        "title": "SQLFluff",
                        "message": f"{violation['code']}: {violation['description']}",
                        # The annotation_level is configurable, but will only apply
                        # to any SQLFluff rules which have not been downgraded
                        # to warnings using the `warnings` config value. Any which have
                        # been set to warn rather than fail will always be given the
                        # `notice` annotation level in the serialised result.
                        "annotation_level": (
                            annotation_level if not violation["warning"] else "notice"
                        ),
                    }
                )
        file_output = json.dumps(github_result)
    elif format == FormatType.github_annotation_native.value:
        if annotation_level == "failure":
            annotation_level = "error"

        github_result_native = []
        for record in result.as_records():
            filepath = record["filepath"]

            # Add a group, titled with the filename
            if record["violations"]:
                github_result_native.append(f"::group::{filepath}")

            for violation in record["violations"]:
                # NOTE: The output format is designed for GitHub action:
                # https://docs.github.com/en/actions/using-workflows/workflow-commands-for-github-actions#setting-a-notice-message

                # The annotation_level is configurable, but will only apply
                # to any SQLFluff rules which have not been downgraded
                # to warnings using the `warnings` config value. Any which have
                # been set to warn rather than fail will always be given the
                # `notice` annotation level in the serialised result.
                line = "::notice " if violation["warning"] else f"::{annotation_level} "

                line += "title=SQLFluff,"
                line += f"file={filepath},"
                line += f"line={violation['start_line_no']},"
                line += f"col={violation['start_line_pos']}"
                if "end_line_no" in violation:
                    line += f",endLine={violation['end_line_no']}"
                if "end_line_pos" in violation:
                    line += f",endColumn={violation['end_line_pos']}"
                line += "::"
                line += f"{violation['code']}: {violation['description']}"
                if violation["name"]:
                    line += f" [{violation['name']}]"

                github_result_native.append(line)

            # Close the group
            if record["violations"]:
                github_result_native.append("::endgroup::")

        file_output = "\n".join(github_result_native)
    elif format == FormatType.sarif.value:
        # SARIF (Static Analysis Results Interchange Format) 2.1.0
        # https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html
        from datetime import datetime, timezone

        sarif_rules: List[Dict[str, Any]] = []
        sarif_results: List[Dict[str, Any]] = []
        rules_seen = set()

        for record in result.as_records():
            filepath = record["filepath"]
            for violation in record["violations"]:
                rule_id = violation["code"]

                # Add rule to rules array (only once per unique rule)
                if rule_id not in rules_seen:
                    rule_info = {
                        "id": rule_id,
                        "name": rule_id,
                        "shortDescription": {"text": violation["name"] or rule_id},
                        "fullDescription": {"text": violation["description"]},
                        "defaultConfiguration": {
                            "level": "note" if violation["warning"] else "error"
                        },
                    }
                    # Only rules have docs pages, not errors such as PRS or TMP.
                    if re.fullmatch(r"[A-Z]{2}\d\d", str(rule_id)):
                        rule_info["helpUri"] = (
                            "https://docs.sqlfluff.com/en/stable/perma/rule/"
                            f"{rule_id}.html"
                        )
                    sarif_rules.append(rule_info)
                    rules_seen.add(rule_id)

                # Create result for this violation
                sarif_result: Dict[str, Any] = {
                    "ruleId": rule_id,
                    "level": "note" if violation["warning"] else "error",
                    "message": {"text": f"{rule_id}: {violation['description']}"},
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {
                                    "uri": filepath,
                                    "uriBaseId": "%SRCROOT%",
                                },
                                "region": {
                                    "startLine": violation["start_line_no"],
                                    "startColumn": violation["start_line_pos"],
                                },
                            }
                        }
                    ],
                }

                # Add end position if available
                if "end_line_no" in violation:
                    # Type-safe access to nested dict structure
                    location = cast(Dict[str, Any], sarif_result["locations"][0])
                    physical_location = cast(
                        Dict[str, Any], location["physicalLocation"]
                    )
                    region = cast(Dict[str, Any], physical_location["region"])
                    region["endLine"] = violation["end_line_no"]
                if "end_line_pos" in violation:
                    # Type-safe access to nested dict structure
                    location = cast(Dict[str, Any], sarif_result["locations"][0])
                    physical_location = cast(
                        Dict[str, Any], location["physicalLocation"]
                    )
                    region = cast(Dict[str, Any], physical_location["region"])
                    region["endColumn"] = violation["end_line_pos"]

                sarif_results.append(sarif_result)

        # Build complete SARIF document
        sarif_output = {
            "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/Schemata/sarif-schema-2.1.0.json",
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {
                        "driver": {
                            "name": "SQLFluff",
                            "version": get_package_version(),
                            "informationUri": "https://sqlfluff.com/",
                            "rules": sarif_rules,
                        }
                    },
                    "results": sarif_results,
                    "invocations": [
                        {
                            "executionSuccessful": True,
                            "startTimeUtc": datetime.now(timezone.utc).isoformat(),
                            "endTimeUtc": datetime.now(timezone.utc).isoformat(),
                        }
                    ],
                }
            ],
        }

        file_output = json.dumps(sarif_output, indent=2)
    elif format == FormatType.gitlab.value:
        # GitLab Code Quality report format (Code Climate compatible):
        # https://docs.gitlab.com/ci/testing/code_quality/#code-quality-report-format
        gitlab_result = []
        severity = {
            "notice": "info",
            "warning": "major",
            "failure": "critical",
            "error": "critical",
        }[annotation_level]
        for record in result.as_records():
            try:
                filepath = os.path.relpath(record["filepath"])
            except ValueError:
                # Windows paths on different drives have no relative representation.
                filepath = record["filepath"]
            filepath = filepath.replace("\\", "/")
            for violation in record["violations"]:
                gitlab_result.append(
                    {
                        "check_name": str(violation["code"]),
                        "description": f"{violation['code']}: {violation['description']}",
                        # The annotation_level is configurable, but will only apply
                        # to any SQLFluff rules which have not been downgraded
                        # to warnings using the `warnings` config value. Any which have
                        # been set to warn rather than fail will always be given the
                        # `info` annotation level in the serialised result.
                        "severity": severity if not violation["warning"] else "info",
                        "fingerprint": hashlib.md5(
                            ":".join(
                                [
                                    filepath,
                                    str(violation["code"]),
                                    str(violation["start_line_no"]),
                                    str(violation["start_line_pos"]),
                                ]
                            ).encode("utf-8"),
                            usedforsecurity=False,
                        ).hexdigest(),
                        "location": {
                            "path": filepath,
                            "positions": {
                                "begin": {
                                    "line": violation["start_line_no"],
                                    "column": violation["start_line_pos"],
                                },
                                "end": {
                                    "line": violation.get(
                                        "end_line_no", violation["start_line_no"]
                                    ),
                                    "column": violation.get(
                                        "end_line_pos", violation["start_line_pos"]
                                    ),
                                },
                            },
                        },
                    }
                )
        file_output = json.dumps(gitlab_result, indent=2)

    if file_output:
        dump_file_payload(write_output, file_output)

    if persist_timing:
        result.persist_timing_records(persist_timing)

    output_stream.close()
    if bench and not non_human_output:
        click.echo("==== overall timings ====")
        click.echo(formatter.cli_table([("Clock time", result.total_time)]))
        timing_summary = result.timing_summary()
        for step in timing_summary:
            click.echo(f"=== {step} ===")
            click.echo(
                formatter.cli_table(timing_summary[step].items(), cols=3, col_width=20)
            )

    if not nofail:
        if not non_human_output:
            formatter.completion_message()
        exit_code = result.stats(EXIT_FAIL, EXIT_SUCCESS)["exit code"]
        assert isinstance(exit_code, int), "result.stats error code must be integer."
        # If large_file_skip_fail is set and files were skipped, fail.
        if result.files_skipped and config.get("large_file_skip_fail"):
            exit_code = max(exit_code, EXIT_FAIL)
        sys.exit(exit_code)
    else:
        sys.exit(EXIT_SUCCESS)


def do_fixes(
    result: LintingResult,
    formatter: Optional[OutputStreamFormatter] = None,
    fixed_file_suffix: str = "",
) -> bool:
    """Actually do the fixes."""
    if formatter:
        formatter.dispatch_message("Persisting Changes...", OutputKind.STATUS)
    res = result.persist_changes(
        formatter=formatter, fixed_file_suffix=fixed_file_suffix
    )
    if all(res.values()):
        if formatter:
            formatter.dispatch_message(
                "Done. Please check your files to confirm.", OutputKind.STATUS
            )
        return True
    # If some failed then return false
    click.echo(
        "Done. Some operations failed. Please check your files to confirm."
    )  # pragma: no cover
    click.echo(
        "Some errors cannot be fixed or there is another error blocking it."
    )  # pragma: no cover
    return False  # pragma: no cover


def _handle_unparsable(
    fix_even_unparsable: bool,
    initial_exit_code: int,
    linting_result: LintingResult,
    formatter: OutputStreamFormatter,
):
    """Handles the treatment of files with templating and parsing issues.

    By default, any files with templating or parsing errors shouldn't have
    fixes attempted - because we can't guarantee the validity of the fixes.

    This method returns 1 if there are any files with templating or parse errors after
    filtering, else 0 (Intended as a process exit code). If `fix_even_unparsable` is
    set then it just returns whatever the pre-existing exit code was.

    NOTE: This method mutates the LintingResult so that future use of the object
    has updated violation counts which can be used for other exit code calcs.
    """
    if fix_even_unparsable:
        # If we're fixing even when unparsable, don't perform any filtering.
        return initial_exit_code
    total_errors, num_filtered_errors = linting_result.count_tmp_prs_errors()
    linting_result.discard_fixes_for_lint_errors_in_files_with_tmp_or_prs_errors()

    # Get the actual templating/parsing errors for detailed reporting
    # Get violations using types parameter by accessing files directly
    tmp_prs_errors_by_file: dict[str, list[SQLBaseError]] = {}
    for path in linting_result.paths:
        for linted_file in path.files:
            file_errors: list[SQLBaseError] = linted_file.get_violations(
                types=TMP_PRS_ERROR_TYPES
            )
            tmp_prs_errors_by_file.setdefault(linted_file.path, []).extend(file_errors)

        # If no files retained, get from records as fallback
        if not path.files and hasattr(path, "_records"):
            for record in path._records:
                record_errors: list[SQLBaseError] = []
                for v_dict in record.get("violations", []):
                    if v_dict.get("code") in ("TMP", "PRS"):
                        # Extract and convert values to proper types
                        code = v_dict["code"]
                        description = str(cast(str, v_dict["description"]))
                        line_no = int(cast(Union[str, int], v_dict["start_line_no"]))
                        line_pos = int(cast(Union[str, int], v_dict["start_line_pos"]))

                        error: SQLBaseError
                        if code == "TMP":
                            error = SQLTemplaterError(
                                description=description,
                                line_no=line_no,
                                line_pos=line_pos,
                            )
                        else:  # PRS
                            error = SQLParseError(
                                description=description,
                                line_no=line_no,
                                line_pos=line_pos,
                            )
                        record_errors.append(error)
                if record_errors:
                    tmp_prs_errors_by_file[record["filepath"]] = record_errors

    formatter.print_out_residual_error_counts(
        total_errors, num_filtered_errors, tmp_prs_errors_by_file, force_stderr=True
    )
    return EXIT_FAIL if num_filtered_errors else EXIT_SUCCESS


def _stdin_fix(
    linter: Linter,
    formatter: OutputStreamFormatter,
    fix_even_unparsable: bool,
    stdin_filename: Optional[str] = None,
) -> None:
    """Handle fixing from stdin."""
    exit_code = EXIT_SUCCESS
    stdin = sys.stdin.read()

    result = linter.lint_string_wrapped(
        stdin, fname="stdin", fix=True, stdin_filename=stdin_filename
    )
    templater_error = result.num_violations(types=SQLTemplaterError) > 0
    unfixable_error = result.num_violations(types=SQLLintError, fixable=False) > 0

    exit_code = _handle_unparsable(fix_even_unparsable, exit_code, result, formatter)

    if result.num_violations(types=SQLLintError, fixable=True) > 0:
        stdout = result.paths[0].files[0].fix_string()[0]
    else:
        stdout = stdin

    if templater_error:
        click.echo(
            formatter.colorize(
                "Fix aborted due to unparsable template variables.",
                Color.red,
            ),
            err=True,
        )
        click.echo(
            formatter.colorize(
                "Use --FIX-EVEN-UNPARSABLE' to attempt to fix the SQL anyway.",
                Color.red,
            ),
            err=True,
        )

    if unfixable_error:
        click.echo(
            formatter.colorize("Unfixable violations detected.", Color.red),
            err=True,
        )

    click.echo(stdout, nl=False)
    sys.exit(EXIT_FAIL if templater_error or unfixable_error else exit_code)


def _paths_fix(
    linter: Linter,
    formatter: OutputStreamFormatter,
    paths,
    processes,
    fix_even_unparsable,
    fixed_suffix,
    bench,
    show_lint_violations,
    check: bool = False,
    persist_timing: Optional[str] = None,
    ignore_files: bool = True,
) -> None:
    """Handle fixing from paths."""
    # Lint the paths (not with the fix argument at this stage), outputting as we go.
    formatter.dispatch_message(
        "==== finding fixable violations ====", OutputKind.STATUS
    )
    exit_code = EXIT_SUCCESS

    with PathAndUserErrorHandler(formatter):
        result: LintingResult = linter.lint_paths(
            paths,
            fix=True,
            ignore_non_existent_files=False,
            ignore_files=ignore_files,
            processes=processes,
            # If --check is set, then don't apply any fixes until the end.
            apply_fixes=not check,
            fixed_file_suffix=fixed_suffix,
            fix_even_unparsable=fix_even_unparsable,
            # If --check is not set, then don't apply any fixes until the end.
            # NOTE: This should enable us to limit the memory overhead of keeping
            # a large parsed project in memory unless necessary.
            retain_files=check,
        )

    exit_code = _handle_unparsable(fix_even_unparsable, exit_code, result, formatter)

    # NB: We filter to linting violations here, because they're
    # the only ones which can be potentially fixed.
    violation_records = result.as_records()
    num_fixable = sum(
        # Coerce to boolean so that we effectively count the ones which have fixes.
        bool(v.get("fixes", []))
        for rec in violation_records
        for v in rec["violations"]
    )

    if num_fixable > 0:
        if check:
            formatter.dispatch_message("==== fixing violations ====", OutputKind.STATUS)

        formatter.dispatch_message(
            f"{num_fixable} fixable linting violations found", OutputKind.ACTION
        )

        if check:
            click.echo(
                "Are you sure you wish to attempt to fix these? [Y/n] ", nl=False
            )
            c = click.getchar().lower()
            click.echo("...")
            if c in ("y", "\r", "\n"):
                formatter.dispatch_message("Attempting fixes...", OutputKind.STATUS)
                success = do_fixes(
                    result,
                    formatter,
                    fixed_file_suffix=fixed_suffix,
                )
                if not success:
                    sys.exit(EXIT_FAIL)  # pragma: no cover
                else:
                    formatter.completion_message()
            elif c == "n":
                click.echo("Aborting...")
                exit_code = EXIT_FAIL
            else:  # pragma: no cover
                click.echo("Invalid input, please enter 'Y' or 'N'")
                click.echo("Aborting...")
                exit_code = EXIT_FAIL
    else:
        formatter.dispatch_message(
            "==== no fixable linting violations found ====", OutputKind.STATUS
        )
        formatter.completion_message()

    num_unfixable = sum(p.num_unfixable_lint_errors for p in result.paths)
    if num_unfixable > 0:
        formatter.dispatch_message(
            "  [{} unfixable linting violations found]".format(num_unfixable),
            OutputKind.DIAGNOSTIC,
        )
        exit_code = max(exit_code, EXIT_FAIL)

    if bench:
        click.echo("==== overall timings ====")
        click.echo(formatter.cli_table([("Clock time", result.total_time)]))
        timing_summary = result.timing_summary()
        for step in timing_summary:
            click.echo(f"=== {step} ===")
            click.echo(
                formatter.cli_table(timing_summary[step].items(), cols=3, col_width=20)
            )

    if show_lint_violations:
        click.echo("==== lint for unfixable violations ====")
        for record in result.as_records():
            # Non fixable linting errors _have_ a `fixes` value, but it's an empty list.
            non_fixable = [
                v for v in record["violations"] if v.get("fixes", None) == []
            ]
            click.echo(
                formatter.format_filename(record["filepath"], success=(not non_fixable))
            )
            for violation in non_fixable:
                click.echo(formatter.format_violation(violation))

    if persist_timing:
        result.persist_timing_records(persist_timing)

    # If large_file_skip_fail is set and files were skipped, fail.
    if result.files_skipped and linter.config.get("large_file_skip_fail"):
        exit_code = max(exit_code, EXIT_FAIL)

    sys.exit(exit_code)


@cli.command()
@common_options
@core_options
@lint_options
@click.option(
    "-f",
    "--force",
    is_flag=True,
    help=(
        "[DEPRECATED - From 3.0 onward this is the default behaviour] "
        "Apply fixes will also be applied file by file, during the "
        "linting process, rather than waiting until all files are "
        "linted before fixing."
    ),
)
@click.option(
    "--check",
    is_flag=True,
    help=(
        "Analyse all files and ask for confirmation before applying "
        "any fixes. Fixes will be applied all together at the end of "
        "the operation."
    ),
)
@click.option(
    "-x",
    "--fixed-suffix",
    default=None,
    help="An optional suffix to add to fixed files.",
)
@click.option(
    "--FIX-EVEN-UNPARSABLE",
    is_flag=True,
    default=None,
    help=(
        "Enables fixing of files that have templating or parse errors. "
        "Note that the similar-sounding '--ignore' or 'noqa' features merely "
        "prevent errors from being *displayed*. For safety reasons, the 'fix'"
        "command will not make any fixes in files that have templating or parse "
        "errors unless '--FIX-EVEN-UNPARSABLE' is enabled on the command line"
        "or in the .sqlfluff config file."
    ),
)
@click.option(
    "--show-lint-violations",
    is_flag=True,
    help="Show lint violations",
)
@click.option(
    "--recursion-limit",
    type=int,
    default=None,
    help="Set the Python recursion limit before fixing.",
)
@click.argument("paths", nargs=-1, type=click.Path(allow_dash=True))
def fix(
    force: bool,
    paths: tuple[str],
    disregard_sqlfluffignores: bool,
    recursion_limit: Optional[int],
    check: bool = False,
    bench: bool = False,
    quiet: bool = False,
    fixed_suffix: Optional[str] = None,
    logger: Optional[logging.Logger] = None,
    processes: Optional[int] = None,
    disable_progress_bar: Optional[bool] = False,
    persist_timing: Optional[str] = None,
    extra_config_path: Optional[str] = None,
    ignore_local_config: bool = False,
    show_lint_violations: bool = False,
    stdin_filename: Optional[str] = None,
    **kwargs,
) -> None:
    """Fix SQL files.

    PATH is the path to a sql file or directory to lint. This can be either a
    file ('path/to/file.sql'), a path ('directory/of/sql/files'), a single ('-')
    character to indicate reading from *stdin* or a dot/blank ('.'/' ') which will
    be interpreted like passing the current working directory as a path argument.
    """
    _apply_quiet_option(quiet, kwargs)
    apply_recursion_limit(
        recursion_limit,
        extra_config_path=extra_config_path,
        ignore_local_config=ignore_local_config,
        kwargs=kwargs,
    )
    # some quick checks
    fixing_stdin = ("-",) == paths
    config = get_config(
        extra_config_path, ignore_local_config, require_dialect=False, **kwargs
    )
    if fixed_suffix is None:
        configured_suffix = config.get("fixed_suffix", default="")
        fixed_suffix = "" if configured_suffix is None else str(configured_suffix)
    fix_even_unparsable = config.get("fix_even_unparsable")
    verbose = config.get("verbose")
    output_policy = OutputPolicy(verbosity=verbose, quiet=quiet)
    output_stream = make_output_stream(
        config, None, os.devnull if fixing_stdin else None
    )
    lnt, formatter = get_linter_and_formatter(
        config,
        output_stream,
        show_lint_violations,
        output_policy=output_policy,
    )

    progress_bar_configuration.disable_progress_bar = bool(
        disable_progress_bar
    ) or not output_policy.allows(OutputKind.PROGRESS)

    formatter.dispatch_config(lnt)

    # Set up logging.
    set_logging_level(
        verbosity=verbose,
        formatter=formatter,
        logger=logger,
        stderr_output=fixing_stdin,
    )

    if force:
        click.echo(
            formatter.colorize(
                "The -f/--force option is deprecated as it is now the "
                "default behaviour.",
                Color.red,
            ),
            err=True,
        )

    with lnt, PathAndUserErrorHandler(formatter):
        # handle stdin case. should output formatted sql to stdout and nothing else.
        if fixing_stdin:
            if stdin_filename:
                lnt.config = lnt.config.make_child_from_path(
                    stdin_filename, require_dialect=False
                )
            _stdin_fix(lnt, formatter, fix_even_unparsable, stdin_filename)
        else:
            _paths_fix(
                lnt,
                formatter,
                paths,
                processes,
                fix_even_unparsable,
                fixed_suffix,
                bench,
                show_lint_violations,
                check=check,
                persist_timing=persist_timing,
                ignore_files=not disregard_sqlfluffignores,
            )


@cli.command(name="format")
@common_options
@core_options
@lint_options
@click.option(
    "-x",
    "--fixed-suffix",
    default=None,
    help="An optional suffix to add to fixed files.",
)
@click.option(
    "--recursion-limit",
    type=int,
    default=None,
    help="Set the Python recursion limit before formatting.",
)
@click.argument("paths", nargs=-1, type=click.Path(allow_dash=True))
def cli_format(
    paths: tuple[str],
    disregard_sqlfluffignores: bool,
    recursion_limit: Optional[int],
    quiet: bool = False,
    bench: bool = False,
    fixed_suffix: Optional[str] = None,
    logger: Optional[logging.Logger] = None,
    processes: Optional[int] = None,
    disable_progress_bar: Optional[bool] = False,
    persist_timing: Optional[str] = None,
    extra_config_path: Optional[str] = None,
    ignore_local_config: bool = False,
    stdin_filename: Optional[str] = None,
    **kwargs,
) -> None:
    """Autoformat SQL files.

    This effectively force applies `sqlfluff fix` with a known subset of fairly
    stable rules. Enabled rules are ignored, but rule exclusions (via CLI) or
    config are still respected.

    PATH is the path to a sql file or directory to lint. This can be either a
    file ('path/to/file.sql'), a path ('directory/of/sql/files'), a single ('-')
    character to indicate reading from *stdin* or a dot/blank ('.'/' ') which will
    be interpreted like passing the current working directory as a path argument.
    """
    _apply_quiet_option(quiet, kwargs)
    apply_recursion_limit(
        recursion_limit,
        extra_config_path=extra_config_path,
        ignore_local_config=ignore_local_config,
        kwargs=kwargs,
    )
    # some quick checks
    fixing_stdin = ("-",) == paths

    if kwargs.get("rules"):
        click.echo(
            "Specifying rules is not supported for sqlfluff format.",
        )
        sys.exit(EXIT_ERROR)

    # Override rules for sqlfluff format
    kwargs["rules"] = (
        # All of the capitalisation rules
        "capitalisation,"
        # All of the layout rules
        "layout,"
        # Safe rules from other groups
        "ambiguous.union,"
        "convention.not_equal,"
        "convention.coalesce,"
        "convention.select_trailing_comma,"
        "convention.is_null,"
        "jinja.padding,"
        "structure.distinct,"
    )

    config = get_config(
        extra_config_path, ignore_local_config, require_dialect=False, **kwargs
    )
    if fixed_suffix is None:
        configured_suffix = config.get("fixed_suffix", default="")
        fixed_suffix = "" if configured_suffix is None else str(configured_suffix)
    verbose = config.get("verbose")
    output_policy = OutputPolicy(verbosity=verbose, quiet=quiet)
    output_stream = make_output_stream(
        config, None, os.devnull if fixing_stdin else None
    )
    lnt, formatter = get_linter_and_formatter(
        config, output_stream, output_policy=output_policy
    )

    progress_bar_configuration.disable_progress_bar = bool(
        disable_progress_bar
    ) or not output_policy.allows(OutputKind.PROGRESS)

    formatter.dispatch_config(lnt)

    # Set up logging.
    set_logging_level(
        verbosity=verbose,
        formatter=formatter,
        logger=logger,
        stderr_output=fixing_stdin,
    )

    with lnt, PathAndUserErrorHandler(formatter):
        # handle stdin case. should output formatted sql to stdout and nothing else.
        if fixing_stdin:
            if stdin_filename:
                lnt.config = lnt.config.make_child_from_path(
                    stdin_filename, require_dialect=False
                )
            _stdin_fix(
                lnt, formatter, fix_even_unparsable=False, stdin_filename=stdin_filename
            )
        else:
            _paths_fix(
                lnt,
                formatter,
                paths,
                processes,
                fix_even_unparsable=False,
                fixed_suffix=fixed_suffix,
                bench=bench,
                show_lint_violations=False,
                persist_timing=persist_timing,
                ignore_files=not disregard_sqlfluffignores,
            )


def quoted_presenter(dumper, data):
    """Re-presenter which always double quotes string values needing escapes."""
    if "\n" in data or "\t" in data or "'" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style='"')
    else:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="")


@cli.command()
@common_options
@core_options
@click.argument("path", nargs=1, type=click.Path(allow_dash=True))
@click.option(
    "--recursion-limit",
    type=int,
    default=None,
    help="Set the Python recursion limit before parsing.",
)
@click.option(
    "-c",
    "--code-only",
    is_flag=True,
    help="Output only the code elements of the parse tree.",
)
@click.option(
    "-m",
    "--include-meta",
    is_flag=True,
    help=(
        "Include meta segments (indents, dedents and placeholders) in the output. "
        "When outputting JSON or YAML, this also includes position information for "
        "each segment with six fields: start_line_no, start_line_pos, start_file_pos, "
        "end_line_no, end_line_pos, and end_file_pos."
    ),
)
@click.option(
    "-f",
    "--format",
    default=FormatType.human.value,
    type=click.Choice(
        [
            FormatType.human.value,
            FormatType.json.value,
            FormatType.yaml.value,
            FormatType.none.value,
        ],
        case_sensitive=False,
    ),
    help="What format to return the parse result in.",
)
@click.option(
    "--write-output",
    default=None,
    help=(
        "Optionally provide a filename to write the results to, mostly used in "
        "tandem with --format. NB: Setting an output file re-enables normal "
        "stdout logging."
    ),
)
@click.option(
    "--parse-statistics",
    is_flag=True,
    help=(
        "Set this flag to enabled detailed debugging readout "
        "on the use of terminators in the parser."
    ),
)
@click.option(
    "--nofail",
    is_flag=True,
    help=(
        "If set, the exit code will always be zero, regardless of violations "
        "found. This is potentially useful during rollout."
    ),
)
def parse(
    path: str,
    code_only: bool,
    include_meta: bool,
    format: str,
    write_output: Optional[str],
    bench: bool,
    nofail: bool,
    recursion_limit: Optional[int],
    logger: Optional[logging.Logger] = None,
    extra_config_path: Optional[str] = None,
    ignore_local_config: bool = False,
    parse_statistics: bool = False,
    stdin_filename: Optional[str] = None,
    **kwargs,
) -> None:
    """Parse SQL files and just spit out the result.

    PATH is the path to a sql file or directory to lint. This can be either a
    file ('path/to/file.sql'), a path ('directory/of/sql/files'), a single ('-')
    character to indicate reading from *stdin* or a dot/blank ('.'/' ') which will
    be interpreted like passing the current working directory as a path argument.
    """
    apply_recursion_limit(
        recursion_limit,
        extra_config_path=extra_config_path,
        ignore_local_config=ignore_local_config,
        kwargs=kwargs,
    )
    c = get_config(
        extra_config_path, ignore_local_config, require_dialect=False, **kwargs
    )
    # We don't want anything else to be logged if we want json or yaml output
    # unless we're writing to a file.
    non_human_output = (format != FormatType.human.value) or (write_output is not None)
    output_stream = make_output_stream(c, format, write_output)
    lnt, formatter = get_linter_and_formatter(c, output_stream)
    verbose = c.get("verbose")

    progress_bar_configuration.disable_progress_bar = True

    formatter.dispatch_config(lnt)

    # Set up logging.
    set_logging_level(
        verbosity=verbose,
        formatter=formatter,
        logger=logger,
        stderr_output=non_human_output,
    )

    # EXPERIMENTAL: let Rust drive discover→render→lex→parse for machine-readable
    # output. On success this exits directly; on failure under `auto` (for a path)
    # it falls through to the Python path below. `--include-meta` needs position
    # info the Rust record path doesn't emit yet, and `--parse-statistics`
    # timing isn't collected by the Rust path, so both stay on the Python path.
    if (
        _use_rust_engine(c, format) and not include_meta and not parse_statistics
    ):  # pragma: no cover
        import sqlfluffrs

        force = str(c.get("use_rust_engine")) in ("True", "true", "1")
        try:
            if path == "-":
                stdin_config = lnt.config
                if stdin_filename:
                    stdin_config = stdin_config.make_child_from_path(
                        stdin_filename, require_dialect=False
                    )
                results: Optional[list] = sqlfluffrs.engine_parse_paths(
                    ["-"],
                    stdin_config,
                    formatter,
                    stdin_content=sys.stdin.read(),
                    stdin_filename=stdin_filename or "stdin",
                    code_only=code_only,
                    include_meta=include_meta,
                )
            else:
                results = sqlfluffrs.engine_parse_paths(
                    [path],
                    lnt.config,
                    formatter,
                    code_only=code_only,
                    include_meta=include_meta,
                )
        except SQLFluffUserError as err:
            # Mirror PathAndUserErrorHandler: a user error (e.g. no dialect
            # specified) is reported cleanly with no traceback.
            click.echo(
                "\nUser Error: " + formatter.colorize(str(err), Color.red),
                err=True,
            )
            sys.exit(EXIT_ERROR)
        except Exception as err:  # noqa: BLE001
            # Can't re-read stdin after consuming it, so a stdin failure always
            # propagates; a path failure under `auto` degrades to Python.
            if force or path == "-":
                raise
            logging.getLogger("sqlfluff").warning(
                "Rust engine failed (%s); falling back to the Python path.", err
            )
            results = None

        if results is not None:
            parsed_strings_dict = [
                {"filepath": d["fname"], "segments": d["segments"]} for d in results
            ]
            # The violations in `results` have already been filtered against
            # the `ignore`/`warnings` config settings Rust-side (mirroring
            # `_get_filtered_parse_violations`), so raw counts drive the exit
            # code. Inline `noqa` comments are not yet honored on this path.
            violations_count = sum(
                len(d["templater_violations"])
                + len(d["lex_errors"])
                + len(d["parse_errors"])
                for d in results
            )
            if format == FormatType.yaml.value:
                yaml.add_representer(str, quoted_presenter)
                file_output = yaml.dump(
                    parsed_strings_dict, sort_keys=False, allow_unicode=True
                )
            elif format == FormatType.json.value:
                file_output = json.dumps(parsed_strings_dict)
            else:
                file_output = ""
            dump_file_payload(write_output, file_output)
            if violations_count > 0 and not nofail:
                sys.exit(EXIT_FAIL)
            else:
                sys.exit(EXIT_SUCCESS)

    t0 = time.monotonic()

    # handle stdin if specified via lone '-'
    with PathAndUserErrorHandler(formatter):
        if "-" == path:
            file_config = lnt.config
            if stdin_filename:
                file_config = file_config.make_child_from_path(
                    stdin_filename, require_dialect=False
                )
            parsed_strings = [
                lnt.parse_string(
                    sys.stdin.read(),
                    "stdin",
                    config=file_config,
                    parse_statistics=parse_statistics,
                ),
            ]
        else:
            # A single path must be specified for this command
            parsed_strings = list(
                lnt.parse_path(
                    path=path,
                    parse_statistics=parse_statistics,
                )
            )

    total_time = time.monotonic() - t0
    violations_count = 0
    allowed_rules_ref_map_cache: dict[int, dict[str, set[str]]] = {}

    # iterative print for human readout
    if format == FormatType.human.value:
        violations_count = formatter.print_out_violations_and_timing(
            output_stream,
            bench,
            code_only,
            total_time,
            parsed_strings,
            lambda parsed_string: _get_filtered_parse_violations(
                parsed_string, lnt, allowed_rules_ref_map_cache
            ),
        )
    else:
        parsed_strings_dict = []
        for parsed_string in parsed_strings:
            # TODO: Multiple variants aren't yet supported here in the non-human
            # output of the parse command.
            root_variant = parsed_string.root_variant()
            # Updating violation count ensures the correct return code below.
            violations_count += len(
                _get_filtered_parse_violations(
                    parsed_string, lnt, allowed_rules_ref_map_cache
                )
            )
            if root_variant:
                assert root_variant.tree
                segments = root_variant.tree.as_record(
                    code_only=code_only,
                    show_raw=True,
                    include_meta=include_meta,
                    include_position=include_meta,
                )
            else:
                # Parsing failed - return null for segments.
                segments = None
            parsed_strings_dict.append(
                {"filepath": parsed_string.fname, "segments": segments}
            )

        if format == FormatType.yaml.value:
            # For yaml dumping always dump double quoted strings if they contain
            # tabs or newlines.
            yaml.add_representer(str, quoted_presenter)
            file_output = yaml.dump(
                parsed_strings_dict,
                sort_keys=False,
                allow_unicode=True,
            )
        elif format == FormatType.json.value:
            file_output = json.dumps(parsed_strings_dict)
        elif format == FormatType.none.value:
            file_output = ""

        # Dump the output to stdout or to file as appropriate.
        dump_file_payload(write_output, file_output)

    if violations_count > 0 and not nofail:
        sys.exit(EXIT_FAIL)  # pragma: no cover
    else:
        sys.exit(EXIT_SUCCESS)


@cli.command()
@common_options
@core_options
@click.argument("path", nargs=1, type=click.Path(allow_dash=True))
def render(
    path: str,
    bench: bool,
    logger: Optional[logging.Logger] = None,
    extra_config_path: Optional[str] = None,
    ignore_local_config: bool = False,
    stdin_filename: Optional[str] = None,
    **kwargs,
) -> None:
    """Render SQL files and just spit out the result.

    PATH is the path to a sql file. This should be either a single file
    file ('path/to/file.sql') or a single ('-') character to indicate reading
    from *stdin*.
    """
    c = get_config(
        extra_config_path, ignore_local_config, require_dialect=False, **kwargs
    )
    # We don't want anything else to be logged if we want json or yaml output
    # unless we're writing to a file.
    output_stream = make_output_stream(c, None, None)
    lnt, formatter = get_linter_and_formatter(c, output_stream)
    verbose = c.get("verbose")

    progress_bar_configuration.disable_progress_bar = True

    formatter.dispatch_config(lnt)

    # Set up logging.
    set_logging_level(
        verbosity=verbose,
        formatter=formatter,
        logger=logger,
        stderr_output=False,
    )

    # handle stdin if specified via lone '-'
    with PathAndUserErrorHandler(formatter):
        if "-" == path:
            raw_sql = sys.stdin.read()
            fname = "stdin"
            file_config = lnt.config
            if stdin_filename:
                file_config = file_config.make_child_from_path(
                    stdin_filename, require_dialect=False
                )
        else:
            try:
                raw_sql, file_config, _ = lnt.load_raw_file_and_config(path, lnt.config)
            except SQLFluffSkipFile as skip_file_err:
                skip_file_err.log(logging.getLogger("sqlfluff"))
                # The byte limit is checked against the file's own config (see
                # `Linter.load_raw_file_and_config`), so resolve the same
                # file-level config to decide whether the skip should fail.
                # Inline config can't apply here: the file is never read.
                skip_config = lnt.config.make_child_from_path(
                    path, require_dialect=False
                )
                sys.exit(
                    EXIT_FAIL
                    if skip_config.get("large_file_skip_fail")
                    else EXIT_SUCCESS
                )
            fname = path

        # EXPERIMENTAL: let Rust drive the render (file reading + templater
        # dispatch). It returns the same Python `TemplatedFile` objects, so the
        # downstream print path is unchanged; on failure under `auto` we fall
        # back to the Python render.
        rendered: Any = None
        if _use_rust_engine(c, None):  # pragma: no cover
            from types import SimpleNamespace

            import sqlfluffrs

            force = str(c.get("use_rust_engine")) in ("True", "true", "1")
            try:
                _r = sqlfluffrs.engine_render_string(
                    raw_sql, fname, file_config, formatter
                )
                rendered = SimpleNamespace(
                    templated_variants=_r["templated_variants"],
                    templater_violations=_r["templater_violations"],
                )
            except SQLFluffUserError as err:
                # Mirror PathAndUserErrorHandler: report cleanly, no traceback.
                click.echo(
                    "\nUser Error: " + formatter.colorize(str(err), Color.red),
                    err=True,
                )
                sys.exit(EXIT_ERROR)
            except Exception as err:  # noqa: BLE001
                if force:
                    raise
                logging.getLogger("sqlfluff").warning(
                    "Rust engine failed (%s); falling back to the Python path.",
                    err,
                )
                rendered = None

        if rendered is None:
            # Get file specific config
            file_config.process_raw_file_for_config(raw_sql, fname)
            rendered = lnt.render_string(raw_sql, fname, file_config, "utf8")

        if rendered.templater_violations:
            for v in rendered.templater_violations:
                click.echo(formatter.format_violation(v))
            sys.exit(EXIT_FAIL)
        elif not rendered.templated_variants:
            # The input can be skipped without raising (e.g. when it is over
            # `large_file_skip_char_limit`). The linter logs the reason
            # and returns no variants, so follow the same exit code
            # policy as `lint` rather than indexing an empty list. The skip is
            # decided using the file's own config (including inline
            # directives), so read `large_file_skip_fail` from there too.
            sys.exit(
                EXIT_FAIL if file_config.get("large_file_skip_fail") else EXIT_SUCCESS
            )
        else:
            _num_variants = len(rendered.templated_variants)
            if _num_variants > 1:
                click.echo(
                    formatter.colorize(
                        f"SQLFluff rendered {_num_variants} variants of this file",
                        Color.blue,
                    )
                )
                for idx, variant in enumerate(rendered.templated_variants):
                    click.echo(
                        formatter.colorize(
                            f"Variant {idx + 1}:",
                            Color.blue,
                        )
                    )
                    click.echo(variant)
            else:
                # No preamble if there's only one.
                click.echo(rendered.templated_variants[0])
            sys.exit(EXIT_SUCCESS)


# This "__main__" handler allows invoking SQLFluff using "python -m", which
# simplifies the use of cProfile, e.g.:
# python -m cProfile -s cumtime -m sqlfluff.cli.commands lint slow_file.sql
if __name__ == "__main__":
    cli.main(sys.argv[1:])  # pragma: no cover
