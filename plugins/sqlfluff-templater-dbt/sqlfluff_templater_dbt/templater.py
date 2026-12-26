"""Defines the dbt templater.

NOTE: The dbt python package adds a significant overhead to import.
This module is also loaded on every run of SQLFluff regardless of
whether the dbt templater is selected in the configuration.

The templater is however only _instantiated_ when selected, and as
such, all imports of the dbt libraries are contained within the
DbtTemplater class and so are only imported when necessary.
"""

import logging
import os
import os.path
import re
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property
from importlib import metadata
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Deque,
    Dict,
    Iterator,
    Optional,
    TypeVar,
    Union,
)

from jinja2 import Environment
from jinja2 import nodes as jinja_nodes
from jinja2.ext import Extension
from jinja2.parser import Parser as JinjaParser
from jinja2.sandbox import SandboxedEnvironment
from jinja2_simple_tags import StandaloneTag
from packaging.version import Version

from sqlfluff.core.errors import SQLFluffSkipFile, SQLFluffUserError, SQLTemplaterError
from sqlfluff.core.templaters.base import TemplatedFile, large_file_check
from sqlfluff.core.templaters.builtins.common import FunctionWrapper
from sqlfluff.core.templaters.builtins.dbt import (
    DBT_BUILTINS,
    RelationEmulator,
    VarEmulator,
)
from sqlfluff.core.templaters.jinja import JinjaTemplater

if TYPE_CHECKING:  # pragma: no cover
    from dbt.semver import VersionSpecifier

    from sqlfluff.cli.formatters import OutputStreamFormatter
    from sqlfluff.core import FluffConfig

# Instantiate the templater logger
templater_logger = logging.getLogger("sqlfluff.templater")

# dbt generic tests are `{% test %}` / `{% data_test %}` blocks, not compiled nodes.
_GENERIC_TEST_OPEN_RE = re.compile(
    r"\{%-?\s*(?:test|data_test)\b",
    re.IGNORECASE,
)
_GENERIC_TEST_SIGNATURE_RE = re.compile(
    r"\{%-?\s*(?:test|data_test)\s+[A-Za-z_][\w]*\s*\((?P<args>.*?)\)\s*-?%\}",
    re.IGNORECASE | re.DOTALL,
)


def _is_generic_test_source(sql: Optional[str]) -> bool:
    """Return True when SQL is a dbt generic test definition."""
    return bool(sql and _GENERIC_TEST_OPEN_RE.search(sql))


def _generic_test_arg_names(sql: str) -> list[str]:
    """Return argument names declared on generic test blocks in ``sql``."""
    names: list[str] = []
    for match in _GENERIC_TEST_SIGNATURE_RE.finditer(sql):
        for raw_arg in match.group("args").split(","):
            name = raw_arg.split("=", 1)[0].strip()
            if name.isidentifier() and name not in names:
                names.append(name)
    return names


@dataclass
class DbtConfigArgs:
    """Arguments to load dbt runtime config."""

    project_dir: Optional[str] = None
    profiles_dir: Optional[str] = None
    profile: Optional[str] = None
    target: Optional[str] = None
    target_path: Optional[str] = None
    threads: Optional[int] = None
    single_threaded: bool = False
    # dict in 1.5.x onwards, json string before.
    # NOTE: We always set this value when instantiating this
    # class. If we rely on defaults, this should default to
    # an empty string pre 1.5.x
    vars: Optional[Union[Dict, str]] = None
    # NOTE: The `which` argument here isn't covered in tests, but many
    # dbt packages assume that it will have been set.
    # https://github.com/sqlfluff/sqlfluff/issues/4861
    # https://github.com/sqlfluff/sqlfluff/issues/4965
    which: Optional[str] = "compile"
    # NOTE: As of dbt 1.8, the following is required to exist.
    REQUIRE_RESOURCE_NAMES_WITHOUT_SPACES: Optional[bool] = None


def is_dbt_exception(exception: Optional[BaseException]) -> bool:
    """Check whether this looks like a dbt exception."""
    # None is not a dbt exception.
    if not exception:
        return False
    return exception.__class__.__module__.startswith("dbt")


def _extract_error_detail(exception: BaseException) -> str:
    """Serialise an exception into a string for reuse in other messages."""
    return (
        f"{exception.__class__.__module__}.{exception.__class__.__name__}: {exception}"
    )


T = TypeVar("T")


