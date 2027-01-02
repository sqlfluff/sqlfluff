"""Implementation of Rule CP01."""

import string
from typing import TYPE_CHECKING, Callable, Optional

import regex

from sqlfluff.core.parser import BaseSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.config_info import get_config_info
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler

try:
    import sqlfluffrs

    _HAS_SQLFLUFFRS = True
    _HAS_RUST_RULE_SPEC = hasattr(sqlfluffrs, "RsRuleSpec")
    _ORIG_CP01_VIOLATIONS = getattr(sqlfluffrs, "cp01_violations", None)
except ImportError:  # pragma: no cover
    _HAS_SQLFLUFFRS = False
    _HAS_RUST_RULE_SPEC = False
    _ORIG_CP01_VIOLATIONS = None

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.config import FluffConfig
    from sqlfluff.core.dialects import Dialect
    from sqlfluffrs import RsTree


# The capitalisation rules change the case of ASCII letters only. Databases
# such as PostgreSQL, SQLite and DuckDB fold only ASCII letters in unquoted
# names, so changing the case of any other letter would rename it: LÄNGE isn't
# länge there, and Python's "ß".upper() is "SS".
_TO_UPPER = str.maketrans(string.ascii_lowercase, string.ascii_uppercase)
_TO_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)


def is_capitalizable(character: str) -> bool:
    """Is the character an ASCII letter, the only kind whose case changes?"""
    return character in string.ascii_letters


def _to_upper(raw: str) -> str:
    """Upper-case the ASCII letters of ``raw``."""
    return raw.translate(_TO_UPPER)


def _to_lower(raw: str) -> str:
    """Lower-case the ASCII letters of ``raw``."""
    return raw.translate(_TO_LOWER)


def _to_capitalised(raw: str) -> str:
    """Upper-case the first character of ``raw`` and lower-case the rest."""
    return _to_upper(raw[:1]) + _to_lower(raw[1:])


def _is_upper(raw: str) -> bool:
    """Does ``raw`` have an upper-case ASCII letter and no lower-case one?"""
    return any(c in string.ascii_uppercase for c in raw) and not any(
        c in string.ascii_lowercase for c in raw
    )


