"""Checks that a fix keeps what the SQL says, for testing rules.

A rule's fix should change how SQL is written, not what it does. These
checks compare the SQL before and after a fix and say what the fix broke,
without needing a database:

- The fixed SQL still parses, without unparsable sections.
- It has the same number of statements, so no statement was lost, merged
  or commented out.
- It has the same comments.
- Every string in it was in the SQL before, so none were changed, though
  a fix may remove some, for example with a duplicated expression.
- A layout rule changed only whitespace, newlines and where comments are.
- A capitalisation rule changed only the case of words that aren't quoted,
  and underscores if it uses the ``snake`` policy.
"""

import re
from collections import Counter
from collections.abc import Collection
from typing import Optional

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser import BaseSegment

# A string literal: an optional prefix (like E, N, r or U&), its quotes and
# what's between them.
_STRING = re.compile(r"^([^'\"$]*)('|\"|\$[^$]*\$)(.*)\2$", re.DOTALL)
# The same, with three quotes, as BigQuery allows.
_TRIPLE_QUOTED_STRING = re.compile(r"^([^'\"]*)('''|\"\"\")(.*)\2$", re.DOTALL)
_ESCAPE = re.compile(r"\\(.)", re.DOTALL)


def _parse(sql: str, config: FluffConfig) -> Optional[BaseSegment]:
    """The parse tree of some SQL, or None if any of it doesn't parse."""
    parsed = Linter(config=config).parse_string(sql)
    # Unparsable sections are among the violations.
    if parsed.violations:
        return None
    return parsed.tree


def _statements(tree: BaseSegment) -> int:
    return sum(1 for _ in tree.recursive_crawl("statement", recurse_into=False))


def _comments(tree: BaseSegment) -> Counter[str]:
    # A layout fix may change what follows a comment on its line.
    return Counter(seg.raw.rstrip() for seg in tree.raw_segments if seg.is_comment)


def _string_value(raw: str, triple_quoted: bool, escapes: bool = True) -> str:
    """The value of a string literal, whichever quotes it's written with.

    ``escapes`` says whether a backslash can escape a quote in it. It can in
    some dialects, but not in others, like PostgreSQL's ``'...'``.
    """
    match = (triple_quoted and _TRIPLE_QUOTED_STRING.match(raw)) or _STRING.match(raw)
    if not match:
        return raw
    prefix, quote, body = match.groups()
    if len(quote) == 1:
        body = body.replace(quote * 2, quote)
    # A backslash stays as it is in raw strings, like BigQuery's r'...'.
    if escapes and not quote.startswith("$") and "r" not in prefix.lower():
        # Read escapes from left to right, so that an escaped backslash
        # before a quote isn't taken as escaping the quote.
        body = _ESCAPE.sub(
            lambda escape: escape[1] if escape[1] in "'\"" else escape[0], body
        )
    return f"{prefix.lower()}:{body}"


def _strings(tree: BaseSegment, config: FluffConfig) -> Counter[str]:
    # The lexer matchers which allow strings in three quotes. In other
    # dialects, '''a''' is 'a' in doubled quotes.
    triple_quoted = set()
    # The lexer matchers whose strings have backslash escapes, which their
    # patterns match as a backslash, written in a pattern as two.
    escapes = set()
    for matcher in config.get("dialect_obj").get_lexer_matchers():
        template = str(getattr(matcher, "template", ""))
        # The quotes may be escaped in the pattern.
        pattern = template.replace("\\", "")
        if "'''" in pattern or '"""' in pattern:
            triple_quoted.add(matcher.name)
        if "\\\\" in template:
            escapes.add(matcher.name)
    return Counter(
        _string_value(
            seg.raw,
            not triple_quoted.isdisjoint(seg.instance_types),
            not escapes.isdisjoint(seg.instance_types),
        )
        for seg in tree.raw_segments
        if _is_string(seg)
    )


def _is_string(seg: BaseSegment) -> bool:
    """Whether a segment is a string, like a literal or a function's body.

    Not all strings are ``quoted_literal`` segments, e.g. the date in
    ``DATE '2020-01-01'`` in some dialects, or ``$$...$$`` bodies, so this
    also counts code in quotes which isn't an identifier.
    """
    if seg.is_type("quoted_literal"):
        return True
    if not seg.is_code or seg.is_type("quoted_identifier", "naked_identifier"):
        return False
    return bool(_STRING.match(seg.raw))


def _code(tree: BaseSegment) -> list[BaseSegment]:
    return [seg for seg in tree.raw_segments if seg.is_code]


def _without_case(seg: BaseSegment, snake: bool) -> str:
    if seg.is_type("quoted_identifier") or _is_string(seg):
        return seg.raw
    # The snake policy adds underscores, e.g. ``MyCol`` to ``my_col``.
    return seg.raw.lower().replace("_", "") if snake else seg.raw.lower()


def _describe(changes: Counter[str]) -> str:
    return ", ".join(repr(item) for item in sorted(changes.elements()))


def check_fix(
    before: str,
    after: str,
    config: FluffConfig,
    rule_groups: Collection[str] = (),
    before_tree: Optional[BaseSegment] = None,
    snake: bool = False,
) -> list[str]:
    """Say what a fix from ``before`` to ``after`` broke.

    Args:
        before (:obj:`str`): The SQL before the fix.
        after (:obj:`str`): The SQL after the fix.
        config (:obj:`FluffConfig`): The config to parse them with.
        rule_groups (:obj:`Collection` of :obj:`str`): The groups that all
            the rules that made the fix belong to. If they're all ``layout``
            rules, or all ``capitalisation`` rules, the fix is checked to
            have changed only what those rules should.
        before_tree (:obj:`BaseSegment`, optional): The parse tree of
            ``before``, if you have it, to save parsing it again.
        snake (:obj:`bool`): Whether a capitalisation rule uses the
            ``snake`` policy, so it may also change underscores.

    Returns:
        :obj:`list` of :obj:`str`: What the fix broke, if anything.
    """
    if before == after:
        return []
    old = before_tree or _parse(before, config)
    if old is None:
        # There's nothing to compare with.
        return []
    new = _parse(after, config)
    if new is None:
        return ["The fixed SQL doesn't parse."]

    problems = []
    if _statements(old) != _statements(new):
        problems.append(
            f"The fix changed the number of statements from {_statements(old)} "
            f"to {_statements(new)}."
        )
    old_comments, new_comments = _comments(old), _comments(new)
    if old_comments != new_comments:
        lost, added = old_comments - new_comments, new_comments - old_comments
        problems.append(
            "The fix changed the comments: "
            + "; ".join(
                f"{what} {_describe(comments)}"
                for what, comments in (("removed", lost), ("added", added))
                if comments
            )
            + "."
        )
    changed_strings = _strings(new, config) - _strings(old, config)
    if changed_strings:
        problems.append(
            f"The fix changed or added strings: {_describe(changed_strings)}."
        )
    if "layout" in rule_groups:
        if [seg.raw for seg in _code(old)] != [seg.raw for seg in _code(new)]:
            problems.append(
                "A layout rule changed the code, not just its whitespace, "
                "newlines and comments."
            )
    elif "capitalisation" in rule_groups:
        # Not just the code: the whitespace and newlines mustn't change either.
        if [_without_case(seg, snake) for seg in old.raw_segments] != [
            _without_case(seg, snake) for seg in new.raw_segments
        ]:
            problems.append(
                "A capitalisation rule changed more than the case of words."
            )
    return problems
