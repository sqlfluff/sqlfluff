"""The Rust reflow sequence matches Python's `ReflowSequence.from_root`.

Runs over the layout rule cases, which bring user layout config and
templated SQL.
"""

import copy
import os

import pytest

from sqlfluff.core import Linter
from sqlfluff.core.config import FluffConfig
from sqlfluff.utils.reflow.config import ReflowConfig
from sqlfluff.utils.reflow.elements import ReflowBlock
from sqlfluff.utils.reflow.sequence import ReflowSequence
from sqlfluff.utils.testing.rules import _setup_config, load_test_cases

try:
    import sqlfluffrs
    from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER
except ImportError:  # pragma: no cover
    _HAS_RUST_PARSER = False

_IDS, _CASES = load_test_cases("test/fixtures/rules/std_rule_cases/LT*.yml")


def _is_rust_tox_environment():
    tox_env = os.environ.get("TOX_ENV_NAME", "")
    return tox_env == "rust" or tox_env.endswith("-rust")


def _py_sequence(tree, config):
    seq = ReflowSequence.from_root(tree, config=config)
    leaf_idx = {id(s): i for i, s in enumerate(tree.raw_segments)}
    out = []
    for e in seq.elements:
        if not isinstance(e, ReflowBlock):
            stats = e.get_indent_impulse()
            out.append(
                {
                    "block": False,
                    "segments": [leaf_idx[id(s)] for s in e.segments],
                    "impulse": stats.impulse,
                    "trough": stats.trough,
                    "implicit_indents": list(stats.implicit_indents),
                }
            )
            continue
        di = e.depth_info
        stack_idx = {h: i for i, h in enumerate(di.stack_hashes)}

        def by_stack(configs):
            return [(stack_idx[h], v) for h, v in configs.items()]

        out.append(
            {
                "block": True,
                "segment": leaf_idx[id(e.segments[0])],
                "spacing_before": e.spacing_before,
                "spacing_after": e.spacing_after,
                "line_position": e.line_position,
                "keyword_line_position": e.keyword_line_position,
                "keyword_line_position_exclusions": list(
                    e.keyword_line_position_exclusions or []
                ),
                "stack_depth": di.stack_depth,
                "stack_positions": [
                    (p.idx, p.len, p.type)
                    for p in (di.stack_positions[h] for h in di.stack_hashes)
                ],
                "stack_class_types": [set(c) for c in di.stack_class_types],
                "stack_spacing_configs": by_stack(e.stack_spacing_configs),
                "line_position_configs": by_stack(e.line_position_configs),
                "keyword_line_position_configs": by_stack(
                    e.keyword_line_position_configs
                ),
                "keyword_line_position_exclusions_configs": by_stack(
                    e.keyword_line_position_exclusions_configs
                ),
            }
        )
    return out


def _rs_sequence(tree, config):
    rust_config = ReflowConfig.from_fluff_config(config).get_rust_config()
    out = sqlfluffrs.reflow_sequence(tree._rs_tree, rust_config)
    for e in out:
        if e["block"]:
            e["stack_class_types"] = [set(c) for c in e["stack_class_types"]]
    return out


@pytest.mark.parametrize("test_case", _CASES, ids=_IDS)
def test__reflow_sequence_rust_matches_python(test_case):
    """Every element of the Rust sequence equals Python's, field by field."""
    if not _HAS_RUST_PARSER:
        if _is_rust_tox_environment():
            pytest.fail("sqlfluffrs is not installed in a Rust tox environment")
        pytest.skip("Rust parser not available")
    configs = copy.deepcopy(test_case.configs or {})
    configs.setdefault("core", {}).update(use_rust_parser=True, use_rust_rules=True)
    config = _setup_config(test_case.rule, configs)
    checked = 0
    for sql in (test_case.pass_str, test_case.fail_str):
        if sql is None:
            continue
        tree = Linter(config=config).parse_string(sql).tree
        if tree is None:
            continue
        if getattr(tree, "_rs_tree", None) is None:
            if _is_rust_tox_environment() and any(
                seg.is_code for seg in tree.raw_segments
            ):
                pytest.fail("arena missing for a successfully parsed code tree")
            continue
        assert _rs_sequence(tree, config) == _py_sequence(tree, config)
        checked += 1
    if not checked:
        pytest.skip("no arena for this case")


def test__reflow_sequence_rust_handles_list_valued_exclusions():
    """Rust reflow preserves list-valued keyword-position exclusions."""
    if not _HAS_RUST_PARSER:
        if _is_rust_tox_environment():
            pytest.fail("sqlfluffrs is not installed in a Rust tox environment")
        pytest.skip("Rust parser not available")

    config = FluffConfig(
        overrides={"dialect": "ansi"},
        configs={
            "core": {"use_rust_parser": True, "use_rust_rules": True},
            "layout": {
                "type": {
                    "from_clause": {
                        "keyword_line_position": "alone",
                        "keyword_line_position_exclusions": ["where_clause"],
                    },
                    "where_clause": {"keyword_line_position": "leading"},
                }
            },
        },
    )
    tree = Linter(config=config).parse_string("SELECT a FROM t WHERE b = 1\n").tree

    assert tree is not None
    assert tree._rs_tree is not None
    assert _rs_sequence(tree, config) == _py_sequence(tree, config)
