"""Tools for Azure DevOps Builds and Pipelines."""

import urllib.parse
from typing import Annotated, Optional

from mcp_devops.shared import (
    DEVOPS_API_VERSION,
    devops_api_get,
    devops_api_get_binary,
    devops_api_patch,
    devops_api_post,
    devops_api_url,
    mcp,
)


def _build_base() -> str:
    return f"{devops_api_url}/_apis/build"


def _pipelines_base() -> str:
    return f"{devops_api_url}/_apis/pipelines"


@mcp.tool(
    name="devops_build_definitions_list",
    description="List build (pipeline) definitions in the project.",
    annotations={"readOnlyHint": True},
)
def list_build_definitions(
    name: Annotated[Optional[str], "Optional definition name filter."] = None,
    path: Annotated[Optional[str], "Optional folder path filter."] = None,
    top: Annotated[Optional[int], "Maximum number of definitions to return."] = None,
) -> object:
    """Return build definitions, trimmed to the id/name/path."""
    params = []
    if name:
        params.append(f"name={urllib.parse.quote(name)}")
    if path:
        params.append(f"path={urllib.parse.quote(path)}")
    if top is not None:
        params.append(f"$top={top}")
    params.append(f"api-version={DEVOPS_API_VERSION}")
    url = f"{_build_base()}/definitions?{'&'.join(params)}"
    data = devops_api_get(url)
    definitions = [
        {
            "id": definition.get("id"),
            "name": definition.get("name"),
            "path": definition.get("path"),
            "queueStatus": definition.get("queueStatus"),
            "revision": definition.get("revision"),
        }
        for definition in data.get("value", [])
    ]
    return {"count": len(definitions), "definitions": definitions}


@mcp.tool(
    name="devops_build_queue",
    description="Queue (start) a build for a definition.",
    annotations={"readOnlyHint": False},
)
def queue_build(
    definition_id: Annotated[int, "Build definition ID to run."],
    source_branch: Annotated[
        Optional[str],
        "Source branch, e.g. refs/heads/main. Defaults to the definition default.",
    ] = None,
    parameters: Annotated[
        Optional[str], "Optional build parameters as a JSON object string."
    ] = None,
) -> object:
    """Queue a build using the builds endpoint."""
    payload: dict[str, object] = {"definition": {"id": definition_id}}
    if source_branch:
        payload["sourceBranch"] = source_branch
    if parameters:
        payload["parameters"] = parameters
    url = f"{_build_base()}/builds?api-version={DEVOPS_API_VERSION}"
    data = devops_api_post(url, payload)
    return {
        "id": data.get("id"),
        "buildNumber": data.get("buildNumber"),
        "status": data.get("status"),
        "result": data.get("result"),
        "definition": (data.get("definition") or {}).get("name"),
        "url": data.get("url"),
    }


@mcp.tool(
    name="devops_build_get",
    description="Get a build by ID, including its status and result.",
    annotations={"readOnlyHint": True},
)
def get_build(build_id: Annotated[int, "The build ID."]) -> object:
    """Fetch a single build."""
    url = f"{_build_base()}/builds/{build_id}?api-version={DEVOPS_API_VERSION}"
    data = devops_api_get(url)
    return {
        "id": data.get("id"),
        "buildNumber": data.get("buildNumber"),
        "status": data.get("status"),
        "result": data.get("result"),
        "definition": (data.get("definition") or {}).get("name"),
        "sourceBranch": data.get("sourceBranch"),
        "sourceVersion": data.get("sourceVersion"),
        "startTime": data.get("startTime"),
        "finishTime": data.get("finishTime"),
        "requestedFor": (data.get("requestedFor") or {}).get("displayName"),
        "url": data.get("url"),
    }


@mcp.tool(
    name="devops_build_list",
    description="List builds, optionally filtered by definition, branch, or status.",
    annotations={"readOnlyHint": True},
)
def list_builds(
    definitions: Annotated[
        Optional[list[int]], "Optional list of build definition IDs to filter by."
    ] = None,
    branch_name: Annotated[Optional[str], "Optional source branch filter."] = None,
    status_filter: Annotated[
        Optional[str], "Optional status filter, e.g. inProgress or completed."
    ] = None,
    top: Annotated[int, "Maximum number of builds to return."] = 20,
) -> object:
    """Return a list of builds."""
    if top <= 0:
        raise ValueError("top must be greater than 0.")
    params = [f"$top={top}"]
    if definitions:
        params.append(f"definitions={','.join(str(d) for d in definitions)}")
    if branch_name:
        params.append(f"branchName={urllib.parse.quote(branch_name)}")
    if status_filter:
        params.append(f"statusFilter={urllib.parse.quote(status_filter)}")
    params.append(f"api-version={DEVOPS_API_VERSION}")
    url = f"{_build_base()}/builds?{'&'.join(params)}"
    data = devops_api_get(url)
    builds = [
        {
            "id": build.get("id"),
            "buildNumber": build.get("buildNumber"),
            "status": build.get("status"),
            "result": build.get("result"),
            "definition": (build.get("definition") or {}).get("name"),
            "sourceBranch": build.get("sourceBranch"),
            "finishTime": build.get("finishTime"),
        }
        for build in data.get("value", [])
    ]
    return {"count": len(builds), "builds": builds}