def handle_dbt_errors(
    error_class: type[Exception], preamble: str
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """A decorator to safely catch dbt exceptions and raise native ones.

    NOTE: This looks and behaves a lot like a context manager, but it's
    important that it is *not* a context manager so that it can effectively
    strip the context from handled exceptions. That isn't possible (as far
    as we've tried) within a context manager.

    dbt exceptions don't pickle nicely, and python exception context tries
    very hard to make sure that the exception context of any new exceptions
    is preserved. This means we have to be quite deliberate in stripping any
    dbt exceptions, not just those that are directly raised, but those which
    are present within the `__context__` or `__cause__` attributes of any
    SQLFluff exceptions.

    This wrapper aims to do that, catching any dbt exceptions and
    raising SQLFluff exceptions, and also making sure that any native
    SQLFluff exceptions which are handled are also stripped of any
    unwanted dbt exceptions so that we don't cause issues when in
    multithreaded/multiprocess operation.

    https://docs.python.org/3/library/exceptions.html#inheriting-from-built-in-exceptions
    https://github.com/sqlfluff/sqlfluff/issues/6037
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        def wrapped_method(*args, **kwargs) -> T:
            # NOTE: `_detail` also acts as a flag to indicate whether an exception
            # has been raised that we should react to.
            _detail = ""
            try:
                result = func(*args, **kwargs)
                return result
            # If we handle any other exception, check for dbt exceptions. We check using
            # string matching rather than importing the exceptions because the dbt folks
            # keep changing the names, and we don't really care which one it is, only
            # whether it's a dbt exception. None of them pickle nicely.
            except Exception as err:
                if is_dbt_exception(err):
                    _detail = _extract_error_detail(err)
                else:
                    # Any other errors are re-raised but only after stripping any
                    # dbt context errors they may have acquired. This includes any
                    # native SQLFluff errors.
                    if is_dbt_exception(err.__context__):
                        err.__context__ = None
                    if is_dbt_exception(err.__cause__):  # pragma: no cover
                        # This one seems to be less of an issue in testing, but I'm
                        # keeping it in for completeness.
                        err.__cause__ = None
                    raise err
            # By raising the new exception outside of the try/except clause we prevent
            # the link between the new and old exceptions. Otherwise the old one is
            # likely included in the __context__ attribute of the new one.
            # Unfortunately the dbt exceptions do not pickle well, so if they were
            # raised here then they cause all kinds of threading errors during parallel
            # linting. Python really doesn't likely you trying to remove the `__cause__`
            # attribute of an exception so this is a mini-hack to sidestep that
            # behaviour.

            # Connection errors are handled more specifically (because they're fatal)
            if "FailedToConnect" in _detail:
                raise SQLTemplaterError(
                    "dbt tried to connect to the database and failed. Consider "
                    + "running  `dbt debug` or `dbt compile` to get more "
                    + "information from dbt. "
                    + _detail,
                    fatal=True,
                )
            # Other errors will use the preamble given to the decorator.
            raise error_class(preamble + _detail)

        return wrapped_method

    return decorator


class DbtTemplater(JinjaTemplater):
    """A templater using dbt."""

    name = "dbt"
    sequential_fail_limit = 3
    adapters = {}
    # dbt builds a cross-file manifest in the main process, so templating
    # cannot be deferred to worker processes.
    templates_in_worker = False

    def __init__(self, override_context: Optional[dict[str, Any]] = None):
        # Check distribution metadata before importing any legacy dbt internals:
        # dbt v2 occupies the same namespace but does not provide those modules.
        for distribution in ("dbt", "dbt-core"):
            try:
                dbt_version = metadata.version(distribution)
            except metadata.PackageNotFoundError:
                continue
            if Version(dbt_version).major >= 2:
                raise SQLFluffUserError(
                    "The dbt templater supports legacy Python dbt Core 1.x. "
                    "For Rust dbt v2, install sqlfluff-templater-dbt2 and set "
                    "templater = dbt2. That experimental plugin requires the "
                    "render-trace API from https://github.com/dbt-labs/dbt/pull/16870."
                )
        self.sqlfluff_config = None
        self.formatter = None
        self.project_dir = None
        self.profiles_dir = None
        self.working_dir = os.getcwd()
        self.dbt_skip_compilation_error = True
        self._rendering_generic_test = False
        self._generic_test_config = None
        super().__init__(override_context=override_context)

    def config_pairs(self):
        """Returns info about the given templater for output by the cli."""
        return [("templater", self.name), ("dbt", self.dbt_version)]

    @cached_property
    def _dbt_version(self) -> "VersionSpecifier":
        """Fetches the installed dbt version.

        This is cached in the raw dbt format.

        NOTE: We do this only on demand to reduce the amount of loading
        required to discover the templater.
        """
        from dbt.version import get_installed_version

        return get_installed_version()

    @cached_property
    def dbt_version(self):
        """Gets the dbt version."""
        return self._dbt_version.to_version_string()

    @cached_property
    def dbt_version_tuple(self):
        """Gets the dbt version."""
        return int(self._dbt_version.major), int(self._dbt_version.minor)

    def try_silence_dbt_logs(self) -> None:
        """Attempt to silence dbt logs.

        During normal operation dbt is likely to log output such as:

        .. code-block::

           14:13:10  Registered adapter: snowflake=1.6.0

        This is emitted by dbt directly to stdout/stderr, and so for us
        to silence it (e.g. when outputting to json or yaml) we need to
        reach into the internals of dbt and silence it directly.

        https://github.com/sqlfluff/sqlfluff/issues/5054

        NOTE: We wrap this in a try clause so that if the API changes
        within dbt that we don't get a direct fail. This was tested on
        dbt-code==1.6.0.
        """
        # First check whether we need to silence the logs. If a formatter
        # is present then assume that it's not a problem
        if not self.formatter:
            if self.dbt_version_tuple >= (1, 8):
                from dbt_common.events.event_manager_client import cleanup_event_logger

            else:
                from dbt.events.functions import cleanup_event_logger

            cleanup_event_logger()

    @cached_property
    def dbt_config(self):
        """Loads the dbt config."""
        from dbt import flags
        from dbt.adapters.factory import register_adapter
        from dbt.config.runtime import RuntimeConfig as DbtRuntimeConfig

        if self.dbt_version_tuple >= (1, 8):
            from dbt_common.clients.system import get_env
            from dbt_common.context import set_invocation_context

            set_invocation_context(get_env())

        # Attempt to silence internal logging at this point.
        # https://github.com/sqlfluff/sqlfluff/issues/5054
        self.try_silence_dbt_logs()

        user_config = None
        # 1.5.x+ this is a dict.
        cli_vars = self._get_cli_vars()

        _threads = self._get_threads()

        flags.set_from_args(
            DbtConfigArgs(
                project_dir=self.project_dir,
                profiles_dir=self.profiles_dir,
                profile=self._get_profile(),
                target_path=self._get_target_path(),
                vars=cli_vars,
                threads=_threads,
            ),
            user_config,
        )
        _dbt_config = DbtRuntimeConfig.from_args(
            DbtConfigArgs(
                project_dir=self.project_dir,
                profiles_dir=self.profiles_dir,
                profile=self._get_profile(),
                target=self._get_target(),
                target_path=self._get_target_path(),
                vars=cli_vars,
                threads=_threads,
            )
        )

        if self.dbt_version_tuple >= (1, 8):
            from dbt.mp_context import get_mp_context

            register_adapter(_dbt_config, get_mp_context())
        else:
            register_adapter(_dbt_config)

        return _dbt_config

    @cached_property
    def dbt_compiler(self):
        """Loads the dbt compiler."""
        from dbt.compilation import Compiler as DbtCompiler

        return DbtCompiler(self.dbt_config)

    @cached_property
    @handle_dbt_errors(
        SQLFluffUserError,
        "dbt failed during project compilation. Consider  running  `dbt debug` "
        "or `dbt compile` to get more information from dbt. ",
    )
    def dbt_manifest(self):
        """Loads the dbt manifest."""
        # Set dbt not to run tracking. We don't load
        # a full project and so some tracking routines
        # may fail.
        from dbt.tracking import do_not_track

        do_not_track()

        # dbt 0.20.* and onward
        from dbt.parser.manifest import ManifestLoader

        return ManifestLoader.get_full_manifest(self.dbt_config)

    @cached_property
    def dbt_selector_method(self):
        """Loads the dbt selector method."""
        if self.formatter:  # pragma: no cover TODO?
            self.formatter.dispatch_compilation_header(
                "dbt templater", "Compiling dbt project..."
            )

        from dbt.graph.selector_methods import MethodManager as DbtSelectorMethodManager
        from dbt.graph.selector_methods import MethodName as DbtMethodName

        selector_methods_manager = DbtSelectorMethodManager(
            self.dbt_manifest, previous_state=None
        )
        _dbt_selector_method = selector_methods_manager.get_method(
            DbtMethodName.Path, method_arguments=[]
        )

        if self.formatter:  # pragma: no cover TODO?
            self.formatter.dispatch_compilation_header(
                "dbt templater", "Project Compiled."
            )

        return _dbt_selector_method

    def _get_profiles_dir(self):
        """Get the dbt profiles directory from the configuration.

        The default is `~/.dbt` but we use the
        default_profiles_dir from the dbt library to
        support a change of default in the future.
        """
        # Where default_profiles_dir is available, use it. For dbt 1.2 and
        # earlier, it is not, so fall back to the flags option which should
        # still be available in those versions.

        from dbt import flags
        from dbt.cli.resolvers import default_profiles_dir

        default_dir = (
            default_profiles_dir()
            if default_profiles_dir is not None
            else flags.PROFILES_DIR
        )

        dbt_profiles_dir = os.path.abspath(
            os.path.expanduser(
                self._get_dbt_config_value("profiles_dir", "PROFILES_DIR", default_dir)
            )
        )

        if not os.path.exists(dbt_profiles_dir):
            templater_logger.error(
                f"dbt_profiles_dir: {dbt_profiles_dir} could not be accessed. "
                "Check it exists."
            )

        return dbt_profiles_dir

    def _get_dbt_config_value(
        self, config_key: str, env_var_suffix: str, default: Optional[str] = None
    ) -> Optional[str]:
        """Get a dbt config value from SQLFluff config or dbt env vars.

        SQLFluff config acts like an explicit dbt CLI value, so it takes
        precedence over environment variables. dbt 1.11 introduced the
        DBT_ENGINE_* prefix as the preferred env var namespace, while keeping
        the legacy DBT_* variables for compatibility.
        """
        return (
            self.sqlfluff_config.get_section(
                (self.templater_selector, self.name, config_key)
            )
            or os.getenv(f"DBT_ENGINE_{env_var_suffix}")
            or os.getenv(f"DBT_{env_var_suffix}")
            or default
        )

    def _get_project_dir(self):
        """Get the dbt project directory from the configuration.

        Defaults to the working directory.
        """
        dbt_project_dir = os.path.abspath(
            os.path.expanduser(
                self._get_dbt_config_value("project_dir", "PROJECT_DIR", os.getcwd())
            )
        )
        if not os.path.exists(dbt_project_dir):
            templater_logger.error(
                f"dbt_project_dir: {dbt_project_dir} could not be accessed. "
                "Check it exists."
            )

        return dbt_project_dir

    def _get_profile(self):
        """Get a dbt profile name from the configuration."""
        return self._get_dbt_config_value("profile", "PROFILE")

    def _get_target(self):
        """Get a dbt target name from the configuration."""
        return self._get_dbt_config_value("target", "TARGET")

    def _get_target_path(self):
        """Get a dbt target path from the configuration."""
        return self._get_dbt_config_value("target_path", "TARGET_PATH")

    def _get_threads(self) -> Optional[int]:
        """Get the dbt threads value from the configuration.

        If not set, returns ``None`` which lets dbt use the value
        from ``profiles.yml``.
        """
        value = self.sqlfluff_config.get_section(
            (self.templater_selector, self.name, "threads")
        )
        return int(value) if value is not None else None

    def _get_cli_vars(self) -> dict:
        cli_vars = self.sqlfluff_config.get_section(
            (self.templater_selector, self.name, "context")
        )

        return cli_vars if cli_vars else {}

    def _get_dbt_skip_compilation_error(self) -> bool:
        return self.sqlfluff_config.get(
            val="dbt_skip_compilation_error",
            section=(self.templater_selector, self.name),
            default=True,
        )

    def sequence_files(
        self, fnames: list[str], config=None, formatter=None
    ) -> Iterator[str]:
        """Reorder fnames to process dependent files first.

        This avoids errors when an ephemeral model is processed before use.
        """
        if formatter:  # pragma: no cover
            formatter.dispatch_compilation_header("dbt templater", "Sorting Nodes...")

        # Initialise config if not already done
        self.sqlfluff_config = config
        if not self.project_dir:
            self.project_dir = self._get_project_dir()
        if not self.profiles_dir:
            self.profiles_dir = self._get_profiles_dir()

        # Populate full paths for selected files
        full_paths: dict[str, str] = {}
        selected_files = set()
        for fname in fnames:
            fpath = os.path.join(self.working_dir, fname)
            full_paths[fpath] = fname
            selected_files.add(fpath)

        ephemeral_nodes: dict[str, tuple[str, Any]] = {}

        # Extract the ephemeral models
        for key, node in self.dbt_manifest.nodes.items():
            if node.config.materialized == "ephemeral":
                # The key is the full filepath.
                # The value tuple, with the filepath and a list of dependent keys
                ephemeral_nodes[key] = (
                    os.path.join(self.project_dir, node.original_file_path),
                    node.depends_on.nodes,
                )

        # Yield ephemeral nodes first. We use a deque for efficient re-queuing.
        # We iterate through the deque, yielding any nodes without dependents,
        # or where those dependents have already yielded, first. The original
        # mapping is still used to hold the metadata on each key.
        already_yielded = set()
        ephemeral_buffer: Deque[str] = deque(ephemeral_nodes.keys())
        while ephemeral_buffer:
            key = ephemeral_buffer.popleft()
            fpath, dependents = ephemeral_nodes[key]

            # If it's not in our selection, skip it
            if fpath not in selected_files:
                templater_logger.debug("- Purging unselected ephemeral: %r", fpath)
            # If there are dependent nodes in the set, don't process it yet.
            elif any(
                dependent in ephemeral_buffer for dependent in dependents
            ):  # pragma: no cover
                templater_logger.debug(
                    "- Requeuing ephemeral with dependents: %r", fpath
                )
                # Requeue it for later
                ephemeral_buffer.append(key)
            # Otherwise yield it.
            else:
                templater_logger.debug("- Yielding Ephemeral: %r", fpath)
                yield full_paths[fpath]
                already_yielded.add(full_paths[fpath])

        for fname in fnames:
            if fname not in already_yielded:
                templater_logger.debug("Yielding file: %s", fname)
                yield fname
                # Dedupe here so we don't yield twice
                already_yielded.add(fname)
            else:
                templater_logger.debug(
                    "- Skipping yield of previously sequenced file: %r", fname
                )

    @large_file_check
    @handle_dbt_errors(
        SQLTemplaterError, "Error received from dbt during project compilation. "
    )
    def process(
        self,
        *,
        fname: str,
        in_str: Optional[str] = None,
        config: Optional["FluffConfig"] = None,
        formatter: Optional["OutputStreamFormatter"] = None,
    ) -> tuple[TemplatedFile, list[SQLTemplaterError]]:
        """Compile a dbt model and return the compiled SQL.

        Args:
            fname: Path to dbt model(s)
            in_str: fname contents using configured encoding
            config: A specific config to use for this
                templating operation. Only necessary for some templaters.
            formatter: Optional object for output.
        """
        # Stash the formatter if provided to use in cached methods.
        self.formatter = formatter
        self.sqlfluff_config = config
        self.project_dir = self._get_project_dir()
        self.profiles_dir = self._get_profiles_dir()
        self.dbt_skip_compilation_error = self._get_dbt_skip_compilation_error()
        fname_absolute_path = os.path.abspath(fname) if fname != "stdin" else fname

        # NOTE: dbt exceptions are caught and handled safely for pickling by the outer
        # `handle_dbt_errors` decorator.
        return self._unsafe_process(
            fname_absolute_path, in_str, config, self.project_dir
        )

    def _find_node(self, fname, config=None, dbt_dir=os.getcwd()):
        if not config:  # pragma: no cover
            raise ValueError(
                "For the dbt templater, the `process()` method "
                "requires a config object."
            )
        if not fname:  # pragma: no cover
            raise ValueError(
                "For the dbt templater, the `process()` method requires a file name"
            )
        elif fname == "stdin":  # pragma: no cover
            raise SQLFluffUserError(
                "The dbt templater does not support stdin input, provide a path instead"
            )
        rel_path = os.path.relpath(fname, start=dbt_dir)
        abs_path = (Path(dbt_dir) / rel_path).resolve()
        selected = self.dbt_selector_method.search(
            included_nodes=self.dbt_manifest.nodes,
            # Selector needs to be a relative path
            selector=rel_path,
        )
        results = [self.dbt_manifest.expect(uid) for uid in selected]

        if not results:
            # Fallback: try symlink resolution for dbt local packages.
            # dbt deps creates symlinks (e.g., dbt_packages/my_pkg -> packages/my_pkg)
            # and records the symlink path in the manifest. When the input file is
            # specified via the real path, the selector above finds nothing. Resolve
            # both sides to handle the mismatch.
            for uid, node in self.dbt_manifest.nodes.items():
                if (Path(dbt_dir) / node.original_file_path).resolve() == abs_path:
                    results = [node]
                    break

        if not results:
            # Generic tests are macros (`{% test %}`), so the path selector
            # never finds a node. Lint the test body instead of skipping.
            if self._is_generic_test_file(abs_path):
                return None
            skip_reason = self._find_skip_reason(abs_path)
            if skip_reason:
                raise SQLFluffSkipFile(
                    f"Skipped file {fname} because it is {skip_reason}"
                )
            raise SQLFluffSkipFile(
                "File %s was not found in dbt project" % fname
            )  # pragma: no cover
        return results[0]

    def _is_generic_test_file(self, fname) -> bool:
        """Return True if ``fname`` defines a generic test in the manifest.

        dbt stores each block of a macro file as its own macro, so a file can
        hold helper macros next to its ``{% test %}`` block. Check them all.
        """
        for macro in self.dbt_manifest.macros.values():
            macro_path = getattr(macro, "original_file_path", None)
            if not macro_path:
                continue
            if (Path(self.project_dir) / macro_path).resolve() != fname:
                continue
            macro_sql = getattr(macro, "macro_sql", None) or getattr(
                macro, "raw_code", None
            )
            if _is_generic_test_source(macro_sql):
                return True
        return False

    def _find_skip_reason(self, fname) -> Optional[str]:
        """Return string reason if model okay to skip, otherwise None."""
        # Scan macros.
        for macro in self.dbt_manifest.macros.values():
            if (Path(self.project_dir) / macro.original_file_path).resolve() == fname:
                return "a macro"

        # Scan disabled nodes.
        for nodes in self.dbt_manifest.disabled.values():
            for node in nodes:
                if (
                    Path(self.project_dir) / node.original_file_path
                ).resolve() == fname:
                    return "disabled"
        return None  # pragma: no cover

    def _unsafe_process(self, fname, in_str=None, config=None, dbt_dir=os.getcwd()):
        original_file_path = os.path.relpath(fname, start=dbt_dir)

        # Below, we monkeypatch Environment.from_string() to intercept when dbt
        # compiles (i.e. runs Jinja) to expand the "node" corresponding to fname.
        # We do this to capture the Jinja context at the time of compilation, i.e.:
        # - Jinja Environment object
        # - Jinja "globals" dictionary
        #
        # This info is captured by the "make_template()" function, which in
        # turn is used by our parent class' (JinjaTemplater) slice_file()
        # function.
        old_from_string = Environment.from_string
        # Start with render_func undefined. We need to know whether it has been
        # overwritten.
        render_func: Optional[Callable[[str], str]] = None

        compiled_sql_attribute = "compiled_code"
        raw_sql_attribute = "raw_code"

        def from_string(*args, **kwargs):
            """Replaces (via monkeypatch) the jinja2.Environment function."""
            nonlocal render_func
            # Is it processing the node corresponding to fname?
            globals = kwargs.get("globals")
            if globals:
                model = globals.get("model")
                if model:
                    if model.get("original_file_path") == original_file_path:
                        # Yes. Capture the important arguments and create
                        # a render_func() closure with overwrites the variable
                        # from within _unsafe_process when from_string is run.
                        env = args[0]
                        globals = args[2] if len(args) >= 3 else kwargs["globals"]

                        # Overwrite the outer render_func
                        def render_func(in_str):
                            env.add_extension(SnapshotExtension)
                            template = env.from_string(in_str, globals=globals)
                            if self.dbt_version_tuple >= (1, 8):
                                # dbt 1.8 requires a context for rendering the template.
                                return template.render(globals)
                            return template.render()

            return old_from_string(*args, **kwargs)

        # NOTE: Inject the project root for dbt contextvars compatibility.
        # Prefer dbt_common (latest), then fallback to dbt.events or dbt.task.
        try:
            from dbt_common.events.contextvars import set_task_contextvars

            set_task_contextvars(project_root=self.project_dir)
        except ImportError:  # pragma: no cover
            try:
                from dbt.events.contextvars import set_task_contextvars

                set_task_contextvars(project_root=self.project_dir)
            except ImportError:
                # NOTE: We need to inject the project root here in reaction to the
                # breaking change upstream with dbt. Coverage works in 1.5.2, but
                # appears to no longer be covered in 1.5.3.
                # This change was backported and so exists in some versions
                # but not others. When not present, no additional action is needed.
                # https://github.com/dbt-labs/dbt-core/pull/7949
                # On the 1.5.x branch this was between 1.5.1 and 1.5.2
                try:
                    from dbt.task.contextvars import cv_project_root

                    cv_project_root.set(self.project_dir)  # pragma: no cover
                except ImportError:
                    cv_project_root = None
                    pass

        # NOTE: _find_node will raise a compilation exception if the project
        # fails to compile, and we catch that in the outer `.process()` method.
        node = self._find_node(fname, config, dbt_dir)
        # Generic tests are not compiled nodes. `tests/generic/*.sql` is a
        # macro (node is None). The same `{% test %}` block placed directly
        # in `tests/` is parsed as a singular test and compiles to empty SQL,
        # and compiling it also forces a database connection. Render the body
        # either way.
        if node is None or _is_generic_test_source(in_str):
            return self._process_generic_test(fname, in_str, config)
        # Use the node's original_file_path for the from_string comparison below.
        # This handles symlinked paths (e.g., dbt local packages) where fname
        # may differ from what the manifest records.
        original_file_path = node.original_file_path

        templater_logger.debug(
            "_find_node for path %r returned object of type %s.", fname, type(node)
        )

        save_ephemeral_nodes = dict(
            (k, v)
            for k, v in self.dbt_manifest.nodes.items()
            if v.config.materialized == "ephemeral"
            and not getattr(v, "compiled", False)
        )

        if self.dbt_version_tuple >= (1, 8):
            from dbt_common.exceptions import UndefinedMacroError
        else:
            from dbt.exceptions import UndefinedMacroError

        with self.connection():
            # Apply the monkeypatch.
            Environment.from_string = from_string
            try:
                node = self.dbt_compiler.compile_node(
                    node=node,
                    manifest=self.dbt_manifest,
                    write=False,
                )
            except UndefinedMacroError as err:
                # The explanation on the undefined macro error is already fairly
                # explanatory, so just pass it straight through.
                raise SQLTemplaterError(str(err))
            except Exception as err:
                # This happens if there's a fatal error at compile time. That
                # can sometimes happen for SQLFluff related reasons (it used
                # to happen if we tried to compile ephemeral models in the
                # wrong order), but more often because a macro tries to query
                # a table at compile time which doesn't exist.
                if self.dbt_skip_compilation_error is False:
                    raise SQLTemplaterError(str(err))
                raise SQLFluffSkipFile(
                    f"Skipped file {fname} because dbt raised a fatal "
                    f"exception during compilation: {err!s}"
                )
                # NOTE: We don't do a `raise ... from err` here because the
                # full trace is not useful for most users. In debugging
                # issues here it may be valuable to add the `from err` part
                # after the above `raise` statement.
            finally:
                # Undo the monkeypatch.
                Environment.from_string = old_from_string

            if hasattr(node, "injected_sql"):
                # If injected SQL is present, it contains a better picture
                # of what will actually hit the database (e.g. with tests).
                # However it's not always present.
                compiled_sql = node.injected_sql  # pragma: no cover
            else:
                compiled_sql = getattr(node, compiled_sql_attribute)

            raw_sql = getattr(node, raw_sql_attribute)

            # Empty models and templates can successfully compile to an empty
            # string. Only a missing compilation result indicates a failure.
            if compiled_sql is None:
                raise SQLTemplaterError(
                    "dbt templater compilation failed silently, check your "
                    "configuration by running `dbt compile` directly."
                )
            source_dbt_sql = in_str
            n_trailing_newlines = len(source_dbt_sql) - len(source_dbt_sql.rstrip("\n"))
            if n_trailing_newlines and source_dbt_sql.rstrip().endswith(
                ("-%}", "-}}", "-#}")
            ):
                # Only actual Jinja tags strip whitespace. Literal SQL may
                # also end in text such as "-}}", which must keep its newline.
                strips_trailing_whitespace = False
                for _, token_type, token in self._get_jinja_env(config).lex(
                    source_dbt_sql
                ):
                    strips_trailing_whitespace = token_type in (
                        "block_end",
                        "variable_end",
                        "comment_end",
                        "raw_end",
                    ) and token.rstrip().endswith(("-%}", "-}}", "-#}"))
                if strips_trailing_whitespace:
                    # Jinja's explicit right strip also removes the newline
                    # independently of dbt's keep_trailing_newline=False.
                    n_trailing_newlines = 0

            templater_logger.debug(
                "    Trailing newline count in source dbt model: %r",
                n_trailing_newlines,
            )
            templater_logger.debug("    Raw SQL before compile: %r", source_dbt_sql)
            templater_logger.debug("    Node raw SQL: %r", raw_sql)
            templater_logger.debug("    Node compiled SQL: %r", compiled_sql)

            # When using dbt-templater, trailing newlines are ALWAYS REMOVED during
            # compiling. Unless fixed (like below), this will cause:
            #    1. Assertion errors in TemplatedFile, when it sanity checks the
            #       contents of the sliced_file array.
            #    2. LT12 linting errors when running "sqlfluff lint foo_bar.sql"
            #       since the linter will use the compiled code with the newlines
            #       removed.
            #    3. "No newline at end of file" warnings in Git/GitHub since
            #       sqlfluff uses the compiled SQL to write fixes back to the
            #       source SQL in the dbt model.
            #
            # The solution is (note that both the raw and compiled files have
            # had trailing newline(s) removed by the dbt-templater.
            #    1. Check for trailing newlines before compiling by looking at the
            #       raw SQL in the source dbt file. Remember the count of trailing
            #       newlines.
            #    2. Set node.raw_sql/node.raw_code to the original source file contents.
            #    3. Append the count from #1 above to compiled_sql. (In
            #       production, slice_file() does not usually use this string,
            #       but some test scenarios do.
            setattr(node, raw_sql_attribute, source_dbt_sql)

            # So for files that have no templated elements in them, render_func
            # will still be null at this point. If so, we replace it with a lambda
            # which just directly returns the input , but _also_ reset the trailing
            # newlines counter because they also won't have been stripped.
            if render_func is None:
                # NOTE: In this case, we shouldn't re-add newlines, because they
                # were never taken away.
                n_trailing_newlines = 0

                # Overwrite the render_func placeholder.
                def render_func(in_str):
                    """A render function which just returns the input."""
                    return in_str

            # At this point assert that we _have_ a render_func
            assert render_func is not None

            # TRICKY: dbt configures Jinja2 with keep_trailing_newline=False.
            # As documented (https://jinja.palletsprojects.com/en/3.0.x/api/),
            # this flag's behavior is: "Preserve the trailing newline when
            # rendering templates. The default is False, which causes a single
            # newline, if present, to be stripped from the end of the template."
            #
            # Below, we use "append_to_templated" to effectively "undo" this.
            raw_sliced, sliced_file, templated_sql = self.slice_file(
                source_dbt_sql,
                render_func=render_func,
                config=config,
                append_to_templated="\n" if n_trailing_newlines else "",
            )
        # :HACK: If calling compile_node() compiled any ephemeral nodes,
        # restore them to their earlier state. This prevents a runtime error
        # in the dbt "_inject_ctes_into_sql()" function that occurs with
        # 2nd-level ephemeral model dependencies (e.g. A -> B -> C, where
        # both B and C are ephemeral). Perhaps there is a better way to do
        # this, but this seems good enough for now.
        for k, v in save_ephemeral_nodes.items():
            if getattr(self.dbt_manifest.nodes[k], "compiled", False):
                self.dbt_manifest.nodes[k] = v
        return (
            TemplatedFile(
                source_str=source_dbt_sql,
                templated_str=templated_sql,
                fname=fname,
                sliced_file=sliced_file,
                raw_sliced=raw_sliced,
            ),
            # No violations returned in this way.
            [],
        )

    def _get_jinja_env(self, config: Optional["FluffConfig"] = None) -> Environment:
        """Jinja env for slicing.

        Generic test files need the ``test`` tag to render its body. Other
        files keep the parent environment.
        """
        if self._rendering_generic_test:
            return self._generic_test_jinja_env(config)
        return super()._get_jinja_env(config)

    def _generic_test_jinja_env(
        self, config: Optional["FluffConfig"]
    ) -> SandboxedEnvironment:
        """Environment that renders a ``{% test %}`` body in place."""
        return SandboxedEnvironment(
            keep_trailing_newline=True,
            autoescape=False,
            extensions=["jinja2.ext.do", GenericTestBodyExtension],
            **self._get_jinja_env_kwargs(config),
        )

    def _render_generic_test_source(self, in_str: str) -> str:
        """Render a generic test definition to the SQL inside the block."""
        env = self._generic_test_jinja_env(self._generic_test_config)
        context: dict[str, Any] = dict(DBT_BUILTINS)
        # dbt only renders `{% if execute %}` branches while compiling.
        context["execute"] = True
        # Compiled nodes get `var()` values from the dbt context config (passed
        # to dbt as `--vars`). Use the same values here, so the linted SQL
        # matches what dbt runs. Unset vars fall back to the builtin placeholder.
        cli_vars = self._generic_test_vars(self._generic_test_config)

        def _var(variable: str, default: Any = None) -> Any:
            if variable in cli_vars:
                return cli_vars[variable]
            if default is not None:
                return default
            return VarEmulator()

        context["var"] = FunctionWrapper("var", _var)
        for name in _generic_test_arg_names(in_str):
            if name in context:
                continue
            # `model` is a Relation in dbt. Other arguments are usually strings
            # (column_name, thresholds, ...). The placeholder is the argument
            # name, so the linted SQL still shows where each value is used.
            context[name] = RelationEmulator(name) if name == "model" else name
        return env.from_string(in_str).render(context)

    def _generic_test_vars(self, config: Optional["FluffConfig"]) -> dict[str, Any]:
        """Return the dbt vars configured in ``[sqlfluff:templater:dbt:context]``."""
        if config is None:
            return {}
        cli_vars = config.get_section((self.templater_selector, self.name, "context"))
        return dict(cli_vars) if isinstance(cli_vars, dict) else {}

    def _process_generic_test(self, fname, in_str, config):
        """Lint a generic test by rendering the SQL inside ``{% test %}``."""
        source = in_str if in_str is not None else Path(fname).read_text()
        self._generic_test_config = config
        self._rendering_generic_test = True
        try:
            raw_sliced, sliced_file, templated_sql = self.slice_file(
                source,
                render_func=self._render_generic_test_source,
                config=config,
            )
        except SQLTemplaterError:
            raise
        except Exception as err:
            raise SQLTemplaterError(
                f"dbt templater could not render generic test '{fname}': {err}"
            ) from None
        finally:
            self._rendering_generic_test = False
        return (
            TemplatedFile(
                source_str=source,
                templated_str=templated_sql,
                fname=fname,
                sliced_file=sliced_file,
                raw_sliced=raw_sliced,
            ),
            [],
        )

    @contextmanager
    def connection(self):
        """Context manager that manages a dbt connection, if needed."""
        from dbt.adapters.factory import get_adapter

        # We have to register the connection in dbt >= 1.0.0 ourselves
        # In previous versions, we relied on the functionality removed in
        # https://github.com/dbt-labs/dbt-core/pull/4062.
        adapter = self.adapters.get(self.project_dir)
        if adapter is None:
            adapter = get_adapter(self.dbt_config)
            self.adapters[self.project_dir] = adapter
            adapter.acquire_connection("master")
            if self.dbt_version_tuple >= (1, 8):
                # See notes from https://github.com/dbt-labs/dbt-adapters/discussions/87
                # about the decoupling of the adapters from core.
                from dbt.context.providers import generate_runtime_macro_context

                adapter.set_macro_resolver(self.dbt_manifest)
                adapter.set_macro_context_generator(generate_runtime_macro_context)
                adapter.set_relations_cache(self.dbt_manifest.nodes.values())
            else:
                adapter.set_relations_cache(self.dbt_manifest)

        yield
        # :TRICKY: Once connected, we never disconnect. Making multiple
        # connections during linting has proven to cause major performance
        # issues.


class GenericTestBodyExtension(Extension):
    """Render the body of a dbt ``{% test %}`` / ``{% data_test %}`` block.

    dbt stores these blocks as macros, so compiling the file produces no SQL.
    Rendering the body lets SQLFluff lint the query the test will run.
    """

    tags = {"test", "data_test"}

    def parse(self, parser: JinjaParser) -> jinja_nodes.Node:
        """Drop the test signature and output the SQL inside the block."""
        lineno = next(parser.stream).lineno
        parser.parse_assign_target(name_only=True)
        signature = jinja_nodes.Macro(lineno=lineno)
        parser.parse_signature(signature)
        body = parser.parse_statements(
            ("name:endtest", "name:enddata_test"),
            drop_needle=True,
        )
        return jinja_nodes.Scope(body, lineno=lineno)


class SnapshotExtension(StandaloneTag):
    """Dummy "snapshot" tags so raw dbt templates will parse.

    Context: dbt snapshots
    (https://docs.getdbt.com/docs/building-a-dbt-project/snapshots/#example)
    use custom Jinja "snapshot" and "endsnapshot" tags. However, dbt does not
    actually register those tags with Jinja. Instead, it finds and removes these
    tags during a preprocessing step. However, DbtTemplater needs those tags to
    actually parse, because JinjaTracer creates and uses Jinja to process
    another template similar to the original one.
    """

    tags = {"snapshot", "endsnapshot"}

    def render(self, format_string=None):
        """Dummy method that renders the tag."""
        return ""
