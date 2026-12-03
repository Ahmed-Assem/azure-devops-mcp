"""Tools for Azure DevOps test runs, results, and attachments.

Uses the classic Test service (``_apis/test``, API 7.1) that is available on
Azure DevOps Server, rather than the cloud-only Test Results host.
"""

import base64
import mimetypes
import os
import urllib.parse
from typing import Annotated, Optional

from mcp_devops.shared import (
    DEVOPS_API_VERSION,
    devops_api_get,
    devops_api_get_binary,
    devops_api_get_binary_stream,
    devops_api_url,
    mcp,
)


def _test_base() -> str:
    return f"{devops_api_url}/_apis/test"


@mcp.tool(
    name="devops_test_runs_list",
    description="List test runs, optionally filtered by build or plan.",
    annotations={"readOnlyHint": True},
)
def list_test_runs(
    build_uri: Annotated[
        Optional[str], "Optional build URI (vstfs:///Build/Build/{id}) to filter by."
    ] = None,
    plan_id: Annotated[Optional[int], "Optional test plan ID to filter by."] = None,
    automated: Annotated[
        Optional[bool], "Optional filter for automated (true) or manual (false) runs."
    ] = None,
    top: Annotated[Optional[int], "Maximum number of runs to return."] = None,
    skip: Annotated[Optional[int], "Number of runs to skip for paging."] = None,
) -> object:
    """Return a list of test runs."""
    params = []
    if build_uri:
        params.append(f"buildUri={urllib.parse.quote(build_uri)}")
    if plan_id is not None:
        params.append(f"planId={plan_id}")
    if automated is not None:
        params.append(f"automated={'true' if automated else 'false'}")
    if top is not None:
        params.append(f"$top={top}")
    if skip is not None:
        params.append(f"$skip={skip}")
    params.append(f"api-version={DEVOPS_API_VERSION}")
    url = f"{_test_base()}/runs?{'&'.join(params)}"
    data = devops_api_get(url)
    runs = [
        {
            "id": run.get("id"),
            "name": run.get("name"),
            "state": run.get("state"),
            "totalTests": run.get("totalTests"),
            "passedTests": run.get("passedTests"),
            "failedTests": run.get("failedTests"),
            "startedDate": run.get("startedDate"),
            "completedDate": run.get("completedDate"),
            "build": (run.get("build") or {}).get("id"),
        }
        for run in data.get("value", [])
    ]
    return {"count": len(runs), "runs": runs}


@mcp.tool(
    name="devops_test_run_get",
    description="Get a test run by ID, including run statistics.",
    annotations={"readOnlyHint": True},
)
def get_test_run(
    run_id: Annotated[int, "The test run ID."],
    include_statistics: Annotated[
        bool, "Include aggregated outcome statistics for the run."
    ] = True,
) -> object:
    """Fetch a test run and (optionally) its statistics."""
    url = f"{_test_base()}/runs/{run_id}?includeDetails=true&api-version={DEVOPS_API_VERSION}"
    data = devops_api_get(url)
    result = {
        "id": data.get("id"),
        "name": data.get("name"),
        "state": data.get("state"),
        "totalTests": data.get("totalTests"),
        "passedTests": data.get("passedTests"),
        "failedTests": data.get("failedTests"),
        "incompleteTests": data.get("incompleteTests"),
        "startedDate": data.get("startedDate"),
        "completedDate": data.get("completedDate"),
        "build": (data.get("build") or {}).get("id"),
        "release": (data.get("release") or {}).get("id"),
        "owner": (data.get("owner") or {}).get("displayName"),
    }
    if include_statistics:
        stats_url = (
            f"{_test_base()}/runs/{run_id}/Statistics?api-version={DEVOPS_API_VERSION}"
        )
        result["statistics"] = devops_api_get(stats_url)
    return result