@mcp.tool(
    name="devops_build_logs_list",
    description="List the logs available for a build.",
    annotations={"readOnlyHint": True},
)
def list_build_logs(build_id: Annotated[int, "The build ID."]) -> object:
    """Return the log entries (id and url) for a build."""
    url = f"{_build_base()}/builds/{build_id}/logs?api-version={DEVOPS_API_VERSION}"
    data = devops_api_get(url)
    logs = [
        {
            "id": log.get("id"),
            "type": log.get("type"),
            "lineCount": log.get("lineCount"),
        }
        for log in data.get("value", [])
    ]
    return {"count": len(logs), "logs": logs}


@mcp.tool(
    name="devops_build_log_get",
    description="Get the text of a single build log.",
    annotations={"readOnlyHint": True},
)
def get_build_log(
    build_id: Annotated[int, "The build ID."],
    log_id: Annotated[int, "The log ID from devops_build_logs_list."],
    max_chars: Annotated[
        int, "Maximum number of characters to return (output is truncated beyond this)."
    ] = 100000,
) -> object:
    """Download one build log and return its (bounded) text."""
    url = (
        f"{_build_base()}/builds/{build_id}/logs/{log_id}"
        f"?api-version={DEVOPS_API_VERSION}"
    )
    content = devops_api_get_binary(url).decode("utf-8", errors="replace")
    truncated = len(content) > max_chars
    return {
        "buildId": build_id,
        "logId": log_id,
        "truncated": truncated,
        "size_bytes": len(content),
        "content": content[:max_chars],
    }


@mcp.tool(
    name="devops_build_artifacts_list",
    description="List the artifacts produced by a build.",
    annotations={"readOnlyHint": True},
)
def list_build_artifacts(
    build_id: Annotated[int, "The build ID."],
    artifact_name: Annotated[
        Optional[str], "Optional artifact name to fetch a single artifact."
    ] = None,
) -> object:
    """Return build artifacts (name, type, download URL)."""
    params = []
    if artifact_name:
        params.append(f"artifactName={urllib.parse.quote(artifact_name)}")
    params.append(f"api-version={DEVOPS_API_VERSION}")
    url = f"{_build_base()}/builds/{build_id}/artifacts?{'&'.join(params)}"
    data = devops_api_get(url)
    items = (
        data.get("value", []) if isinstance(data, dict) and "value" in data else [data]
    )
    artifacts = [
        {
            "id": artifact.get("id"),
            "name": artifact.get("name"),
            "source": artifact.get("source"),
            "resource": (artifact.get("resource") or {}).get("downloadUrl"),
        }
        for artifact in items
        if artifact
    ]
    return {"count": len(artifacts), "artifacts": artifacts}


@mcp.tool(
    name="devops_build_cancel",
    description="Cancel an in-progress build.",
    annotations={"readOnlyHint": False},
)
def cancel_build(build_id: Annotated[int, "The build ID to cancel."]) -> object:
    """Request cancellation by setting the build status to 'cancelling'."""
    url = f"{_build_base()}/builds/{build_id}?api-version={DEVOPS_API_VERSION}"
    data = devops_api_patch(url, {"status": "cancelling"})
    return {
        "id": data.get("id"),
        "status": data.get("status"),
        "result": data.get("result"),
    }


@mcp.tool(
    name="devops_pipeline_runs_list",
    description="List runs (executions) of a YAML pipeline.",
    annotations={"readOnlyHint": True},
)
def list_pipeline_runs(
    pipeline_id: Annotated[int, "The pipeline ID."],
    top: Annotated[Optional[int], "Maximum number of runs to return."] = None,
) -> object:
    """Return pipeline runs."""
    params = []
    if top is not None:
        params.append(f"$top={top}")
    params.append(f"api-version={DEVOPS_API_VERSION}")
    url = f"{_pipelines_base()}/{pipeline_id}/runs?{'&'.join(params)}"
    data = devops_api_get(url)
    runs = [
        {
            "id": run.get("id"),
            "name": run.get("name"),
            "state": run.get("state"),
            "result": run.get("result"),
            "createdDate": run.get("createdDate"),
            "finishedDate": run.get("finishedDate"),
        }
        for run in data.get("value", [])
    ]
    return {"count": len(runs), "runs": runs}


@mcp.tool(
    name="devops_pipeline_run_get",
    description="Get details of a single YAML pipeline run.",
    annotations={"readOnlyHint": True},
)
def get_pipeline_run(
    pipeline_id: Annotated[int, "The pipeline ID."],
    run_id: Annotated[int, "The pipeline run ID."],
) -> object:
    """Return details of a pipeline run."""
    url = (
        f"{_pipelines_base()}/{pipeline_id}/runs/{run_id}"
        f"?api-version={DEVOPS_API_VERSION}"
    )
    data = devops_api_get(url)
    return {
        "id": data.get("id"),
        "name": data.get("name"),
        "state": data.get("state"),
        "result": data.get("result"),
        "createdDate": data.get("createdDate"),
        "finishedDate": data.get("finishedDate"),
        "pipeline": (data.get("pipeline") or {}).get("name"),
        "resources": data.get("resources"),
        "templateParameters": data.get("templateParameters"),
        "variables": data.get("variables"),
    }
