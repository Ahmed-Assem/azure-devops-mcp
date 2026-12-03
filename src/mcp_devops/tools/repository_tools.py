import difflib
import urllib.parse
from typing import Annotated, Optional

from fastmcp.exceptions import ToolError

from mcp_devops.shared import (
    DEVOPS_API_VERSION,
    devops_api_get,
    devops_api_post,
    devops_api_url,
    mcp,
)

_ZERO_OBJECT_ID = "0" * 40


def _validate_commit_sha(sha: str) -> None:
    """Raise ToolError early if sha is not a valid 40-char hex commit SHA."""
    if not (isinstance(sha, str) and len(sha) == 40 and all(c in "0123456789abcdefABCDEF" for c in sha)):
        raise ToolError(
            f"Invalid commit SHA: '{sha}'. Expected a 40-character hexadecimal string. "
            "Use devops_pull_request_get to obtain lastMergeSourceCommit / lastMergeTargetCommit."
        )


_VALID_VERSION_TYPES = {"commit", "branch", "tag"}


def _make_item_url(
    repository_id: str, path: str, version: str, version_type: str = "commit"
) -> str:
    version_type = version_type.lower()
    if version_type not in _VALID_VERSION_TYPES:
        raise ToolError(
            f"Invalid version_type '{version_type}'. Expected one of: {', '.join(sorted(_VALID_VERSION_TYPES))}."
        )
    if version_type == "commit":
        _validate_commit_sha(version)
    return (
        f"{devops_api_url}/_apis/git/repositories/{repository_id}/items"
        f"?path={urllib.parse.quote(path.lstrip('/'))}"
        f"&versionDescriptor.version={urllib.parse.quote(version)}"
        f"&versionDescriptor.versionType={version_type}"
        f"&includeContent=true&api-version={DEVOPS_API_VERSION}"
    )


def _extract_item_text_by_response(resp) -> str:
    if isinstance(resp, dict):
        return resp.get("content") or resp.get("value") or ""
    if isinstance(resp, str):
        return resp
    return ""


def _request_item_content(
    repository_id: str, path: str, version: str, version_type: str = "commit"
):
    url = _make_item_url(repository_id, path, version, version_type)
    return devops_api_get(url)


def _extract_item_text(
    repository_id: str, path: str, version: str, version_type: str = "commit"
) -> str:
    resp = _request_item_content(repository_id, path, version, version_type)
    return _extract_item_text_by_response(resp) or ""


def _repositories_base(repository_id: str) -> str:
    return f"{devops_api_url}/_apis/git/repositories/{urllib.parse.quote(repository_id, safe='')}"


def _resolve_branch_commit(repository_id: str, branch: str) -> str:
    """Resolve a branch name (short or refs/heads/) to its latest commit SHA."""
    name = branch if branch.startswith("refs/") else f"refs/heads/{branch}"
    url = (
        f"{_repositories_base(repository_id)}/refs"
        f"?filter={urllib.parse.quote(name)}&api-version={DEVOPS_API_VERSION}"
    )
    refs = devops_api_get(url).get("value", [])
    for ref in refs:
        if ref.get("name") == name and ref.get("objectId"):
            return ref["objectId"]
    raise ValueError(f"Branch '{branch}' was not found in repository '{repository_id}'.")


@mcp.tool(
    name="devops_repository_list",
    description="Get the list of repositories.",
    annotations={"readOnlyHint": True},
)
def get_repositories() -> object:
    """Retrieve DevOps repositories for the configured organization/project."""
    url = f"{devops_api_url}/_apis/git/repositories"
    return devops_api_get(url)


@mcp.tool(
    name="devops_repository_get",
    description="Retrieve repository details by repository name or ID.",
    annotations={"readOnlyHint": True},
)
def get_repository(
    repository_id: Annotated[str, "Repository name or ID."],
) -> object:
    """Fetch repository data by repository name or ID."""
    url = f"{devops_api_url}/_apis/git/repositories/{repository_id}"
    return devops_api_get(url)


