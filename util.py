#!/usr/bin/env python

"""Utility strings for use during deployment.

NB: This is not part of the core sqlfluff code.
"""

# This contains various utility scripts

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import click
from fastcore.net import HTTP404NotFoundError, HTTPError
from ghapi.all import GhApi

RELEASE_MARKER = "<!--Start Of Releases (DO NOT DELETE THIS LINE)-->"
WHATS_CHANGED_HEADING = re.compile(r"^## What['’]s Changed[ \t]*\r?$", re.MULTILINE)
PR_BULLET = re.compile(r"^(\* .+) \(#([0-9]+)\)(?: (.*))?$")
GITHUB_LOGIN = r"[a-zA-Z0-9-]+"


def _format_release_changes(
    changes: str, repository_url: str
) -> tuple[str, dict[str, tuple[str, str]], set[str]]:
    """Link PRs and collect the oldest PR credit for each GitHub login."""
    formatted_lines = []
    first_contributions: dict[str, tuple[str, str]] = {}
    pr_authors = set()
    # Release Drafter lists the newest merged changes first.
    for line in reversed(changes.splitlines()):
        pr = PR_BULLET.fullmatch(line)
        if pr is None:
            formatted_lines.append(line)
            continue

        title, number, credits = pr.groups()
        authors = credits.split(", ") if credits else []
        for index, author in enumerate(authors):
            mention = re.fullmatch(rf"@({GITHUB_LOGIN})", author)
            if mention:
                login = mention[1]
                authors[index] = f"[@{login}](https://github.com/{login})"
            else:
                # GitHub App links and plain display names can appear here too.
                linked = re.fullmatch(
                    rf"\[@({GITHUB_LOGIN})\]\(https://github\.com/\1/?\)",
                    author,
                    re.IGNORECASE,
                )
                if linked is None:
                    continue
                login = linked[1]

            key = login.lower()
            first_contributions.setdefault(key, (login, number))
            # The first author in Release Drafter's list is the PR author.
            if index == 0:
                pr_authors.add(key)

        formatted_pr = f"{title} [#{number}]({repository_url}/pull/{number})"
        formatted_lines.append(f"{formatted_pr} {', '.join(authors)}".rstrip())

    return "\n".join(reversed(formatted_lines)), first_contributions, pr_authors


def _is_new_coauthor(api: GhApi, repo: str, login: str, number: str) -> bool:
    """Check a new co-author mention against GitHub accounts and PR history."""
    try:
        account = api.users.get_by_username(login)
    except HTTP404NotFoundError:
        return False
    if account["type"] != "User":
        return False

    merged_at = api.pulls.get(int(number))["merged_at"]
    earlier_prs = api.search.issues_and_pull_requests(
        q=f"repo:{repo} is:pr is:merged author:{login} merged:<{merged_at}",
        per_page=1,
    )
    if earlier_prs["incomplete_results"] and not earlier_prs["total_count"]:
        raise click.ClickException(
            f"GitHub returned incomplete PR history for @{login}."
        )
    return earlier_prs["total_count"] == 0


def _update_changelog(
    changelog: str, draft_body: str, version: str, repo: str, api: GhApi
) -> str:
    """Insert the draft or refresh its generated sections below Highlights."""
    intro, marker, history = changelog.partition(RELEASE_MARKER)
    if not marker:
        raise click.UsageError("Release marker is missing from CHANGELOG.md.")

    draft_body = draft_body.replace("\r\n", "\n")
    draft_heading = WHATS_CHANGED_HEADING.search(draft_body)
    changes_start = draft_heading.start() if draft_heading else 0
    highlights = draft_body[:changes_start]
    history = history.lstrip("\n")
    if history.startswith(f"## [{version}]"):
        click.echo(f"...found existing entry for {version}")
        entry, next_heading, remaining = history.partition("\n## [")
        history = (next_heading + remaining).lstrip("\n")
        existing_body = entry.partition("\n")[2]
        existing_heading = WHATS_CHANGED_HEADING.search(existing_body)
        highlights = (
            existing_body[: existing_heading.start()]
            if existing_heading
            else existing_body
        )
    else:
        click.echo(f"...creating new entry for {version}")

    repository_url = f"https://github.com/{repo}"
    changes, first_contributions, pr_authors = _format_release_changes(
        draft_body[changes_start:], repository_url
    )
    previous_logins = {
        login.lower()
        for login in re.findall(
            rf"(?<![\w@])@({GITHUB_LOGIN})(?![\w-]|\[bot\])", history
        )
    }
    contributor_lines = []
    for key, (login, number) in first_contributions.items():
        if key in previous_logins:
            continue
        if key not in pr_authors and not _is_new_coauthor(api, repo, login, number):
            continue
        contributor_lines.append(
            f"* [@{login}](https://github.com/{login}) made their first contribution "
            f"in [#{number}]({repository_url}/pull/{number})"
        )

    heading = f"## [{version}] - {time.strftime('%Y-%m-%d')}"
    sections = [
        heading,
        highlights.strip("\r\n"),
        changes.rstrip(),
        "## New Contributors",
        "\n".join(contributor_lines),
    ]
    entry = "\n\n".join(filter(None, sections))
    return f"{intro}{marker}\n\n{entry}\n\n{history}"


