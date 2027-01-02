"""Implementation of Rule RF04."""

from typing import Optional

import regex

from sqlfluff.core.rules import BaseRule, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.utils.identifers import identifiers_policy_applicable


class Rule_RF04(BaseRule):
    """Keywords should not be used as identifiers.

    RF04 treats a word as a keyword when it appears on the selected
    dialect's keyword lists. Unquoted identifiers are checked against
    that dialect's unreserved keywords. Quoted identifiers are checked
    against reserved, unreserved, and future reserved keywords, but only
    when ``quoted_identifiers_policy`` is not ``none``.

    A dialect should list a word as a keyword when the vendor documents
    it as one, including published grammar or source when the keyword
    list is incomplete, or when the dialect grammar needs the word as a
    keyword. Members of a local interchangeable set, such as the units
    in ``INTERVAL 1 DAY``, are not keywords unless the vendor lists
    them. Alternative spellings such as ``TABLE`` and ``TABLES``, or
    ``TEMP`` and ``TEMPORARY``, are still keywords.

    Although `unreserved` keywords `can` be used as identifiers,
    and `reserved words` can be used as quoted identifiers,
    best practice is to avoid where possible, to avoid any
    misunderstandings as to what the alias represents.

    .. note::
       Note that `reserved` keywords cannot be used as unquoted identifiers
       and will cause parsing errors and so are not covered by this rule.
       One-letter identifiers are also skipped, because some dialects treat
       short date parts such as ``d`` as keywords.

    **Anti-pattern**

    In this example, ``SUM`` (built-in function) is used as an alias.

    .. code-block:: sql

        SELECT
            sum.a
        FROM foo AS sum

    **Best practice**

    Avoid keywords as the name of an alias.

    .. code-block:: sql

        SELECT
            vee.a
        FROM foo AS vee

    """

    name = "references.keywords"
    aliases = ("L029",)
    groups = ("all", "references")
    crawl_behaviour = SegmentSeekerCrawler({"naked_identifier", "quoted_identifier"})
    config_keywords = [
        "unquoted_identifiers_policy",
        "quoted_identifiers_policy",
        "ignore_words",
        "ignore_words_regex",
    ]

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        """Keywords should not be used as identifiers."""
        # Config type hints
        self.ignore_words_regex: str

        # Skip 1 letter identifiers. These can be datepart keywords
        # (e.g. "d" for Snowflake) but most people expect to be able to use them.
        if len(context.segment.raw) == 1:
            return LintResult(memory=context.memory)

        # Get the ignore list configuration.
        ignore_words_list = self.ignore_words_list

        # Skip if in ignore list
        if ignore_words_list and context.segment.raw.lower() in ignore_words_list:
            return LintResult(memory=context.memory)

        # Skip if matches ignore regex
        if self.ignore_words_regex and regex.search(
            self.ignore_words_regex, context.segment.raw
        ):
            return LintResult(memory=context.memory)

        if (
            (
                context.segment.is_type("naked_identifier")
                and identifiers_policy_applicable(
                    self.unquoted_identifiers_policy,  # type: ignore
                    context.parent_stack,
                )
                and (
                    context.segment.raw.upper()
                    in context.dialect.sets("unreserved_keywords")
                )
            )
            or (
                context.segment.is_type("quoted_identifier")
                and identifiers_policy_applicable(
                    self.quoted_identifiers_policy,  # type: ignore
                    context.parent_stack,
                )
                and (
                    context.segment.raw.upper()[1:-1]
                    in context.dialect.sets("unreserved_keywords")
                    or context.segment.raw.upper()[1:-1]
                    in context.dialect.sets("reserved_keywords")
                    or context.segment.raw.upper()[1:-1]
                    in context.dialect.sets("future_reserved_keywords")
                )
            )
        ):
            return LintResult(anchor=context.segment)
        else:
            return None
