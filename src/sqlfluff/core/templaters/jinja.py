"""Defines the templaters."""

import copy
import importlib
import importlib.util
import io
import logging
import os.path
import pkgutil
import re
import sys
from collections.abc import Iterable, Iterator, Mapping
from functools import reduce
from types import CodeType
from typing import (
    Any,
    Callable,
    Optional,
    Union,
    cast,
)

import jinja2.nodes
import jinja2.parser
from jinja2 import (
    Environment,
    FileSystemLoader,
    TemplateError,
    TemplateSyntaxError,
    meta,
)
from jinja2.compiler import CodeGenerator, Frame
from jinja2.defaults import DEFAULT_POLICIES
from jinja2.exceptions import TemplateNotFound, UndefinedError
from jinja2.ext import ExprStmtExtension, Extension
from jinja2.filters import FILTERS as DEFAULT_FILTERS
from jinja2.sandbox import SandboxedEnvironment
from jinja2.tests import TESTS as DEFAULT_TESTS

from sqlfluff.core.config import FluffConfig
from sqlfluff.core.errors import SQLFluffUserError, SQLTemplaterError
from sqlfluff.core.formatter import FormatterInterface
from sqlfluff.core.helpers.file import get_encoding
from sqlfluff.core.helpers.slice import is_zero_slice, slice_length
from sqlfluff.core.templaters.base import (
    RawFileSlice,
    TemplatedFile,
    TemplatedFileSlice,
    large_file_check,
)
from sqlfluff.core.templaters.builtins.dbt import (
    DBT_BUILTINS,
    DbtMacroWrapper,
    DbtModules,
    DbtSandboxedEnvironment,
    get_dbt_modules,
)
from sqlfluff.core.templaters.python import PythonTemplater
from sqlfluff.core.templaters.slicers.tracer import JinjaAnalyzer, JinjaTrace

# Instantiate the templater logger
templater_logger = logging.getLogger("sqlfluff.templater")

# Compiled macro code, shared by environments that compile the same text the
# same way. Rendering a file loads each macro file two or more times (see
# `_get_env_context`), so this saves compiling the same macros over and over.
_MACRO_CODE_CACHE: dict[tuple[Any, ...], CodeType] = {}
# The cache is cleared at this size, so a long-running process whose macro
# files keep changing does not grow it without limit.
_MACRO_CODE_CACHE_MAX_SIZE = 1024
# Jinja's defaults as they were when this module was imported, so that later
# changes to them, in place or not, stop code from being reused.
_JINJA_FILTERS = dict(DEFAULT_FILTERS)
_JINJA_TESTS = dict(DEFAULT_TESTS)
_JINJA_POLICIES = copy.deepcopy(DEFAULT_POLICIES)
# The attributes that Jinja's own environments set on themselves. Anything else
# on an environment, such as a code generator set on the instance, could change
# how it compiles.
_JINJA_ENV_ATTRIBUTES = frozenset(vars(SandboxedEnvironment()))


def _holds_same_objects(mapping: Mapping[str, Any], default: Mapping[str, Any]) -> bool:
    """Return whether ``mapping`` has the same keys and objects as ``default``."""
    return mapping.keys() == default.keys() and all(
        mapping[key] is value for key, value in default.items()
    )


def _compile_macro_template(template: str, env: Environment) -> CodeType:
    """Compile a macro template, reusing code compiled earlier in this process.

    While compiling, Jinja can run filters, tests, ``finalize``, ``autoescape``,
    the ``undefined`` class, extensions and environment methods, for example to
    fold constants, and its filters can read the environment's policies. Code is
    only reused when all of these are Jinja's defaults, as they were when this
    module was imported, or sqlfluff's own, and nothing else is set on the
    environment. Then compiling again would run no other code and give the same
    result. The template text, environment class, extensions and settings must
    also match.

    Raises:
        TemplateSyntaxError: If the template is invalid. Failures are not
            cached, so an invalid template raises every time.
    """
    extension_types = tuple(type(ext) for ext in env.iter_extensions())
    if not (
        # A nested config section under `macros` is not a string. Leave it to
        # Jinja, which raises its own error for it.
        isinstance(template, str)
        and type(env) in (Environment, SandboxedEnvironment, DbtSandboxedEnvironment)
        and vars(env).keys() <= _JINJA_ENV_ATTRIBUTES
        and all(
            t in (ExprStmtExtension, DBTTestExtension, DBTMaterializationExtension)
            for t in extension_types
        )
        and _holds_same_objects(env.filters, _JINJA_FILTERS)
        and _holds_same_objects(env.tests, _JINJA_TESTS)
        and env.policies == _JINJA_POLICIES
        and env.finalize is None
        and isinstance(env.autoescape, bool)
        and env.undefined is jinja2.Undefined
    ):
        return env.compile(template)
    key = (
        template,
        type(env),
        extension_types,
        # The lexer settings, as in `jinja2.lexer.get_lexer`.
        env.block_start_string,
        env.block_end_string,
        env.variable_start_string,
        env.variable_end_string,
        env.comment_start_string,
        env.comment_end_string,
        env.line_statement_prefix,
        env.line_comment_prefix,
        env.trim_blocks,
        env.lstrip_blocks,
        env.newline_sequence,
        env.keep_trailing_newline,
        env.optimized,
        env.is_async,
        env.autoescape,
    )
    code = _MACRO_CODE_CACHE.get(key)
    if code is None:
        code = env.compile(template)
        if len(_MACRO_CODE_CACHE) >= _MACRO_CODE_CACHE_MAX_SIZE:
            _MACRO_CODE_CACHE.clear()
        _MACRO_CODE_CACHE[key] = code
    return code


_TRACKING_CODEGEN_CACHE: dict[type[CodeGenerator], type[CodeGenerator]] = {}
_TRACKING_CODEGEN_CACHE_MAX_SIZE = 32


def _get_tracking_code_generator_class(
    base_cls: type[CodeGenerator],
) -> type[CodeGenerator]:
    """Return a ``CodeGenerator`` subclass that also records undeclared names."""
    cached = _TRACKING_CODEGEN_CACHE.get(base_cls)
    if cached is not None:
        return cached

    class _TrackingCodeGenerator(base_cls):  # type: ignore[valid-type, misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.undeclared_identifiers: set[str] = set()

        def enter_frame(self, frame: Frame) -> None:
            super().enter_frame(frame)
            for _, (action, param) in frame.symbols.loads.items():
                if action == "resolve" and param not in self.environment.globals:
                    self.undeclared_identifiers.add(param)

    if len(_TRACKING_CODEGEN_CACHE) >= _TRACKING_CODEGEN_CACHE_MAX_SIZE:
        _TRACKING_CODEGEN_CACHE.clear()  # pragma: no cover
    _TRACKING_CODEGEN_CACHE[base_cls] = _TrackingCodeGenerator
    return _TrackingCodeGenerator


def _uses_default_methods(obj: Any, base_cls: type[Any], *names: str) -> bool:
    """Return True if ``obj`` inherits every method in ``names`` unmodified."""
    obj_type = type(obj)
    obj_dict = obj.__dict__
    return all(
        getattr(obj_type, name) is getattr(base_cls, name) and name not in obj_dict
        for name in names
    )