@click.group()
def cli():
    """Launch the utility cli."""
    pass


@cli.command()
@click.option("--path", default=".test-reports")
def clean_tests(path):
    """Clear up the tests directory.

    NB: Using scripts allows platform independence
    Makes a new one afterward
    """
    try:
        shutil.rmtree(path)
        click.echo(f"Removed {path!r}...")
    # OSError is for python 27
    # in py36 its FileNotFoundError (but that inherits from IOError, which exists in
    # py27)
    except OSError:
        click.echo(f"Directory {path!r} does not exist. Skipping...")

    os.mkdir(path)
    click.echo(f"Created {path!r}")


def convert_pep440_to_semver(version: str) -> str:
    """Convert Python PEP 440 version to Rust SemVer format.

    Maturin automatically converts SemVer back to PEP 440 for Python packages.
    See: https://www.maturin.rs/metadata.html

    Examples:
        4.0.0a1 -> 4.0.0-alpha.1
        4.0.0b2 -> 4.0.0-beta.2
        4.0.0rc3 -> 4.0.0-rc.3
        4.0.0 -> 4.0.0 (stable versions unchanged)
    """
    # Match PEP 440 pre-release versions: X.Y.Z{a|b|rc}N
    pep440_pattern = r"^(\d+\.\d+\.\d+)(a|b|rc)(\d+)$"
    match = re.match(pep440_pattern, version)

    if not match:
        # Not a pre-release or doesn't match pattern, return as-is
        return version

    base_version, pre_type, pre_num = match.groups()

    # Map PEP 440 pre-release identifiers to SemVer
    pre_type_map = {"a": "alpha", "b": "beta", "rc": "rc"}

    semver_pre_type = pre_type_map.get(pre_type, pre_type)
    return f"{base_version}-{semver_pre_type}.{pre_num}"