@mcp.tool(
    name="devops_repository_commit_changes",
    description="Retrieve a list of files changed in the specified commit, including "
    "the type of change for each file (e.g., add, edit, remove).",
    annotations={"readOnlyHint": True},
)
def get_commit_changes(
    repository_id: Annotated[str, "Repository name or ID."],
    commit_id: Annotated[str, "Full 40-character commit SHA (hex string)."],
) -> object:
    """Return the list of changes in this commit."""
    _validate_commit_sha(commit_id)
    url = f"{devops_api_url}/_apis/git/repositories/{repository_id}/commits/{commit_id}/changes"
    return devops_api_get(url)


@mcp.tool(
    name="devops_repository_diffs_commits",
    description="Get the difference between the base and target commits.",
    annotations={"readOnlyHint": True},
)
def compare_commits(
    repository_id: Annotated[str, "Repository name or ID."],
    base_commit: Annotated[str, "Base commit SHA — full 40-character hex (e.g. lastMergeTargetCommit)."],
    target_commit: Annotated[str, "Target commit SHA — full 40-character hex (e.g. lastMergeSourceCommit)."],
) -> object:
    """Compute a diff between two commit SHAs and return the API response."""
    _validate_commit_sha(base_commit)
    _validate_commit_sha(target_commit)
    url = (
        f"{devops_api_url}/_apis/git/repositories/{repository_id}/diffs/commits?"
        f"baseVersion={base_commit}&baseVersionType=commit&targetVersion={target_commit}"
        f"&targetVersionType=commit"
    )
    data = devops_api_get(url)
    return {
        "changeCounts": data["changeCounts"],
        "changes": [
            {
                "path": item["item"].get("path", ""),
                "isFolder": item["item"].get("isFolder", False),
                "changeType": item.get("changeType", ""),
            }
            for item in data.get("changes", [])
        ],
    }


@mcp.tool(
    name="devops_repository_item_content",
    description=("Get raw file content for a repository path at a specific version."),
    annotations={"readOnlyHint": True},
)
def get_item_content(
    repository_id: Annotated[str, "Repository name or ID."],
    path: Annotated[str, "Path of the item, e.g. src/foo.cs"],
    version: Annotated[str, "Commit SHA, branch name, or tag to fetch the file from."],
    version_type: Annotated[
        str, "How to interpret version: 'commit' (default), 'branch', or 'tag'."
    ] = "commit",
) -> str:
    """Fetch raw file content for a repository path at a commit, branch, or tag.

    Use version_type='branch' (or 'tag') to read a file from a branch tip instead
    of a specific commit SHA.
    """
    data = _request_item_content(repository_id, path, version, version_type)
    return data.get("content", "")


