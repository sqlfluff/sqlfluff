"""Generate the expected parse tree for a Jinja templater test fixture."""

from pathlib import Path

import click
import yaml

from sqlfluff.cli.commands import quoted_presenter
from sqlfluff.core import Linter


class FixtureDumper(yaml.SafeDumper):
    """Use SQLFluff's usual quoting for newlines and other escaped text."""


FixtureDumper.add_representer(str, quoted_presenter)
# as_record() represents an empty group of child segments as None.
FixtureDumper.add_representer(type(None), lambda dumper, _: dumper.represent_list([]))


@click.command()
@click.argument(
    "sql_file", type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
@click.option("--include-whitespace", is_flag=True, help="Keep non-code segments.")
@click.option("--include-meta", is_flag=True, help="Keep non-code and meta segments.")
def generate_jinja_fixture_yml(
    sql_file: Path, include_whitespace: bool, include_meta: bool
) -> None:
    """Parse SQL_FILE with its fixture configuration and write the adjacent .yml."""
    if sql_file.suffix.lower() != ".sql":
        raise click.BadParameter("expected a .sql fixture", param_hint="SQL_FILE")

    parsed = next(Linter().parse_path(str(sql_file)), None)
    if parsed is None:
        raise click.ClickException(f"Skipped fixture: {sql_file}")
    for violation in parsed.violations:
        click.echo(str(violation), err=True)
    variant = parsed.root_variant()
    if variant is None or variant.violations():
        raise click.ClickException(f"Could not parse fixture: {sql_file}")

    record = parsed.tree.as_record(
        code_only=not (include_whitespace or include_meta),
        show_raw=True,
        include_meta=include_meta,
    )
    contents = yaml.dump(
        record,
        Dumper=FixtureDumper,
        sort_keys=False,
        allow_unicode=True,
        encoding="utf-8",
    )
    output = sql_file.with_suffix(".yml")
    with click.open_file(output, "wb", atomic=True) as stream:
        stream.write(contents)
    click.echo(output)


if __name__ == "__main__":
    generate_jinja_fixture_yml()