def check_cargo_installed():
    """Check if cargo is installed and available.

    Returns:
        bool: True if cargo is installed, False otherwise.
    """
    try:
        result = subprocess.run(
            ["cargo", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode == 0
    except FileNotFoundError:
        return False


@cli.command()
@click.argument("new_version_num")
def release(new_version_num):
    """Change version number in the cfg files.

    NOTE: For fine grained personal access tokens, this requires
    _write_ access to the "contents" scope. For dome reason, if you
    only grant the _read_ access, you can't see any *draft* PRs
    which are necessary for this script to run.
    """
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    api = GhApi(
        owner=owner,
        repo="sqlfluff",
        token=os.environ["GITHUB_TOKEN"],
        sync=True,
    )
    try:
        releases = api.repos.list_releases(per_page=100)
    except HTTPError as err:
        raise click.UsageError(
            "HTTP Error from GitHub API. Check your credentials.\n"
            "(i.e. GITHUB_REPOSITORY_OWNER & GITHUB_TOKEN)\n"
            f"{err}"
        )

    latest_draft_release = None
    for rel in releases:
        if rel["draft"]:
            latest_draft_release = rel
            break

    if not latest_draft_release:
        raise click.UsageError(
            "No draft release found on GitHub.\n"
            "This could be because the GitHub action which generates it is broken, "
            "but is more likely due to using an API token which only has read-only "
            "access to the `sqlfluff/sqlfluff` repository. This script requires an "
            "API token with `read and write` access to the `contents` scope in "
            "order to be able to view draft releases."
        )

    # Pre-releases are identifiable because they contain letters.
    # https://peps.python.org/pep-0440/
    is_pre_release = any(char.isalpha() for char in new_version_num)
    click.echo(
        f"Preparing for release {new_version_num}. (Pre-release: {is_pre_release})"
    )

    click.echo("Updating CHANGELOG.md...")
    changelog = Path("CHANGELOG.md")
    try:
        updated_changelog = _update_changelog(
            changelog.read_text(encoding="utf-8"),
            latest_draft_release["body"],
            new_version_num,
            f"{owner}/sqlfluff",
            api,
        )
    except HTTPError as err:
        raise click.ClickException(
            f"Could not check contributor history.\n{err}"
        ) from err
    changelog.write_text(updated_changelog, encoding="utf-8", newline="\n")

    for filename in [
        "plugins/sqlfluff-templater-dbt/pyproject.toml",
        "plugins/sqlfluff-templater-dbt2/pyproject.toml",
        "plugins/sqlfluff-templater-sqlmesh/pyproject.toml",
    ]:
        click.echo(f"Updating {filename}")
        # NOTE: Toml files are always encoded in UTF-8.
        input_file = open(filename, "r", encoding="utf-8").readlines()
        # Regardless of platform, write newlines as \n
        write_file = open(filename, "w", encoding="utf-8", newline="\n")
        for line in input_file:
            if line.startswith("version"):
                line = f'version = "{new_version_num}"\n'
            elif line.startswith('    "sqlfluff=='):
                line = f'    "sqlfluff=={new_version_num}",\n'
            write_file.write(line)
        write_file.close()

    click.echo("Updating sqlfluffrs/Cargo.toml")
    filename = "sqlfluffrs/Cargo.toml"
    # Convert Python PEP 440 version to Rust SemVer format
    # Maturin will automatically convert this back to PEP 440 for the Python package
    rust_version = convert_pep440_to_semver(new_version_num)
    click.echo(f"  Converting version: {new_version_num} -> {rust_version} (SemVer)")
    # NOTE: Toml files are always encoded in UTF-8.
    input_file = open(filename, "r", encoding="utf-8").readlines()
    # Regardless of platform, write newlines as \n
    write_file = open(filename, "w", encoding="utf-8", newline="\n")
    for line in input_file:
        if line.startswith("version"):
            line = f'version = "{rust_version}"\n'
        write_file.write(line)
    write_file.close()

    # Update Cargo.lock via `cargo update --workspace`
    # Note: `cargo check` does NOT update workspace member versions in Cargo.lock,
    # only `cargo update --workspace` properly updates all workspace crate versions.
    if check_cargo_installed():
        click.echo("Running cargo update --workspace to update Cargo.lock...")
        result = subprocess.run(
            ["cargo", "update", "--workspace"],
            cwd="sqlfluffrs",
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            click.echo("✓ Rust Cargo.lock updated")
        else:
            click.echo("✗ Rust cargo update failed:")
            if result.stdout:
                click.echo(result.stdout)
            if result.stderr:
                click.echo(result.stderr)
    else:
        click.echo("Error: cargo not installed, unable to update Cargo.lock")

    keys = ["version"]
    if not is_pre_release:
        # Only update stable_version if it's not a pre-release.
        keys.append("stable_version")

    click.echo("Updating pyproject.toml")
    for filename in ["pyproject.toml"]:
        input_file = open(filename, "r", encoding="utf-8").readlines()
        # Regardless of platform, write newlines as \n
        write_file = open(filename, "w", encoding="utf-8", newline="\n")
        for line in input_file:
            for key in keys:
                if line.startswith(key):
                    # For pyproject.toml we quote the version identifier.
                    line = f'{key} = "{new_version_num}"\n'
                    break
            # Update sqlfluffrs dependency version
            if line.startswith('rs = ["sqlfluffrs'):
                line = f'rs = ["sqlfluffrs=={new_version_num}"]\n'
            write_file.write(line)
        write_file.close()

    click.echo("DONE")


if __name__ == "__main__":
    cli()