def _generate_and_find_undeclared(
    env: Environment,
    in_str: str,
    syntax_tree: jinja2.nodes.Template,
) -> tuple[Optional[str], set[str]]:
    """Generate Python template source and collect undeclared names in one pass.

    Mirrors ``jinja2.meta.find_undeclared_variables`` without discarding the
    generated Python source, so ``JinjaTemplater.process`` does not parse and
    code-generate ``in_str`` a second time when ``JinjaTracer`` renders it.
    Falls back to ``meta.find_undeclared_variables`` if ``env`` overrides
    ``_generate``, ``compile``, or ``from_string``.
    """
    if not _uses_default_methods(
        env, Environment, "_generate", "compile", "from_string"
    ):
        return None, meta.find_undeclared_variables(syntax_tree)

    generator_cls = _get_tracking_code_generator_class(env.code_generator_class)
    stream = io.StringIO()
    try:
        codegen = generator_cls(env, None, None, stream, False, env.optimized)
        codegen.visit(syntax_tree)
    except TemplateSyntaxError:
        env.handle_exception(source=in_str)
    # _TrackingCodeGenerator populates undeclared_identifiers during visit().
    undeclared: set[str] = codegen.undeclared_identifiers  # type: ignore[attr-defined]
    return stream.getvalue(), undeclared


class UndefinedRecorder:
    """Similar to jinja2.StrictUndefined, but remembers, not fails."""

    # Tell Jinja this object is safe to call and does not alter data.
    # https://jinja.palletsprojects.com/en/3.0.x/sandbox/#jinja2.sandbox.SandboxedEnvironment.is_safe_callable
    unsafe_callable = False
    alters_data = False

    def __init__(self, name: str, undefined_set: set[str]) -> None:
        self.name = name
        # Reference to undefined set to modify, it is assumed that the
        # calling code keeps a reference to this variable to they can
        # continue to access it after modification by this class.
        self.undefined_set = undefined_set

    def __str__(self) -> str:
        """Treat undefined vars as empty, but remember for later."""
        self.undefined_set.add(self.name)
        return ""

    def __getattr__(self, item: str) -> "UndefinedRecorder":
        """Don't fail when called, remember instead."""
        self.undefined_set.add(self.name)
        return UndefinedRecorder(f"{self.name}.{item}", self.undefined_set)

    def __getitem__(self, item: str) -> "UndefinedRecorder":
        """Don't fail when called, remember instead."""
        self.undefined_set.add(self.name)
        return UndefinedRecorder(f"{self.name}.{item}", self.undefined_set)

    def __call__(self, *args: Any, **kwargs: Any) -> "UndefinedRecorder":
        """Don't fail when called unlike parent class."""
        return UndefinedRecorder(f"{self.name}()", self.undefined_set)

    def __iter__(self) -> Iterator["UndefinedRecorder"]:
        """Don't fail when iterated, remember instead."""
        self.undefined_set.add(self.name)
        yield UndefinedRecorder(f"iter({self.name})", self.undefined_set)


