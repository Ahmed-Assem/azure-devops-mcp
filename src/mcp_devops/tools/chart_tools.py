"""Tools for downloading Azure DevOps board and iteration chart images."""

import base64
import os
import urllib.parse
from typing import Annotated, Optional

from mcp_devops.shared import (
    devops_api_get_binary,
    devops_api_get_binary_stream,
    devops_api_url,
    mcp,
)

_CHART_API_VERSION = "7.1"


def _chart_query(
    show_details: Optional[bool],
    title: Optional[str],
    width: Optional[int],
    height: Optional[int],
) -> str:
    """Build the shared chart-image query string (without leading '?')."""
    parts = [f"api-version={_CHART_API_VERSION}"]
    if width is not None:
        parts.append(f"width={width}")
    if height is not None:
        parts.append(f"height={height}")
    if show_details is not None:
        parts.append(f"showDetails={'true' if show_details else 'false'}")
    if title is not None:
        parts.append(f"title={urllib.parse.quote(title, safe='')}")
    return "&".join(parts)


def _validate_chart_size(width: Optional[int], height: Optional[int]) -> None:
    for label, value in (("width", width), ("height", height)):
        if value is not None and value <= 0:
            raise ValueError(f"{label} must be greater than 0 when provided.")


def _validate_save_path(save_path: Optional[str]) -> None:
    if save_path is None:
        return
    if not os.path.isabs(save_path):
        normalized = os.path.normpath(save_path)
        if normalized.startswith(".."):
            raise ValueError(
                "Relative save_path must not traverse outside the working directory."
            )


def _chart_result(
    url: str,
    file_name: str,
    save_path: Optional[str],
) -> object:
    """Download a chart image, optionally saving it to disk."""
    if save_path is not None:
        os.makedirs(save_path, exist_ok=True)
        file_path = os.path.abspath(os.path.join(save_path, file_name))
        response = devops_api_get_binary_stream(url)
        size = 0
        with open(file_path, "wb") as fh:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    fh.write(chunk)
                    size += len(chunk)
        return {"saved_path": file_path, "size_bytes": size}

    content = devops_api_get_binary(url)
    return {
        "fileName": file_name,
        "mimeType": "image/png",
        "content_base64": base64.b64encode(content).decode("utf-8"),
    }


@mcp.tool(
    name="devops_chart_board_image_get",
    description=(
        "Download a board chart image (for example 'CumulativeFlow'). Returns "
        "base64-encoded PNG content, or saves to a local directory when save_path is provided."
    ),
    annotations={"readOnlyHint": True},
)
def get_board_chart_image(
    board: Annotated[
        str, "Board identifier: the backlog level name (e.g. 'Issues') or board ID."
    ],
    name: Annotated[str, "Chart name, for example 'CumulativeFlow'."],
    team: Annotated[str, "Team name or ID that owns the board."],
    width: Annotated[
        Optional[int], "Optional chart width in pixels (greater than 0)."
    ] = None,
    height: Annotated[
        Optional[int], "Optional chart height in pixels (greater than 0)."
    ] = None,
    show_details: Annotated[
        Optional[bool], "Whether to render labels, titles, and trend lines."
    ] = None,
    title: Annotated[Optional[str], "Optional chart title (requires details)."] = None,
    save_path: Annotated[
        Optional[str],
        (
            "Optional directory to save the PNG to. If omitted, returns base64 content. "
            "Relative paths are resolved against the server's working directory."
        ),
    ] = None,
) -> object:
    """Download a board chart image as PNG."""
    _validate_chart_size(width, height)
    _validate_save_path(save_path)
    url = (
        f"{devops_api_url}/{urllib.parse.quote(team, safe='')}/_apis/work/boards/"
        f"{urllib.parse.quote(board, safe='')}/chartimages/"
        f"{urllib.parse.quote(name, safe='')}?"
        f"{_chart_query(show_details, title, width, height)}"
    )
    return _chart_result(url, f"{name}.png", save_path)


@mcp.tool(
    name="devops_chart_iteration_image_get",
    description=(
        "Download an iteration chart image (for example 'Burndown'). Returns "
        "base64-encoded PNG content, or saves to a local directory when save_path is provided."
    ),
    annotations={"readOnlyHint": True},
)
def get_iteration_chart_image(
    iteration_id: Annotated[str, "ID (GUID) of the iteration."],
    name: Annotated[str, "Chart name, for example 'Burndown'."],
    team: Annotated[str, "Team name or ID that owns the iteration."],
    width: Annotated[
        Optional[int], "Optional chart width in pixels (greater than 0)."
    ] = None,
    height: Annotated[
        Optional[int], "Optional chart height in pixels (greater than 0)."
    ] = None,
    show_details: Annotated[
        Optional[bool], "Whether to render labels, titles, and trend lines."
    ] = None,
    title: Annotated[Optional[str], "Optional chart title (requires details)."] = None,
    save_path: Annotated[
        Optional[str],
        (
            "Optional directory to save the PNG to. If omitted, returns base64 content. "
            "Relative paths are resolved against the server's working directory."
        ),
    ] = None,
) -> object:
    """Download a single-iteration chart image as PNG."""
    _validate_chart_size(width, height)
    _validate_save_path(save_path)
    url = (
        f"{devops_api_url}/{urllib.parse.quote(team, safe='')}/_apis/work/iterations/"
        f"{urllib.parse.quote(iteration_id, safe='')}/chartimages/"
        f"{urllib.parse.quote(name, safe='')}?"
        f"{_chart_query(show_details, title, width, height)}"
    )
    return _chart_result(url, f"{name}.png", save_path)


@mcp.tool(
    name="devops_chart_iterations_image_get",
    description=(
        "Download a multi-iteration chart image (for example 'Velocity'). Returns "
        "base64-encoded PNG content, or saves to a local directory when save_path is provided."
    ),
    annotations={"readOnlyHint": True},
)
def get_iterations_chart_image(
    name: Annotated[str, "Chart name, for example 'Velocity'."],
    team: Annotated[str, "Team name or ID that owns the iterations."],
    iterations_number: Annotated[
        Optional[int], "Optional number of iterations the chart spans."
    ] = None,
    width: Annotated[
        Optional[int], "Optional chart width in pixels (greater than 0)."
    ] = None,
    height: Annotated[
        Optional[int], "Optional chart height in pixels (greater than 0)."
    ] = None,
    show_details: Annotated[
        Optional[bool], "Whether to render labels, titles, and trend lines."
    ] = None,
    title: Annotated[Optional[str], "Optional chart title (requires details)."] = None,
    save_path: Annotated[
        Optional[str],
        (
            "Optional directory to save the PNG to. If omitted, returns base64 content. "
            "Relative paths are resolved against the server's working directory."
        ),
    ] = None,
) -> object:
    """Download a multi-iteration chart image as PNG."""
    _validate_chart_size(width, height)
    if iterations_number is not None and iterations_number <= 0:
        raise ValueError("iterations_number must be greater than 0 when provided.")
    _validate_save_path(save_path)
    query = _chart_query(show_details, title, width, height)
    if iterations_number is not None:
        query += f"&iterationsNumber={iterations_number}"
    url = (
        f"{devops_api_url}/{urllib.parse.quote(team, safe='')}/_apis/work/iterations/"
        f"chartimages/{urllib.parse.quote(name, safe='')}?{query}"
    )
    return _chart_result(url, f"{name}.png", save_path)