@mcp.tool(
    name="devops_test_results_list",
    description=(
        "List test results for a run. Set failed_only=True or pass outcomes to "
        "retrieve only failed/aborted results."
    ),
    annotations={"readOnlyHint": True},
)
def list_test_results(
    run_id: Annotated[int, "The test run ID."],
    outcomes: Annotated[
        Optional[str],
        "Comma-separated outcomes to filter by, e.g. 'Failed' or 'Failed,Aborted'.",
    ] = None,
    failed_only: Annotated[
        bool, "Convenience flag equivalent to outcomes='Failed'."
    ] = False,
    top: Annotated[Optional[int], "Maximum number of results to return."] = None,
) -> object:
    """Return test results for a run, optionally filtered by outcome."""
    effective_outcomes = "Failed" if failed_only and not outcomes else outcomes
    params = []
    if effective_outcomes:
        params.append(f"outcomes={urllib.parse.quote(effective_outcomes)}")
    if top is not None:
        params.append(f"$top={top}")
    params.append(f"api-version={DEVOPS_API_VERSION}")
    url = f"{_test_base()}/Runs/{run_id}/Results?{'&'.join(params)}"
    data = devops_api_get(url)
    results = [
        {
            "id": result.get("id"),
            "testCaseTitle": result.get("testCaseTitle"),
            "outcome": result.get("outcome"),
            "automatedTestName": result.get("automatedTestName"),
            "durationInMs": result.get("durationInMs"),
            "errorMessage": result.get("errorMessage"),
            "stackTrace": result.get("stackTrace"),
            "completedDate": result.get("completedDate"),
        }
        for result in data.get("value", [])
    ]
    return {"count": len(results), "outcomes": effective_outcomes, "results": results}


@mcp.tool(
    name="devops_test_attachments_list",
    description=(
        "List attachments for a test run, or for a specific test result when "
        "result_id is provided."
    ),
    annotations={"readOnlyHint": True},
)
def list_test_attachments(
    run_id: Annotated[int, "The test run ID."],
    result_id: Annotated[
        Optional[int], "Optional test result ID to list result attachments instead."
    ] = None,
) -> object:
    """List run- or result-level attachment references."""
    if result_id is not None:
        url = (
            f"{_test_base()}/Runs/{run_id}/Results/{result_id}/attachments"
            f"?api-version={DEVOPS_API_VERSION}"
        )
    else:
        url = (
            f"{_test_base()}/Runs/{run_id}/attachments?api-version={DEVOPS_API_VERSION}"
        )
    data = devops_api_get(url)
    attachments = [
        {
            "id": item.get("id"),
            "fileName": item.get("fileName"),
            "comment": item.get("comment"),
            "attachmentType": item.get("attachmentType"),
            "size": item.get("size"),
        }
        for item in data.get("value", [])
    ]
    return {"count": len(attachments), "attachments": attachments}


@mcp.tool(
    name="devops_test_attachment_get",
    description=(
        "Download a test run or test result attachment. Returns base64 content, or "
        "saves to a local directory when save_path is provided."
    ),
    annotations={"readOnlyHint": True},
)
def get_test_attachment(
    run_id: Annotated[int, "The test run ID."],
    attachment_id: Annotated[int, "The attachment ID."],
    file_name: Annotated[
        str, "The attachment file name (used for MIME type / saving)."
    ],
    result_id: Annotated[
        Optional[int], "Optional test result ID for a result-level attachment."
    ] = None,
    save_path: Annotated[
        Optional[str],
        (
            "Optional directory to save the file to. If omitted, returns base64 "
            "content. Relative paths resolve against the server working directory; "
            "paths starting with '..' are not allowed."
        ),
    ] = None,
) -> object:
    """Download a test attachment by ID."""
    if save_path is not None and not os.path.isabs(save_path):
        if os.path.normpath(save_path).startswith(".."):
            raise ValueError(
                "Relative save_path must not traverse outside the working directory."
            )

    if result_id is not None:
        url = (
            f"{_test_base()}/Runs/{run_id}/Results/{result_id}/attachments/"
            f"{attachment_id}?api-version={DEVOPS_API_VERSION}"
        )
    else:
        url = (
            f"{_test_base()}/Runs/{run_id}/attachments/{attachment_id}"
            f"?api-version={DEVOPS_API_VERSION}"
        )

    if save_path is not None:
        os.makedirs(save_path, exist_ok=True)
        file_path = os.path.abspath(os.path.join(save_path, file_name))
        response = devops_api_get_binary_stream(url)
        size = 0
        with open(file_path, "wb") as handle:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    handle.write(chunk)
                    size += len(chunk)
        return {"saved_path": file_path, "size_bytes": size}

    content = devops_api_get_binary(url)
    mime_type = mimetypes.guess_type(file_name)[0] or "application/octet-stream"
    return {
        "fileName": file_name,
        "mimeType": mime_type,
        "content_base64": base64.b64encode(content).decode("utf-8"),
    }