@mcp.tool(
    name="devops_get_item_content_diff",
    description=(
        "Get textual diff between two versions of a file (changed hunks only). "
        "Lines are numbered; added lines are prefixed with '+', and removed with '-'. "
        "For full content of specific file, use item content tool with target version ."
    ),
    annotations={"readOnlyHint": True},
)
def get_item_content_diff(  # noqa: C901 - readability prioritized for difflib logic
    repository_id: Annotated[str, "Repository name or ID."],
    path: Annotated[str, "Path of the file to diff, e.g. src/foo.cs"],
    base_version: Annotated[str, "Base commit ID, e.g. lastMergeTargetCommit."],
    target_version: Annotated[str, "Target commit ID, e.g. lastMergeSourceCommit."],
) -> object:
    """Return a simple line-diff between two versions of a single file.

    Lines removed from the base are prefixed with '-', added lines with '+',
    and unchanged lines are returned without a prefix.
    """
    base_available = True
    target_available = True
    try:
        base_text = _extract_item_text(repository_id, path, base_version)
    except Exception:
        base_text = ""
        base_available = False

    try:
        target_text = _extract_item_text(repository_id, path, target_version)
    except Exception:
        target_text = ""
        target_available = False

    base_lines = base_text.splitlines()
    target_lines = target_text.splitlines()

    raw = list(difflib.ndiff(base_lines, target_lines))

    all_processed = []
    substantive_indices = set()
    empty_line_changes = 0
    target_line_num = 0
    for line in raw:
        if line.startswith("? "):
            continue
        prefix = line[:2]
        content = line[2:]
        formatted = None
        is_substantive = False

        if prefix == "- ":
            if content.strip() == "":
                empty_line_changes += 1
            else:
                formatted = f" :-{content}"
                is_substantive = True
        elif prefix == "+ ":
            target_line_num += 1
            if content.strip() == "":
                empty_line_changes += 1
            else:
                formatted = f"{target_line_num}:+{content}"
                is_substantive = True
        elif prefix == "  ":
            target_line_num += 1
            formatted = f"{target_line_num}: {content}"

        if formatted is not None:
            if is_substantive:
                substantive_indices.add(len(all_processed))
            all_processed.append(formatted)

    meaningful_changes = []
    if substantive_indices:
        included_indices = set()
        for idx in substantive_indices:
            for i in range(max(0, idx - 3), min(len(all_processed), idx + 4)):
                included_indices.add(i)

        for i in range(len(all_processed)):
            if i in included_indices:
                if i > 0 and (i - 1) not in included_indices:
                    meaningful_changes.append("...")
                meaningful_changes.append(all_processed[i])

        if all_processed and (len(all_processed) - 1) not in included_indices:
            meaningful_changes.append("...")

    if not base_available and target_available:
        change_type = "add"
    elif base_available and not target_available:
        change_type = "delete"
    else:
        if meaningful_changes:
            change_type = "edit"
        elif empty_line_changes > 0:
            change_type = "white spaces only"
        else:
            change_type = "unchanged"

    changes_text = "" if change_type == "white spaces only" else "\n".join(meaningful_changes)

    return {
        "path": path,
        "baseVersion": base_version,
        "targetVersion": target_version,
        "baseAvailable": base_available,
        "targetAvailable": target_available,
        "changeType": change_type,
        "changes": changes_text,
    }


@mcp.tool(
    name="devops_repository_branches_list",
    description="List the branches (refs/heads) of a repository.",
    annotations={"readOnlyHint": True},
)
def list_branches(
    repository_id: Annotated[str, "Repository name or ID."],
    filter_contains: Annotated[
        Optional[str], "Optional substring; only branches containing it are returned."
    ] = None,
    top: Annotated[Optional[int], "Maximum number of branches to return."] = None,
    continuation_token: Annotated[
        Optional[str], "Continuation token from a previous call for paging."
    ] = None,
) -> object:
    """List branches via the refs endpoint filtered to refs/heads."""
    params = [f"filter=heads/&api-version={DEVOPS_API_VERSION}"]
    if filter_contains:
        params.append(f"filterContains={urllib.parse.quote(filter_contains)}")
    if top is not None:
        params.append(f"$top={top}")
    if continuation_token:
        params.append(f"continuationToken={urllib.parse.quote(continuation_token)}")
    url = f"{_repositories_base(repository_id)}/refs?{'&'.join(params)}"
    data = devops_api_get(url)
    branches = [
        {
            "name": (ref.get("name") or "").replace("refs/heads/", "", 1),
            "objectId": ref.get("objectId"),
            "isLocked": (ref.get("isLocked") if "isLocked" in ref else None),
        }
        for ref in data.get("value", [])
    ]
    return {"count": len(branches), "branches": branches}


@mcp.tool(
    name="devops_repository_branch_get",
    description=(
        "Get details for a single branch: latest commit and ahead/behind stats "
        "relative to the default branch."
    ),
    annotations={"readOnlyHint": True},
)
def get_branch(
    repository_id: Annotated[str, "Repository name or ID."],
    branch: Annotated[str, "Branch name (short form or refs/heads/...)."],
) -> object:
    """Return statistics for a single branch."""
    commit_id = _resolve_branch_commit(repository_id, branch)
    name = branch if branch.startswith("refs/heads/") else f"refs/heads/{branch}"
    url = (
        f"{_repositories_base(repository_id)}/stats/branches"
        f"?name={urllib.parse.quote(name)}&api-version={DEVOPS_API_VERSION}"
    )
    stats = devops_api_get(url)
    return {
        "name": name,
        "commit": {"commitId": commit_id},
        "aheadCount": stats.get("aheadCount"),
        "behindCount": stats.get("behindCount"),
        "isBaseVersion": stats.get("isBaseVersion"),
    }