class Rule_CP01(BaseRule):
    """Inconsistent capitalisation of keywords.

    **Anti-pattern**

    In this example, ``select`` is in lower-case whereas ``FROM`` is in upper-case.

    .. code-block:: sql

        select
            a
        FROM foo

    **Best practice**

    Make all keywords either in upper-case or in lower-case.

    .. code-block:: sql

        SELECT
            a
        FROM foo

        -- Also good

        select
            a
        from foo
    """

    name = "capitalisation.keywords"
    aliases = ("L010",)
    groups: tuple[str, ...] = ("all", "core", "capitalisation")
    is_fix_compatible = True

    lint_phase = "post"
    # Binary operators behave like keywords too.
    crawl_behaviour = SegmentSeekerCrawler({"keyword", "binary_operator", "date_part"})
    # Skip literals (which are also keywords) as they have their own rule (CP04)
    _exclude_types: tuple[str, ...] = ("literal",)
    _exclude_parent_types: tuple[str, ...] = (
        "data_type",
        "datetime_type_identifier",
        "primitive_type",
    )
    config_keywords = ["capitalisation_policy", "ignore_words", "ignore_words_regex"]
    # Human readable target elem for description
    _description_elem = "Keywords"

    def _is_rust_batch_unpatched(self) -> bool:
        return (
            _HAS_RUST_RULE_SPEC
            and sqlfluffrs.cp01_violations is _ORIG_CP01_VIOLATIONS
            and type(self)._eval_rust_leaf_edits is _ORIG_CP01_EVAL_LEAF_EDITS
            and type(self)._get_or_rebuild_rust_tree
            is BaseRule._get_or_rebuild_rust_tree
        )

    def _rust_rule_spec(
        self,
        dialect: "Dialect",
        config: "FluffConfig",
    ) -> Optional[object]:
        if not self._is_rust_batch_unpatched():
            return None
        if self.name != "capitalisation.keywords":
            return None
        if getattr(self, "ignore_words_regex", None):
            return None
        return sqlfluffrs.RsRuleSpec.cp01(
            str(getattr(self, "capitalisation_policy")),
            self.ignore_words_list,
            bool(config.get("ignore_templated_areas")),
        )

    def _eval_rust(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Rust-native CP01 detection over the arena."""
        rs_tree = context.segment._rs_tree
        if rs_tree is None:
            return None  # pragma: no cover
        edits = self._eval_rust_leaf_edits(rs_tree, context.dialect, context.config)
        if edits is None:
            return None
        return self._leaf_edits_to_lint_results(context.segment, edits)

    def _eval_rust_leaf_edits(
        self,
        rs_tree: "RsTree",
        dialect: "Dialect",
        config: "FluffConfig",
    ) -> Optional[list[tuple[int, str, str]]]:
        """Return Rust-detected ``(leaf_idx, fixed_raw, desc)`` edits, or ``None``.

        Returning ``None`` tells the linter to flush any pending batch and fall
        back to ``crawl()`` / ``_eval_rust()`` (or Python ``_eval()``).
        """
        if not _HAS_SQLFLUFFRS:
            return None  # pragma: no cover
        # Linter calls `_eval_rust_leaf_edits` directly on each rule during the
        # Arena -> Arena batch path. CP02 inherits this method (it only
        # overrides `_eval_rust`), and future or plugin subclasses may as well,
        # so this name guard keeps them out of CP01's keyword batch path. CP04
        # also shares `capitalisation_policy`, so a policy check alone wouldn't
        # distinguish them (CP04 has its own override, see CP04.py).
        if self.name != "capitalisation.keywords":
            return None
        if getattr(self, "ignore_words_regex", None):
            return None
        policy = str(getattr(self, "capitalisation_policy"))
        return self._eval_rust_capitalisation_edits(
            rs_tree, config, sqlfluffrs.cp01_violations, policy
        )

    def _eval_rust_capitalisation_edits(
        self,
        rs_tree: "RsTree",
        config: "FluffConfig",
        violations_fn: Callable[
            ["RsTree", str, list[str], bool], Optional[list[tuple[int, str, str]]]
        ],
        policy: str,
    ) -> Optional[list[tuple[int, str, str]]]:
        """Shared Rust-native detection returning ``(leaf_idx, fixed_raw, desc)``."""
        ignore_words = self.ignore_words_list
        ignore_templated = bool(config.get("ignore_templated_areas"))
        violations = violations_fn(rs_tree, policy, ignore_words, ignore_templated)
        if violations is None:
            return None
        if not violations:
            return []
        consistency = "consistently " if policy == "consistent" else ""
        return [
            (
                leaf_idx,
                fixed_raw,
                f"{self._description_elem} must be {consistency}"
                f"{'capitalised.' if concrete == 'capitalise' else f'{concrete} case.'}",
            )
            for leaf_idx, fixed_raw, concrete in violations
        ]

    def _leaf_edits_to_lint_results(
        self,
        root: BaseSegment,
        edits: list[tuple[int, str, str]],
    ) -> list[LintResult]:
        if not edits:
            return []
        raw_segments = root.raw_segments
        return [
            LintResult(
                anchor=raw_segments[leaf_idx],
                fixes=[self._get_fix(raw_segments[leaf_idx], fixed_raw)],
                description=desc,
            )
            for leaf_idx, fixed_raw, desc in edits
        ]

    def _eval(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Inconsistent capitalisation of keywords.

        We use the `memory` feature here to keep track of cases known to be
        INconsistent with what we've seen so far as well as the top choice
        for what the possible case is.

        """
        # NOTE: Given the dialect structure we can assume the targets have a parent.
        parent: BaseSegment = context.parent_stack[-1]
        if context.segment.is_type(*self._exclude_types) or parent.is_type(
            *self._exclude_parent_types
        ):
            return [LintResult(memory=context.memory)]

        # Only check single tokens, as the Rust version does. A segment of
        # several, like Oracle's ``MULTISET UNION`` operator or DB2's
        # ``CURRENT DATE`` register, can't be edited as one piece, and its
        # keywords are each checked as keywords.
        if not context.segment.is_raw():
            return [LintResult(memory=context.memory)]

        # Used by CP03 (that inherits from this rule)
        # If it's a qualified function_name (i.e with more than one part to
        # function_name). Then it is likely an existing user defined function (UDF)
        # which are case sensitive so ignore for this.
        if parent.get_type() == "function_name" and len(parent.segments) != 1:
            return [LintResult(memory=context.memory)]

        return [self._handle_segment(context.segment, context)]

    def _handle_segment(
        self,
        segment: BaseSegment,
        context: RuleContext,
        raw: Optional[str] = None,
    ) -> LintResult:
        """Check the capitalisation of a segment.

        ``raw`` is the text to check. It defaults to ``segment.raw``. Subclasses
        pass it to check only the part of a segment the user wrote, such as
        the literal text of a partly templated identifier.
        """
        # NOTE: this mutates the memory field.
        memory = context.memory
        self.logger.info("_handle_segment: %s, %s", segment, segment.get_type())
        # Config type hints
        self.ignore_words_regex: str

        # Get the capitalisation policy configuration.
        try:
            cap_policy = self.cap_policy
            cap_policy_opts = self.cap_policy_opts
            ignore_words_list = self.ignore_words_list
            # Not cached: it's core config, and a rule pack is shared by files.
            ignore_templated_areas = context.config.get("ignore_templated_areas")
        except AttributeError:
            # First-time only, read the settings from configuration. This is
            # very slow.
            (
                cap_policy,
                cap_policy_opts,
                ignore_words_list,
                ignore_templated_areas,
            ) = self._init_capitalisation_policy(context)

        check_raw = segment.raw if raw is None else raw

        # Skip if in ignore list. The ignore settings are matched against the
        # same text that is checked.
        if ignore_words_list and check_raw.lower() in ignore_words_list:
            return LintResult(memory=memory)

        # Skip if matches ignore regex
        if self.ignore_words_regex and regex.search(self.ignore_words_regex, check_raw):
            return LintResult(memory=memory)

        # Skip if templated.  If the user wants to ignore templated areas, we don't
        # even want to look at them to avoid affecting flagging non-template areas
        # that are inconsistent with the template areas. An explicit ``raw`` is
        # literal text, so it is checked even when the segment is templated.
        if segment.is_templated and ignore_templated_areas and raw is None:
            return LintResult(memory=memory)

        # Skip if there's no ASCII letter, as in ``_1`` or ``москва``: it fits
        # every case, so it says nothing about the case used, and there's
        # nothing to change.
        if not any(is_capitalizable(character) for character in check_raw):
            return LintResult(memory=memory)

        refuted_cases = memory.get("refuted_cases", set())

        # Which cases are definitely inconsistent with the segment?
        first_letter_is_lowercase = False
        for character in check_raw:
            if is_capitalizable(character):
                first_letter_is_lowercase = character in string.ascii_lowercase
                break

        # We refute inference of camel, pascal, and snake case.
        # snake, if not explicitly set, can be destructive to
        # variable names, adding underscores.
        # camel and Pascal could allow poorly linted code in,
        # so must be explicitly chosen.
        refuted_cases.update(["camel", "pascal", "snake"])
        if first_letter_is_lowercase:
            refuted_cases.update(["upper", "capitalise"])
            if check_raw != _to_lower(check_raw):
                refuted_cases.update(["lower"])
        else:
            refuted_cases.update(["lower"])
            if check_raw != _to_upper(check_raw):
                refuted_cases.update(["upper"])
            if check_raw != _to_capitalised(check_raw):
                refuted_cases.update(["capitalise"])

        # Update the memory
        memory["refuted_cases"] = refuted_cases

        self.logger.debug(f"Refuted cases after segment '{check_raw}': {refuted_cases}")

        # Skip if no inconsistencies, otherwise compute a concrete policy
        # to convert to.
        if cap_policy == "consistent":
            possible_cases = [c for c in cap_policy_opts if c not in refuted_cases]
            self.logger.debug(
                f"Possible cases after segment '{check_raw}': {possible_cases}"
            )
            if possible_cases:
                # Save the latest possible case and skip
                memory["latest_possible_case"] = possible_cases[0]
                self.logger.debug(
                    f"Consistent capitalization, returning with memory: {memory}"
                )
                return LintResult(memory=memory)
            else:
                concrete_policy = memory.get("latest_possible_case", "upper")
                self.logger.debug(
                    f"Getting concrete policy '{concrete_policy}' from memory"
                )
        else:
            if cap_policy not in refuted_cases:
                # Skip
                self.logger.debug(
                    f"Consistent capitalization {cap_policy}, returning with "
                    f"memory: {memory}"
                )
                return LintResult(memory=memory)
            else:
                concrete_policy = cap_policy
                self.logger.debug(
                    f"Setting concrete policy '{concrete_policy}' from cap_policy"
                )

        # Set the fixed to same as initial in case any of below don't match
        fixed_raw = check_raw
        # We need to change the segment to match the concrete policy
        if concrete_policy in ["upper", "lower", "capitalise"]:
            if concrete_policy == "upper":
                fixed_raw = _to_upper(fixed_raw)
            elif concrete_policy == "lower":
                fixed_raw = _to_lower(fixed_raw)
            elif concrete_policy == "capitalise":
                fixed_raw = _to_capitalised(fixed_raw)
        elif concrete_policy == "pascal":
            # For Pascal we set the first letter in each "word" to uppercase
            # We do not lowercase other letters to allow for PascalCase style
            # words. This does mean we allow all UPPERCASE and also don't
            # correct Pascalcase to PascalCase, but there's only so much we can
            # do. We do correct underscore_words to Underscore_Words.
            fixed_raw = regex.sub(
                "([^a-zA-Z0-9]+|^)([a-zA-Z0-9])([a-zA-Z0-9]*)",
                lambda match: match.group(1) + match.group(2).upper() + match.group(3),
                check_raw,
            )
        elif concrete_policy == "camel":
            # Similar to Pascal, for Camel, we can only do a best efforts approach.
            # This presents as us never changing case mid-string.
            fixed_raw = regex.sub(
                "([^a-zA-Z0-9]+|^)([a-zA-Z0-9])([a-zA-Z0-9]*)",
                lambda match: match.group(1) + match.group(2).lower() + match.group(3),
                check_raw,
            )
        elif concrete_policy == "snake":
            if _is_upper(check_raw):
                fixed_raw = _to_lower(check_raw)
            else:
                fixed_raw = _to_lower(
                    regex.sub(
                        r"(?<=[a-z0-9])([A-Z])|(?<=[A-Za-z])([0-9])"
                        r"|(?<=[0-9])([A-Za-z])",
                        lambda match: "_" + match.group(),
                        check_raw,
                    )
                )

        if fixed_raw == check_raw:
            # No need to fix
            self.logger.debug(
                f"Capitalisation of segment '{check_raw}' already OK with "
                f"policy '{concrete_policy}', returning with memory {memory}"
            )
            return LintResult(memory=memory)
        else:
            # build description based on the policy in use
            consistency = "consistently " if cap_policy == "consistent" else ""

            if concrete_policy in ["upper", "lower", "pascal", "camel", "snake"]:
                policy = f"{concrete_policy} case."
            elif concrete_policy == "capitalise":
                policy = "capitalised."

            # Return the fixed segment
            self.logger.debug(
                f"INCONSISTENT Capitalisation of segment '{check_raw}', "
                f"fixing to '{fixed_raw}' and returning with memory {memory}"
            )
            return LintResult(
                anchor=segment,
                fixes=[self._get_fix(segment, fixed_raw)],
                memory=memory,
                description=f"{self._description_elem} must be {consistency}{policy}",
            )

    def _get_fix(self, segment: BaseSegment, fixed_raw: str) -> LintFix:
        """Given a segment found to have a fix, returns a LintFix for it.

        May be overridden by subclasses, which is useful when the parse tree
        structure varies from this simple base case.
        """
        return LintFix.replace(segment, [segment.edit(fixed_raw)])

    def _init_capitalisation_policy(self, context: RuleContext):
        """Called first time rule is evaluated to fetch & cache the policy."""
        cap_policy_name = next(
            k for k in self.config_keywords if k.endswith("capitalisation_policy")
        )
        self.cap_policy = getattr(self, cap_policy_name)
        valid_options = get_config_info()[cap_policy_name]["validation"] or []
        self.cap_policy_opts = [opt for opt in valid_options if opt != "consistent"]
        self.logger.debug(
            f"Selected '{cap_policy_name}': '{self.cap_policy}' from options "
            f"{self.cap_policy_opts}"
        )
        cap_policy = self.cap_policy
        cap_policy_opts = self.cap_policy_opts
        ignore_words_list = self.ignore_words_list
        ignore_templated_areas = context.config.get("ignore_templated_areas")
        return cap_policy, cap_policy_opts, ignore_words_list, ignore_templated_areas


_ORIG_CP01_EVAL_LEAF_EDITS = Rule_CP01._eval_rust_leaf_edits