class JinjaTemplater(PythonTemplater):
    """A templater using the jinja2 library.

    See: https://jinja.palletsprojects.com/
    """

    name = "jinja"
    # Enable persistent warm worker pools. Each worker keeps its Linter and
    # templater alive across files, so repeated Linter/templater construction
    # and the per-pool config transfer are paid once per worker rather than
    # once per file. Uses default protocol implementations from RawTemplater
    # (no heavy init needed for Jinja).
    supports_warm_workers = True

    class Libraries:
        """Mock namespace for user-defined Jinja library."""

        pass

    @staticmethod
    def _is_trim_tag(raw_slice: RawFileSlice) -> bool:
        """Return whether a raw slice is a Jinja tag with whitespace trimming."""
        return raw_slice.slice_type.startswith("block") and (
            raw_slice.raw.startswith("{%-") or raw_slice.raw.endswith("-%}")
        )

    @classmethod
    def _is_unreached_whitespace_adjacent_to_trim_tag(
        cls, raw_sliced: list[RawFileSlice], idx: int
    ) -> bool:
        """Return whether an unreached literal is only trim-adjacent whitespace."""
        raw_slice = raw_sliced[idx]
        if raw_slice.slice_type != "literal" or not raw_slice.raw.isspace():
            return False

        previous_slice = raw_sliced[idx - 1] if idx > 0 else None
        next_slice = raw_sliced[idx + 1] if idx + 1 < len(raw_sliced) else None
        return bool(
            (previous_slice and cls._is_trim_tag(previous_slice))
            or (next_slice and cls._is_trim_tag(next_slice))
        )

    @staticmethod
    def _extract_macros_from_template(
        template: str, env: Environment, ctx: dict[str, Any]
    ) -> dict[str, DbtMacroWrapper]:
        """Take a template string and extract any macros from it.

        Lovingly inspired by http://codyaray.com/2015/05/auto-load-jinja2-macros

        Raises:
            TemplateSyntaxError: If the macro we try to load has invalid
                syntax. We assume that outer functions will catch this
                exception and handle it appropriately.
        """
        from jinja2.runtime import Macro

        # Iterate through keys exported from the loaded template string
        context: dict[str, DbtMacroWrapper] = {}
        # NOTE: `_compile_macro_template()` will raise TemplateSyntaxError if
        # `template` is invalid.
        macro_template = env.template_class.from_code(
            env, _compile_macro_template(template, env), env.make_globals(ctx)
        )

        # This is kind of low level and hacky but it works
        try:
            for k in macro_template.module.__dict__:
                attr = getattr(macro_template.module, k)
                # Is it a macro? If so install it at the name of the macro
                if isinstance(attr, Macro):
                    context[k] = DbtMacroWrapper(attr)
        except UndefinedError:
            # This occurs if any file in the macro path references an
            # undefined Jinja variable. It's safe to ignore this. Any
            # meaningful issues will surface later at linting time.
            pass
        # Return the context
        return context

    @classmethod
    def _extract_macros_from_path(
        cls,
        path: list[str],
        env: Environment,
        ctx: dict[str, Any],
        exclude_paths: Optional[list[str]] = None,
        config_encoding: str = "autodetect",
    ) -> dict[str, DbtMacroWrapper]:
        """Take a path and extract macros from it.

        Args:
            path (list[str]): A list of paths.
            env (Environment): The environment object.
            ctx (Dict): The context dictionary.
            exclude_paths (Optional[[List][str]]): A list of paths to exclude
            config_encoding: The configured encoding or autodetect.

        Returns:
            dict: A dictionary containing the extracted macros.

        Raises:
            ValueError: If a path does not exist.
            SQLTemplaterError: If there is an error in the Jinja macro file.
        """
        macro_ctx: dict[str, DbtMacroWrapper] = {}
        for path_entry in path:
            # Does it exist? It should as this check was done on config load.
            if not os.path.exists(path_entry):
                raise ValueError(f"Path does not exist: {path_entry}")

            if os.path.isfile(path_entry):
                if exclude_paths:
                    if cls._exclude_macros(
                        macro_path=path_entry, exclude_macros_path=exclude_paths
                    ):
                        continue
                # It's a file. Extract macros from it.
                encoding = get_encoding(
                    fname=path_entry, config_encoding=config_encoding
                )
                with open(path_entry, encoding=encoding) as opened_file:
                    template = opened_file.read()
                # Update the context with macros from the file.
                try:
                    macro_ctx.update(
                        cls._extract_macros_from_template(template, env=env, ctx=ctx)
                    )
                except TemplateSyntaxError as err:
                    raise SQLTemplaterError(
                        f"Error in Jinja macro file {os.path.relpath(path_entry)}: "
                        f"{err.message}",
                        line_no=err.lineno,
                        line_pos=1,
                    ) from err
            else:
                # It's a directory. Iterate through files in it and extract from them.
                for dirpath, _, files in os.walk(path_entry):
                    for fname in files:
                        if fname.endswith(".sql"):
                            macro_ctx.update(
                                cls._extract_macros_from_path(
                                    [os.path.join(dirpath, fname)],
                                    env=env,
                                    ctx=ctx,
                                    exclude_paths=exclude_paths,
                                    config_encoding=config_encoding,
                                )
                            )
        return macro_ctx

    def _extract_macros_from_config(
        self, config: FluffConfig, env: Environment, ctx: dict[str, Any]
    ) -> dict[str, DbtMacroWrapper]:
        """Take a config and load any macros from it.

        Args:
            config: The config to extract macros from.
            env: The environment.
            ctx: The context.

        Returns:
            dict: A dictionary containing the extracted macros.
        """
        if config:
            loaded_context = (
                config.get_section((self.templater_selector, self.name, "macros")) or {}
            )
        else:  # pragma: no cover TODO?
            loaded_context = {}

        # Iterate to load macros
        macro_ctx: dict[str, DbtMacroWrapper] = {}
        for value in loaded_context.values():
            try:
                macro_ctx.update(
                    self._extract_macros_from_template(value, env=env, ctx=ctx)
                )
            except TemplateSyntaxError as err:
                raise SQLFluffUserError(
                    f"Error loading user provided macro:\n`{value}`\n> {err}."
                )
        return macro_ctx

    def _extract_macros(
        self, config: FluffConfig, env: Environment, ctx: dict[str, Any]
    ) -> dict[str, DbtMacroWrapper]:
        """Load macros directly in a config and from load_macros_from_path.

        Args:
            config: The config to extract macros from.
            env: The environment.
            ctx: The context.

        Returns:
            dict: A dictionary containing the extracted macros.
        """
        macro_ctx: dict[str, DbtMacroWrapper] = {}

        macros_path = self._get_macros_path(config, "load_macros_from_path")
        exclude_macros_path = self._get_macros_path(config, "exclude_macros_from_path")
        if macros_path:
            config_encoding: str = config.get("encoding", default="autodetect")
            macro_ctx.update(
                self._extract_macros_from_path(
                    macros_path,
                    env=env,
                    ctx=ctx,
                    exclude_paths=exclude_macros_path,
                    config_encoding=config_encoding,
                )
            )

        # Load config macros, these will take precedence over macros from the path
        macro_ctx.update(
            self._extract_macros_from_config(config=config, env=env, ctx=ctx)
        )

        return macro_ctx

    def _extract_libraries_from_config(self, config: FluffConfig) -> dict[str, Any]:
        """Extracts libraries from the given configuration.

        This function iterates over the modules in the library path and
        imports them dynamically. The imported modules are then added to a 'Libraries'
        object, which is returned as a dictionary excluding magic methods.

        Args:
            config: The configuration object.

        Returns:
            dict: A dictionary containing the extracted libraries.
        """
        # A global library_path (e.g. from the `--library-path` CLI option) takes
        # precedence over the project-configured value. Crucially, we must
        # distinguish an *explicit* global override from an absent one: passing
        # `--library-path none` stores an explicit ``None`` to disable loading
        # entirely, and that must win over any project `library_path`. Using a
        # sentinel (rather than truthiness) keeps the explicit ``None`` from
        # silently falling back to the project value.
        _unset = object()
        global_library_path = config.get("library_path", default=_unset)
        if global_library_path is _unset:
            library_path = config.get_section(
                (self.templater_selector, self.name, "library_path")
            )
        else:
            library_path = global_library_path
        if not library_path:
            return {}

        libraries = JinjaTemplater.Libraries()

        # If library_path has __init__.py we parse it as one module, else we parse it
        # a set of modules
        is_library_module = os.path.exists(os.path.join(library_path, "__init__.py"))
        library_module_name = os.path.basename(library_path)

        # Need to go one level up to parse as a module correctly
        walk_path = (
            os.path.join(library_path, "..") if is_library_module else library_path
        )

        for module_finder, module_name, _ in pkgutil.walk_packages([walk_path]):
            # skip other modules that can be near module_dir
            if is_library_module and not module_name.startswith(library_module_name):
                continue

            # import_module is deprecated as of python 3.4. This follows roughly
            # the guidance of the python docs:
            # https://docs.python.org/3/library/importlib.html#approximating-importlib-import-module
            spec = module_finder.find_spec(module_name, None)
            assert spec, (
                f"Module {module_name} failed to be found despite being listed."
            )
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            assert spec.loader, f"Module {module_name} missing expected loader."
            spec.loader.exec_module(module)

            if "." in module_name:  # nested modules have `.` in module_name
                *module_path, last_module_name = module_name.split(".")
                # find parent module recursively
                parent_module = reduce(
                    lambda res, path_part: getattr(res, path_part),
                    module_path,
                    libraries,
                )

                # set attribute on module object to make jinja working correctly
                setattr(parent_module, last_module_name, module)
            else:
                # set attr on `libraries` obj to make it work in jinja nicely
                setattr(libraries, module_name, module)

        if is_library_module:
            # when library is module we have one more root module in hierarchy and we
            # remove it
            libraries = getattr(libraries, library_module_name)

        # remove magic methods from result
        return {k: v for k, v in libraries.__dict__.items() if not k.startswith("__")}

    @classmethod
    def _crawl_tree(
        cls, tree: jinja2.nodes.Node, variable_names: set[str], raw: str
    ) -> Iterator[SQLTemplaterError]:
        """Crawl the tree looking for occurrences of the undeclared values."""
        # First iterate through children
        for elem in tree.iter_child_nodes():
            yield from cls._crawl_tree(elem, variable_names, raw)
        # Then assess self
        if (
            isinstance(tree, jinja2.nodes.Name)
            and getattr(tree, "name") in variable_names
        ):
            line_no: int = getattr(tree, "lineno")
            tree_name: str = getattr(tree, "name")
            line = raw.split("\n")[line_no - 1]
            pos = line.index(tree_name) + 1
            yield SQLTemplaterError(
                f"Undefined jinja template variable: {tree_name!r}",
                line_no=line_no,
                line_pos=pos,
            )

    def _get_jinja_env_kwargs(self, config: Optional[FluffConfig]) -> dict[str, str]:
        """Read optional Jinja delimiter overrides from config.

        Returns a dict of kwargs to splat into SandboxedEnvironment.
        All keys are optional; absent keys fall back to Jinja defaults
        (``{{ }}`` for variables, ``{% %}`` for blocks).
        """
        kwargs: dict[str, str] = {}
        if not config:
            return kwargs
        for key in (
            "variable_start_string",
            "variable_end_string",
            "block_start_string",
            "block_end_string",
            "comment_start_string",
            "comment_end_string",
        ):
            val = config.get_section((self.templater_selector, self.name, key))
            if val is not None:
                kwargs[key] = val
        return kwargs

    def _get_jinja_env(self, config: Optional[FluffConfig] = None) -> Environment:
        """Get a properly configured jinja environment.

        This method returns a properly configured jinja environment. It
        first checks if the 'ignore' key is present in the config dictionary and
        if it contains the value 'templating'. If so, it creates a subclass of
        FileSystemLoader called SafeFileSystemLoader that overrides the
        get_source method to handle missing templates when templating is ignored.
        If 'ignore' is not present or does not contain 'templating', it uses the
        regular FileSystemLoader. It then sets the extensions to ['jinja2.ext.do']
        and adds the DBTTestExtension and DBTMaterializationExtension if the
        _apply_dbt_builtins method returns True. Finally, it returns a
        SandboxedEnvironment object with the specified settings.

        Args:
            config (dict, optional): A dictionary containing configuration settings.

        Returns:
            jinja2.Environment: A properly configured jinja environment.
        """
        loader: Optional[FileSystemLoader]
        macros_path = self._get_macros_path(config, "load_macros_from_path")
        loader_search_path = self._get_loader_search_path(config)
        final_search_path = (loader_search_path or []) + (macros_path or [])

        ignore_templating = config and "templating" in config.get("ignore")
        if ignore_templating:

            class SafeFileSystemLoader(FileSystemLoader):
                def get_source(
                    self, environment: Environment, name: str
                ) -> tuple[str, str, Callable[..., Any]]:
                    try:
                        if not isinstance(name, DummyUndefined):
                            return super().get_source(environment, name)
                        raise TemplateNotFound(str(name))
                    except TemplateNotFound:
                        # When ignore=templating is set, treat missing files
                        # or attempts to load an "Undefined" file as the first
                        # 'base' part of the name / filename rather than failing.
                        templater_logger.debug(
                            "Providing dummy contents for Jinja macro file: %s", name
                        )
                        value = os.path.splitext(os.path.basename(str(name)))[0]
                        return value, f"{value}.sql", lambda: False

            loader = SafeFileSystemLoader(final_search_path or [])
        else:
            loader = FileSystemLoader(final_search_path) if final_search_path else None
        extensions: list[Union[str, type[Extension]]] = ["jinja2.ext.do"]
        environment_class = SandboxedEnvironment
        if self._apply_dbt_builtins(config):
            extensions.append(DBTTestExtension)
            extensions.append(DBTMaterializationExtension)
            environment_class = DbtSandboxedEnvironment

        return environment_class(
            # We explicitly want to preserve newlines.
            keep_trailing_newline=True,
            # The do extension allows the "do" directive
            autoescape=False,
            extensions=extensions,
            loader=loader,
            **self._get_jinja_env_kwargs(config),
        )

    def _get_macros_path(
        self, config: Optional[FluffConfig], key: str
    ) -> Optional[list[str]]:
        """Get the list of macros paths from the provided config object.

        This method searches for a config section specified by the
        templater_selector, name, and key specified. If the section is
        found, it retrieves the value associated with that section and splits it into
        a list of strings using a comma as the delimiter. The resulting list is
        stripped of whitespace and empty strings and returned. If the section is not
        found or the resulting list is empty, it returns None.

        Args:
            config (FluffConfig): The config object to search for the macros path
                section.
            key (str): Key to load the macros path from the config file.
                Also used for loading the excluding macros path from config.

        Returns:
            Optional[list[str]]: The list of macros paths if found, None otherwise.
        """
        if config:
            macros_path = config.get_section((self.templater_selector, self.name, key))
            if macros_path:
                result = [s.strip() for s in macros_path.split(",") if s.strip()]
                if result:
                    return result
        return None

    def _get_loader_search_path(
        self, config: Optional[FluffConfig]
    ) -> Optional[list[str]]:
        """Get the list of Jinja loader search paths from the provided config object.

        This method searches for a config section specified by the
        templater_selector, name, and 'loader_search_path' keys. If the section is
        found, it retrieves the value associated with that section and splits it into
        a list of strings using a comma as the delimiter. The resulting list is
        stripped of whitespace and empty strings and returned. If the section is not
        found or the resulting list is empty, it returns None.

        Args:
            config (FluffConfig): The config object to search for the loader search
                path section.

        Returns:
            Optional[list[str]]: The list of loader search paths if found, None
                otherwise.
        """
        if config:
            loader_search_path = config.get_section(
                (self.templater_selector, self.name, "loader_search_path")
            )
            if loader_search_path:
                result = [s.strip() for s in loader_search_path.split(",") if s.strip()]
                if result:
                    return result
        return None

    def _get_jinja_analyzer(self, raw_str: str, env: Environment) -> JinjaAnalyzer:
        """Creates a new object derived from JinjaAnalyzer.

        Derived classes can provide their own analyzers (e.g. to support custom Jinja
        tags).
        """
        return JinjaAnalyzer(raw_str, env)

    def _apply_dbt_builtins(self, config: Optional[FluffConfig]) -> bool:
        """Check if dbt builtins should be applied from the provided config object.

        This method searches for a config section specified by the
        templater_selector, name, and 'apply_dbt_builtins' keys. If the section
        is found, it returns the value associated with that section. If the
        section is not found, it returns False.

        Args:
            config (FluffConfig): The config object to search for the apply_dbt_builtins
                section.

        Returns:
            bool: True if dbt builtins should be applied, False otherwise.
        """
        if config:
            apply_dbt_builtins = config.get_section(
                (self.templater_selector, self.name, "apply_dbt_builtins")
            )
            # If the config is totally absent for this templater, default to False,
            # but for any other value that isn't boolean, throw an error.
            if apply_dbt_builtins is None:
                apply_dbt_builtins = False
            assert isinstance(apply_dbt_builtins, bool), (
                f"`apply_dbt_builtins` for {self.templater_selector}.{self.name} "
                f"must be True/False, not {apply_dbt_builtins!r}"
            )
            return apply_dbt_builtins
        return False

    def _get_env_context(
        self,
        fname: Optional[str],
        config: Optional[FluffConfig],
        env: Environment,
    ) -> dict[str, Any]:
        """Get the templating context from the config.

        NOTE: This closely mirrors the `get_context` method which we inherit from the
        python templater, but extends the signature. For that reason we define a new
        method here, which internally refers to `get_context`.

        Args:
            fname (str, optional): The name of the file.
            config (dict, optional): The configuration.
            env: The Jinja Environment.

        Returns:
            dict: The templating context.
        """
        # Load the context
        live_context = self.get_context(fname, config)
        restore_modules = None
        # Apply dbt builtin functions if we're allowed.
        if config:
            # first make libraries available in the context
            # so they can be used by the macros too
            libraries = self._extract_libraries_from_config(config=config)
            live_context.update(libraries)

            jinja_filters = libraries.get("SQLFLUFF_JINJA_FILTERS")
            if jinja_filters:
                env.filters.update(jinja_filters)

            if self._apply_dbt_builtins(config):
                for name in DBT_BUILTINS:
                    # Only apply if it hasn't already been set at this stage.
                    if name not in live_context:
                        live_context[name] = DBT_BUILTINS[name]
                if "modules" not in live_context:
                    modules = get_dbt_modules()
                    live_context["modules"] = modules
                    restore_modules = modules.snapshot_for_trace()

        # Load macros from path (if applicable)
        if config:
            # References to variables are fixed when macros are compiled. In
            # order to handle macros that refer to other macros from another
            # file, we have to make two passes:

            # Pass 1: get all macro names and insert late-bound functions into
            # the context for every known macro.
            macro_names = self._extract_macros(
                config=config, env=env, ctx=live_context
            ).keys()
            # Discovery runs top-level statements too. Only the binding pass
            # should leave changes in the builtin modules.
            if restore_modules is not None:
                restore_modules()
            late_binding_macros = {}
            for k in macro_names:

                def late_binding_macro(macro_name: str) -> Callable[..., Any]:
                    return lambda *args, **kwargs: live_context[macro_name](
                        *args, **kwargs
                    )

                late_binding_macros[k] = late_binding_macro(k)
            # Pass 2: load the macros, with the late bindings in the context
            live_context.update(
                self._extract_macros(
                    config=config, env=env, ctx=live_context | late_binding_macros
                )
            )

        return live_context

    def construct_render_func(
        self, fname: Optional[str] = None, config: Optional[FluffConfig] = None
    ) -> tuple[Environment, dict[str, Any], Callable[[str], str]]:
        """Builds and returns objects needed to create and run templates.

        Args:
            fname (Optional[str]): The name of the file.
            config (Optional[dict]): The configuration settings.

        Returns:
            tuple[Environment, dict, Callable[[str], str]]: A tuple
            containing the following:
                - env (Environment): An instance of the 'Environment' class.
                - live_context (dict): A dictionary containing the live context.
                - render_func (Callable[[str], str]): A callable function
                that is used to instantiate templates.
        """
        # Load the context
        env = self._get_jinja_env(config)
        live_context = self._get_env_context(fname, config, env)

        def render_func(in_str: str) -> str:
            """Used by JinjaTracer to instantiate templates.

            This function is a closure capturing internal state from process().
            Note that creating templates involves quite a bit of state known to
            _this_ function but not to JinjaTracer.

            https://www.programiz.com/python-programming/closure
            """
            try:
                template = env.from_string(in_str, globals=live_context)
            except TemplateSyntaxError as err:  # pragma: no cover
                # NOTE: If the template fails to parse, then this clause
                # will be triggered. However in normal that should never
                # happen because the template should already have been
                # validated by the point this is called. Typically that
                # happens when searching for undefined variables.
                raise SQLTemplaterError(
                    f"Late failure to parse jinja template: {err}.",
                    line_no=err.lineno,
                )
            return template.render()

        return env, live_context, render_func

    def _construct_trace_renderer(
        self, fname: str, config: Optional[FluffConfig]
    ) -> tuple[Environment, dict[str, Any], Callable[[str], str]]:
        """Keep builtin dbt modules stable across internal renders."""
        env, context, render = self.construct_render_func(fname=fname, config=config)
        modules = context.get("modules")
        if not isinstance(modules, DbtModules) or modules is self.override_context.get(
            "modules"
        ):
            return env, context, render

        restore = modules.snapshot_for_trace()

        def render_for_trace(in_str: str) -> str:
            try:
                return render(in_str)
            finally:
                restore()

        return env, context, render_for_trace

    def _generate_violations_for_undefined_variables(
        self,
        in_str: str,
        syntax_tree: jinja2.nodes.Template,
        undefined_variables: set[str],
    ) -> list[SQLTemplaterError]:
        """Generates violations for any undefined variables."""
        violations: list[SQLTemplaterError] = []
        if undefined_variables:
            # Lets go through and find out where they are:
            for template_err_val in self._crawl_tree(
                syntax_tree, undefined_variables, in_str
            ):
                violations.append(template_err_val)
        return violations

    @staticmethod
    def _init_undefined_tracking(
        live_context: dict[str, Any],
        potentially_undefined_variables: Iterable[str],
        ignore_templating: bool = False,
    ) -> set[str]:
        """Sets up tracing of undefined template variables.

        NOTE: This works by mutating the `live_context` which
        is being used by the environment.
        """
        # NOTE: This set is modified by the `UndefinedRecorder` when run.
        undefined_variables: set[str] = set()

        for val in potentially_undefined_variables:
            if val not in live_context:
                if ignore_templating:
                    live_context[val] = DummyUndefined.create(val)
                else:
                    live_context[val] = UndefinedRecorder(val, undefined_variables)

        return undefined_variables

    @large_file_check
    def process(
        self,
        *,
        in_str: str,
        fname: str,
        config: Optional[FluffConfig] = None,
        formatter: Optional[FormatterInterface] = None,
    ) -> tuple[TemplatedFile, list[SQLTemplaterError]]:
        """Process a string and return the new string.

        Note that the arguments are enforced as keywords
        because Templaters can have differences in their `process`
        method signature. A Templater that only supports reading
        from a file would need the following signature:
            process(*, fname, in_str=None, config=None)
            (arguments are swapped)

        Args:
            in_str (str): The input string.
            fname (str, optional): The filename of this string. This is
                mostly for loading config files at runtime.
            config (FluffConfig): A specific config to use for this
                templating operation. Only necessary for some templaters.
            formatter (CallbackFormatter): Optional object for output.

        Raises:
            ValueError: If the 'config' argument is not provided.
            SQLTemplaterError: If templating fails fatally, then this method
                should raise a :obj:`SQLTemplaterError` instead which will be
                caught and displayed appropriately.

        Returns:
            tuple[TemplatedFile, list[SQLTemplaterError]]: A tuple containing the
            templated file and a list of violations.
        """
        if not config:  # pragma: no cover
            raise ValueError(
                "For the jinja templater, the `process()` method requires a config "
                "object."
            )

        # Fast path: a file with no Jinja markers renders to itself, so skip
        # environment construction, Jinja parsing, rendering and tracing
        # entirely. The environment always uses the standard Jinja delimiters
        # (see `_get_jinja_env`) and `keep_trailing_newline=True`, so if none
        # of `{{`, `{%` or `{#` appear then the rendered output is exactly the
        # input, there can be no undefined variables, and the file is a single
        # literal slice (matching what `slice_file` would return). We only
        # skip when no macro or library loading is configured, because
        # loading macros (from config or from a path) and loading libraries
        # (from `library_path`) is validated at construction time and can
        # raise user-facing errors which we must preserve. An empty `in_str`
        # is excluded because `TemplatedFile`'s default single-slice
        # construction produces a zero-length literal slice, which the
        # coverage check in `process_with_variants` treats as "uncovered" and
        # uses to synthesise a spurious extra variant.
        if (
            in_str
            and not re.search(r"\{[{%#]", in_str)
            and not self._get_jinja_env_kwargs(config)
            and not self._get_macros_path(config, "load_macros_from_path")
            and not config.get_section((self.templater_selector, self.name, "macros"))
            and not config.get("library_path")
            and not config.get_section(
                (self.templater_selector, self.name, "library_path")
            )
        ):
            return TemplatedFile(in_str, fname=fname), []

        env, live_context, render_func = self._construct_trace_renderer(
            fname=fname, config=config
        )

        # Attempt to identify any undeclared variables or syntax errors.
        # The majority of variables will be found during the _crawl_tree
        # step rather than this first Exception which serves only to catch
        # catastrophic errors.
        try:
            syntax_tree = env.parse(in_str)
            generated_source, potentially_undefined_variables = (
                _generate_and_find_undeclared(env, in_str, syntax_tree)
            )
        except Exception as err:
            templater_error = SQLTemplaterError(
                "Failed to parse Jinja syntax. Correct the syntax or select an "
                "alternative templater. Error: " + str(err)
            )
            # Capture a line number if we can.
            if isinstance(err, TemplateSyntaxError):
                templater_error.line_no = err.lineno
            raise templater_error

        undefined_variables = self._init_undefined_tracking(
            live_context,
            potentially_undefined_variables,
            ignore_templating=("templating" in config.get("ignore")),
        )

        # Reuse the Python source already generated above when JinjaTracer
        # renders the unmodified template, preserving trace-first render order
        # and deferring bytecode compilation until that render actually runs.
        slice_render_func = render_func
        if generated_source is not None and _uses_default_methods(
            self, JinjaTemplater, "construct_render_func"
        ):
            compiled_code: Optional[CodeType] = None

            def _cached_render_func(template_str: str) -> str:
                nonlocal compiled_code
                if template_str == in_str:
                    if compiled_code is None:
                        compiled_code = env._compile(generated_source, "<template>")
                    return env.template_class.from_code(
                        env, compiled_code, env.make_globals(live_context), None
                    ).render()
                return render_func(template_str)

            slice_render_func = _cached_render_func

        try:
            # Slice the file once rendered.
            raw_sliced, sliced_file, out_str = self.slice_file(
                in_str,
                render_func=slice_render_func,
                config=config,
            )
            return (
                TemplatedFile(
                    source_str=in_str,
                    templated_str=out_str,
                    fname=fname,
                    sliced_file=sliced_file,
                    raw_sliced=raw_sliced,
                ),
                self._generate_violations_for_undefined_variables(
                    in_str, syntax_tree, undefined_variables
                ),
            )
        except (TemplateError, TypeError, ValueError) as err:
            # ValueError is caught to handle multi-variable for-loop unpacking
            # failures, e.g. {% for key, val in undefined_var.items() %} raises
            # "not enough values to unpack" because the undefined stub yields
            # only one element. We surface this as a user-friendly error rather
            # than an unhandled crash.
            templater_logger.info("Unrecoverable Jinja Error: %s", err, exc_info=True)
            raise SQLTemplaterError(
                (
                    "Unrecoverable failure in Jinja templating: {}. Have you "
                    "correctly configured your variables? "
                    "https://docs.sqlfluff.com/en/latest/perma/variables.html"
                ).format(err),
                # We don't have actual line number information, but specify
                # line 1 so users can ignore with "noqa" if they want. (The
                # default is line 0, which can't be ignored because it's not
                # a valid line number.)
                line_no=1,
                line_pos=1,
            )

    def slice_file(
        self,
        raw_str: str,
        render_func: Callable[[str], str],
        config: Optional[FluffConfig] = None,
        append_to_templated: str = "",
    ) -> tuple[list[RawFileSlice], list[TemplatedFileSlice], str]:
        """Slice the file to determine regions where we can fix.

        Args:
            raw_str (str): The raw string to be sliced.
            render_func (Callable[[str], str]): The rendering function to be used.
            config (optional): Optional configuration.
            append_to_templated: Optional string to append to the template.

        Returns:
            tuple[list[RawFileSlice], list[TemplatedFileSlice], str]:
                A tuple containing a list of raw file slices, a list of
                templated file slices, and the templated string.
        """
        # The JinjaTracer slicing algorithm is more robust, but it requires
        # us to create and render a second template (not raw_str).

        templater_logger.info("Slicing File Template")
        templater_logger.debug("    Raw String: %r", raw_str[:80])
        analyzer = self._get_jinja_analyzer(raw_str, self._get_jinja_env(config))
        tracer = analyzer.analyze(render_func)
        trace = tracer.trace(append_to_templated=append_to_templated)
        return trace.raw_sliced, trace.sliced_file, trace.templated_str

    @staticmethod
    def _rectify_templated_slices(
        length_deltas: dict[int, int], sliced_template: list[TemplatedFileSlice]
    ) -> list[TemplatedFileSlice]:
        """This method rectifies the source slices of a variant template.

        :TRICKY: We want to yield variants that _look like_ they were
        rendered from the original template. However, they were actually
        rendered from a modified template, which means they have source
        indices which won't line up with the source files. We correct that
        here by using the length deltas generated earlier from the
        modifications.

        This should ensure that lint issues and fixes for the variants are
        handled correctly and can be combined with those from the original
        template.
        """
        # NOTE: We sort the stack because it's important that it's in order
        # because we're going to be popping from one end of it. There's no
        # guarantee that the items are in a particular order a) because it's
        # a dict and b) because they may have been generated out of order.
        delta_stack = sorted(length_deltas.items(), key=lambda t: t[0])

        adjusted_slices: list[TemplatedFileSlice] = []
        carried_delta = 0
        for tfs in sliced_template:
            if delta_stack:
                idx, d = delta_stack[0]
                if idx == tfs.source_slice.start + carried_delta:
                    adjusted_slices.append(
                        tfs._replace(
                            # "stretch" the slice by adjusting the end more
                            # than the start.
                            source_slice=slice(
                                tfs.source_slice.start + carried_delta,
                                tfs.source_slice.stop + carried_delta - d,
                            )
                        )
                    )
                    carried_delta -= d
                    delta_stack.pop(0)
                    continue

            # No delta match. Just shift evenly.
            adjusted_slices.append(
                tfs._replace(
                    source_slice=slice(
                        tfs.source_slice.start + carried_delta,
                        tfs.source_slice.stop + carried_delta,
                    )
                )
            )
        return adjusted_slices

    @staticmethod
    def _calculate_variant_score(
        raw_sliced: list[RawFileSlice],
        sliced_file: list[TemplatedFileSlice],
        uncovered_slices: set[int],
        original_source_slices: dict[int, slice],
    ) -> int:
        """Compute a score for the variant based from size of covered slices.

        NOTE: We need to map this back to the positions in the original
        file, and only have the positions in the modified file here.
        That means we go translate back via the slice index in raw file.
        """
        # First, work out the literal positions in the modified file which
        # are now covered.
        covered_source_positions = {
            tfs.source_slice.start
            for tfs in sliced_file
            if tfs.slice_type == "literal" and not is_zero_slice(tfs.templated_slice)
        }
        # Second, convert these back into indices so we can use them to
        # refer to the unmodified source file.
        covered_raw_slice_idxs = [
            idx
            for idx, raw_slice in enumerate(raw_sliced)
            if raw_slice.source_idx in covered_source_positions
        ]

        return sum(
            slice_length(original_source_slices[idx])
            for idx in covered_raw_slice_idxs
            if idx in uncovered_slices
        )

    def _handle_unreached_code(
        self,
        in_str: str,
        render_func: Callable[[str], str],
        uncovered_slices: set[int],
        config: Optional[FluffConfig] = None,
        append_to_templated: str = "",
    ) -> Iterator[tuple[list[RawFileSlice], list[TemplatedFileSlice], str]]:
        """Address uncovered slices by tweaking the template to hit them.

        Args:
            in_str (:obj:`str`): The raw source file.
            render_func (:obj:`callable`): The render func for the templater.
            uncovered_slices (:obj:`set` of :obj:`int`): Indices of slices in the raw
                file which are not rendered in the original rendering. These are the
                slices we'll attempt to hit by modifying the template. NOTE: These are
                indices in the _sequence of slices_, not _character indices_ in the
                raw source file.
            config (:obj:`FluffConfig`, optional): Config so the analyzer uses the
                configured Jinja delimiters when building variants.
            append_to_templated (:obj:`str`, optional): Optional string to append
                to the templated file.
        """
        env = self._get_jinja_env(config)
        analyzer = self._get_jinja_analyzer(in_str, env)
        tracer_copy = analyzer.analyze(render_func)

        max_variants_generated = 10
        max_variants_returned = 5
        variants: dict[str, tuple[int, JinjaTrace, dict[int, int]]] = {}

        # Create a mapping of the original source slices before modification so
        # we can adjust the positions post-modification.
        original_source_slices = {
            idx: raw_slice.source_slice()
            for idx, raw_slice in enumerate(tracer_copy.raw_sliced)
        }

        for uncovered_slice in sorted(uncovered_slices)[:max_variants_generated]:
            tracer_probe = copy.deepcopy(tracer_copy)
            tracer_trace = copy.deepcopy(tracer_copy)
            override_raw_slices = []
            # `length_deltas` is to keep track of the length changes associated
            # with the changes we're making so we can correct the positions in
            # the resulting template.
            length_deltas: dict[int, int] = {}
            # Find a path that takes us to 'uncovered_slice'.
            choices = tracer_probe.move_to_slice(uncovered_slice, 0)
            for branch, options in choices.items():
                raw_file_slice = tracer_probe.raw_sliced[branch]
                if raw_file_slice.tag in ("if", "elif"):
                    # Replace the existing "if" of "elif" expression with a new,
                    # hardcoded value that hits the target slice in the template
                    # (here that is options[0]).
                    new_value = "True" if options[0] == branch + 1 else "False"
                    new_source = (
                        f"{env.block_start_string} {raw_file_slice.tag} "
                        f"{new_value} {env.block_end_string}"
                    )
                    tracer_trace.raw_slice_info[
                        raw_file_slice
                    ].alternate_code = new_source
                    override_raw_slices.append(branch)
                    length_deltas[raw_file_slice.source_idx] = len(new_source) - len(
                        raw_file_slice.raw
                    )

            # Render and analyze the template with the overrides.
            variant_key = tuple(
                (
                    cast(str, tracer_trace.raw_slice_info[rs].alternate_code)
                    if idx in override_raw_slices
                    and tracer_trace.raw_slice_info[rs].alternate_code is not None
                    else rs.raw
                )
                for idx, rs in enumerate(tracer_trace.raw_sliced)
            )
            # In some cases (especially with nested if statements), we may
            # generate a variant that duplicates an existing variant. Skip
            # those.
            variant_raw_str = "".join(variant_key)
            if variant_raw_str not in variants:
                analyzer = self._get_jinja_analyzer(variant_raw_str, env)
                tracer_trace = analyzer.analyze(render_func)
                try:
                    trace = tracer_trace.trace(
                        append_to_templated=append_to_templated,
                    )
                except Exception:
                    # If we get an error tracing the variant, skip it. This may
                    # happen for a variety of reasons. Basically there's no
                    # guarantee that the variant will be valid Jinja.
                    continue
                else:
                    # Compute a score for the variant based on the size of initially
                    # uncovered literal slices it hits.
                    score = self._calculate_variant_score(
                        raw_sliced=trace.raw_sliced,
                        sliced_file=trace.sliced_file,
                        uncovered_slices=uncovered_slices,
                        original_source_slices=original_source_slices,
                    )

                    variants[variant_raw_str] = (score, trace, length_deltas)

        # Return the top-scoring variants.
        sorted_variants: list[tuple[int, JinjaTrace, dict[int, int]]] = sorted(
            variants.values(), key=lambda v: v[0], reverse=True
        )
        for _, trace, deltas in sorted_variants[:max_variants_returned]:
            # Rectify the source slices of the generated template, which should
            # ensure that lint issues and fixes for the variants are handled
            # correctly and can be combined with those from the original template.
            adjusted_slices = self._rectify_templated_slices(
                deltas,
                trace.sliced_file,
            )
            yield (
                tracer_copy.raw_sliced,
                adjusted_slices,
                trace.templated_str,
            )

    @large_file_check
    def process_with_variants(
        self,
        *,
        in_str: str,
        fname: str,
        config: Optional[FluffConfig] = None,
        formatter: Optional[FormatterInterface] = None,
    ) -> Iterator[tuple[TemplatedFile, list[SQLTemplaterError]]]:
        """Process a string and return one or more variant renderings.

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
        templated_file, violations = self.process(
            in_str=in_str, fname=fname, config=config, formatter=formatter
        )
        yield templated_file, violations

        # Find uncovered code (if any), tweak the template to hit that code.
        # First, identify the literals which _are_ covered.
        covered_literal_positions = {
            tfs.source_slice.start
            for tfs in templated_file.sliced_file
            # It's covered if it's rendered
            if not is_zero_slice(tfs.templated_slice)
        }
        templater_logger.debug(
            "Covered literal positions %s", covered_literal_positions
        )

        uncovered_literal_idxs = {
            idx
            for idx, raw_slice in enumerate(templated_file.raw_sliced)
            if raw_slice.slice_type == "literal"
            and raw_slice.source_idx not in covered_literal_positions
            and not self._is_unreached_whitespace_adjacent_to_trim_tag(
                templated_file.raw_sliced, idx
            )
        }
        templater_logger.debug(
            "Uncovered literals correspond to slices %s", uncovered_literal_idxs
        )

        # If every literal is already covered, there's no unreached code to
        # find, so there are no variants beyond the one already yielded above.
        # Skip building a render function entirely in that case (e.g. a
        # literal-only file handled by the fast path in `process()`).
        if not uncovered_literal_idxs:
            return

        # NOTE: No validation required as all validation done in the `.process()`
        # call above.
        _, _, render_func = self._construct_trace_renderer(fname=fname, config=config)

        for raw_sliced, sliced_file, templated_str in self._handle_unreached_code(
            in_str, render_func, uncovered_literal_idxs, config=config
        ):
            yield (
                TemplatedFile(
                    source_str=in_str,
                    templated_str=templated_str,
                    fname=fname,
                    sliced_file=sliced_file,
                    raw_sliced=raw_sliced,
                ),
                violations,
            )

    @staticmethod
    def _exclude_macros(macro_path: str, exclude_macros_path: list[str]) -> bool:
        """Determines if a macro is within the exclude macros path.

        These macros will be ignored and not loaded into context

        Args:
            macro_path (str): Str of the path to the macro
            exclude_macros_path (list[str]): Str of the path to the macros to exclude

        Returns:
            bool: True if the macro should be excluded
        """
        for exclude_path in exclude_macros_path:
            macro_path_normalized = os.path.normpath(os.path.abspath(macro_path))
            exclude_path_normalized = os.path.normpath(exclude_path)
            if exclude_path_normalized in macro_path_normalized:
                templater_logger.debug("Skipping this macro file: %s", macro_path)
                return True
        return False


class DummyUndefined(jinja2.Undefined):
    """Acts as a dummy value to try and avoid template failures.

    Inherits from jinja2.Undefined so Jinja's default() filter will
    treat it as a missing value, even though it has a non-empty value
    in normal contexts.
    """

    # Tell Jinja this object is safe to call and does not alter data.
    # https://jinja.palletsprojects.com/en/2.9.x/sandbox/#jinja2.sandbox.SandboxedEnvironment.is_safe_callable
    unsafe_callable = False
    # https://jinja.palletsprojects.com/en/3.0.x/sandbox/#jinja2.sandbox.SandboxedEnvironment.is_safe_callable
    alters_data = False

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name

    def __str__(self) -> str:
        return self.name.replace(".", "_")

    @classmethod
    def create(cls, name: str) -> "DummyUndefined":
        """Factory method.

        When ignoring=templating is configured, use 'name' as the value for
        undefined variables. We deliberately avoid recording and reporting
        undefined variables as errors. Using 'name' as the value won't always
        work, but using 'name', combined with implementing the magic methods
        (such as __eq__, see above), works well in most cases.
        """
        templater_logger.debug(
            "Providing dummy value for undefined Jinja variable: %s", name
        )
        result = DummyUndefined(name)
        return result

    def __getattr__(self, item: str) -> "DummyUndefined":
        """Intercept any calls to undefined attributes.

        Args:
            item (str): The name of the attribute.

        Returns:
            object: A dynamically created instance of this class.
        """
        return self.create(f"{self.name}.{item}")

    # Implement the most common magic methods. This helps avoid
    # templating errors for undefined variables.
    # https://www.tutorialsteacher.com/python/magic-methods-in-python
    def _self_impl(self, *args: Any, **kwargs: Any) -> "DummyUndefined":
        """Return an instance of the class itself.

        Args:
            *args: Variable length argument list.
            **kwargs: Arbitrary keyword arguments.

        Returns:
            object: An instance of the class itself.
        """
        return self

    def _bool_impl(self, *args: Any, **kwargs: Any) -> bool:
        """Return a boolean value.

        Args:
            *args: Variable length argument list.
            **kwargs: Arbitrary keyword arguments.

        Returns:
            bool: A boolean value.
        """
        return True

    # We're intentionally changing the behaviour here compared to the base
    # class of Undefined. That means we're going to silence the `assignment`
    # mypy warnings. Operations on an undefined result in another undefined.
    __add__ = __sub__ = __mul__ = _self_impl  # type: ignore[assignment]
    __floordiv__ = __truediv__ = _self_impl  # type: ignore[assignment]
    __mod__ = __pow__ = _self_impl  # type: ignore[assignment]
    __pos__ = __neg__ = _self_impl  # type: ignore[assignment]
    __lshift__ = __rshift__ = _self_impl
    __getitem__ = _self_impl  # type: ignore[assignment]
    __invert__ = _self_impl
    __call__ = _self_impl  # type: ignore[assignment]
    # Boolean operations on an undefined are handled separately.
    __and__ = __or__ = __xor__ = __bool__ = _bool_impl
    __lt__ = __le__ = __ge__ = __gt__ = _bool_impl  # type: ignore[assignment]
    __eq__ = __ne__ = _bool_impl

    def __hash__(self) -> int:  # pragma: no cover
        """Return a constant hash value.

        Returns:
            int: A constant hash value.
        """
        # This is called by the "in" operator, among other things.
        return 0

    def __iter__(self) -> Iterator["DummyUndefined"]:
        """Return an iterator that contains only the instance of the class itself.

        Returns:
            iterator: An iterator.
        """
        return [self].__iter__()


class DBTTestExtension(Extension):
    """Jinja extension to handle the dbt test tag."""

    tags = {"test"}

    def parse(self, parser: jinja2.parser.Parser) -> jinja2.nodes.Macro:
        """Parses out the contents of the test tag."""
        node = jinja2.nodes.Macro(lineno=next(parser.stream).lineno)
        test_name = parser.parse_assign_target(name_only=True).name

        parser.parse_signature(node)
        node.name = f"test_{test_name}"
        node.body = parser.parse_statements(("name:endtest",), drop_needle=True)
        return node


class DBTMaterializationExtension(Extension):
    """Jinja extension to handle the dbt materialization tag.

    dbt defines custom materializations with a block of the form
    ``{% materialization <name>, adapter='<adapter>' %}`` (or ``default``
    instead of ``adapter=...``), which it compiles into a macro called
    ``materialization_<name>_<adapter>``.
    """

    tags = {"materialization"}

    def parse(self, parser: jinja2.parser.Parser) -> jinja2.nodes.Macro:
        """Parses out the contents of the materialization tag."""
        node = jinja2.nodes.Macro(lineno=next(parser.stream).lineno)
        materialization_name = parser.parse_assign_target(name_only=True).name
        adapter_name = "default"
        node.args = []
        node.defaults = []

        while parser.stream.skip_if("comma"):
            target = parser.parse_assign_target(name_only=True)
            if target.name == "default":
                continue
            elif target.name == "adapter":
                parser.stream.expect("assign")
                adapter = parser.parse_expression()
                if not isinstance(adapter, jinja2.nodes.Const):
                    parser.fail(
                        "The adapter of a materialization must be a literal.",
                        adapter.lineno,
                    )
                if (
                    not isinstance(adapter.value, str)
                    or not adapter.value.isidentifier()
                ):
                    parser.fail(
                        f"Invalid adapter name {adapter.value!r} for materialization "
                        f"{materialization_name!r}. Adapter names must be valid "
                        "identifiers.",
                        adapter.lineno,
                    )
                adapter_name = adapter.value
            elif target.name == "supported_languages":
                # dbt passes this to the materialization macro as a parameter.
                target.set_ctx("param")
                node.args.append(target)
                parser.stream.expect("assign")
                node.defaults.append(parser.parse_expression())
            else:
                parser.fail(
                    f"Unexpected argument {target.name!r} for materialization "
                    f"{materialization_name!r}.",
                    target.lineno,
                )

        if not any(arg.name == "supported_languages" for arg in node.args):
            # Like dbt, default to a materialization which only supports SQL.
            node.args.append(jinja2.nodes.Name("supported_languages", "param"))
            node.defaults.append(jinja2.nodes.List([jinja2.nodes.Const("sql")]))

        node.name = f"materialization_{materialization_name}_{adapter_name}"
        node.body = parser.parse_statements(
            ("name:endmaterialization",), drop_needle=True
        )
        return node