@mcp.tool(
    name="devops_repository_branch_create",
    description="Create a new branch from an existing branch or commit.",
    annotations={"readOnlyHint": False},
)
def create_branch(
    repository_id: Annotated[str, "Repository name or ID."],
    branch_name: Annotated[str, "Name for the new branch (short form, no refs/heads/)."],
    source_branch: Annotated[
        Optional[str], "Existing branch to branch from. Required if source_commit is omitted."
    ] = None,
    source_commit: Annotated[
        Optional[str], "Commit SHA to branch from. Overrides source_branch when both are set."
    ] = None,
) -> object:
    """Create a branch ref pointing at the source commit."""
    if not source_branch and not source_commit:
        raise ValueError("Provide source_branch or source_commit.")
    target_commit = source_commit or _resolve_branch_commit(repository_id, source_branch)
    if source_commit:
        _validate_commit_sha(source_commit)
    ref_name = branch_name if branch_name.startswith("refs/heads/") else f"refs/heads/{branch_name}"
    payload = [
        {
            "name": ref_name,
            "oldObjectId": _ZERO_OBJECT_ID,
            "newObjectId": target_commit,
        }
    ]
    url = f"{_repositories_base(repository_id)}/refs?api-version={DEVOPS_API_VERSION}"
    result = devops_api_post(url, payload)
    created = result.get("value", []) if isinstance(result, dict) else result
    return {
        "created": bool(created),
        "name": ref_name,
        "newObjectId": (created[0].get("newObjectId") if created else target_commit),
        "updateStatus": (created[0].get("updateStatus") if created else None),
    }


@mcp.tool(
    name="devops_repository_tree_get",
    description="List files and folders under a path in a repository.",
    annotations={"readOnlyHint": True},
)
def get_repository_tree(
    repository_id: Annotated[str, "Repository name or ID."],
    path: Annotated[str, "Root path to list, e.g. '/' or 'src'."] = "/",
    version: Annotated[
        Optional[str], "Optional commit SHA, branch, or tag to list at."
    ] = None,
    version_type: Annotated[
        str, "How to interpret version: 'commit', 'branch', or 'tag'."
    ] = "branch",
    recursive: Annotated[bool, "List all descendants instead of one level."] = True,
) -> object:
    """List repository items via the items endpoint."""
    params = [f"scopePath={urllib.parse.quote(path)}"]
    params.append(f"recursionLevel={'Full' if recursive else 'OneLevel'}")
    if version:
        vt = version_type.lower()
        if vt not in _VALID_VERSION_TYPES:
            raise ValueError(f"version_type must be one of: {', '.join(sorted(_VALID_VERSION_TYPES))}.")
        params.append(f"versionDescriptor.version={urllib.parse.quote(version)}")
        params.append(f"versionDescriptor.versionType={vt}")
    params.append(f"api-version={DEVOPS_API_VERSION}")
    url = f"{_repositories_base(repository_id)}/items?{'&'.join(params)}"
    data = devops_api_get(url)
    items = [
        {
            "path": item.get("path"),
            "isFolder": item.get("isFolder", False),
            "objectId": item.get("objectId"),
            "size": item.get("size"),
        }
        for item in data.get("value", [])
    ]
    return {"count": len(items), "items": items}


@mcp.tool(
    name="devops_repository_commit_history",
    description=(
        "List commits for a repository, optionally scoped to a branch and/or a file "
        "path (file history)."
    ),
    annotations={"readOnlyHint": True},
)
def list_commits(
    repository_id: Annotated[str, "Repository name or ID."],
    branch: Annotated[Optional[str], "Branch or commit to walk history from."] = None,
    path: Annotated[
        Optional[str], "Optional file/directory path to get its history."
    ] = None,
    author: Annotated[Optional[str], "Filter by author display name or email."] = None,
    top: Annotated[Optional[int], "Maximum number of commits to return."] = 25,
    skip: Annotated[int, "Number of commits to skip for paging."] = 0,
) -> object:
    """Return commits using the git commits endpoint with search criteria."""
    if top is not None and top <= 0:
        raise ValueError("top must be greater than 0 when provided.")
    params = [f"searchCriteria.$top={top}", f"searchCriteria.$skip={skip}"]
    if branch:
        params.append(f"searchCriteria.itemVersion.version={urllib.parse.quote(branch)}")
        params.append("searchCriteria.itemVersion.versionType=branch")
    if path:
        params.append(f"searchCriteria.itemPath={urllib.parse.quote(path)}")
    if author:
        params.append(f"searchCriteria.author={urllib.parse.quote(author)}")
    params.append(f"api-version={DEVOPS_API_VERSION}")
    url = f"{_repositories_base(repository_id)}/commits?{'&'.join(params)}"
    data = devops_api_get(url)
    commits = [
        {
            "commitId": commit.get("commitId"),
            "comment": commit.get("comment"),
            "author": _commit_person(commit.get("author")),
            "committer": _commit_person(commit.get("committer")),
        }
        for commit in data.get("value", [])
    ]
    return {"count": len(commits), "commits": commits}


def _commit_person(person: Optional[dict]) -> Optional[dict]:
    if not person:
        return None
    return {
        "name": person.get("name"),
        "email": person.get("email"),
        "date": person.get("date"),
    }


@mcp.tool(
    name="devops_repository_commit_get",
    description="Get details of a single commit.",
    annotations={"readOnlyHint": True},
)
def get_commit(
    repository_id: Annotated[str, "Repository name or ID."],
    commit_id: Annotated[str, "Full 40-character commit SHA."],
) -> object:
    """Fetch a single commit with up to 100 changed items."""
    _validate_commit_sha(commit_id)
    url = (
        f"{_repositories_base(repository_id)}/commits/{commit_id}"
        f"?changeCount=100&api-version={DEVOPS_API_VERSION}"
    )
    data = devops_api_get(url)
    return {
        "commitId": data.get("commitId"),
        "comment": data.get("comment"),
        "author": _commit_person(data.get("author")),
        "committer": _commit_person(data.get("committer")),
        "parents": [parent.get("commitId") for parent in data.get("parents", [])],
        "changes": [
            {
                "path": change.get("item", {}).get("path"),
                "changeType": change.get("changeType"),
            }
            for change in data.get("changes", [])
        ],
    }


@mcp.tool(
    name="devops_repository_compare_branches",
    description="Compare two branches (or a branch and a commit) and list changed paths.",
    annotations={"readOnlyHint": True},
)
def compare_branches(
    repository_id: Annotated[str, "Repository name or ID."],
    base: Annotated[str, "Base branch name or commit SHA."],
    target: Annotated[str, "Target branch name or commit SHA."],
    base_version_type: Annotated[str, "Base version type: 'branch' or 'commit'."] = "branch",
    target_version_type: Annotated[str, "Target version type: 'branch' or 'commit'."] = "branch",
) -> object:
    """Compare two versions via the diffs/commits endpoint."""
    for label, vtype in (("base_version_type", base_version_type), ("target_version_type", target_version_type)):
        if vtype.lower() not in {"branch", "commit", "tag"}:
            raise ValueError(
                f"{label} must be one of: branch, commit, tag."
            )
    if base_version_type.lower() == "commit":
        _validate_commit_sha(base)
    if target_version_type.lower() == "commit":
        _validate_commit_sha(target)
    url = (
        f"{_repositories_base(repository_id)}/diffs/commits"
        f"?baseVersion={urllib.parse.quote(base)}&baseVersionType={base_version_type.lower()}"
        f"&targetVersion={urllib.parse.quote(target)}&targetVersionType={target_version_type.lower()}"
        f"&api-version={DEVOPS_API_VERSION}"
    )
    data = devops_api_get(url)
    return {
        "changeCounts": data.get("changeCounts"),
        "changes": [
            {
                "path": item.get("item", {}).get("path", ""),
                "isFolder": item.get("item", {}).get("isFolder", False),
                "changeType": item.get("changeType", ""),
            }
            for item in data.get("changes", [])
        ],
    }
