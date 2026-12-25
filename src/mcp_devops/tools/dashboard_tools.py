"""Tools for managing Azure DevOps dashboards and query-chart widgets."""

import json
import urllib.parse
from typing import Annotated, Optional

from mcp_devops.shared import (
    DEVOPS_API_VERSION,
    devops_api_delete,
    devops_api_get,
    devops_api_patch,
    devops_api_post,
    devops_api_put,
    devops_api_url,
    mcp,
)

_DASHBOARD_API_VERSION = "7.1-preview.3"
_WIDGET_API_VERSION = "7.1-preview.2"
_WIDGET_TYPE_API_VERSION = "7.1-preview.1"


def _dashboard_base_url(team: Optional[str] = None) -> str:
    """Return the dashboard API base URL, optionally scoped to a team."""
    if team:
        return f"{devops_api_url}/{urllib.parse.quote(team, safe='')}"
    return devops_api_url


def _dashboards_url(team: Optional[str] = None) -> str:
    """Return the dashboard collection URL for a project or team."""
    return (
        f"{_dashboard_base_url(team)}/_apis/dashboard/dashboards"
        f"?api-version={_DASHBOARD_API_VERSION}"
    )


def _dashboard_item_url(dashboard_id: str, team: Optional[str] = None) -> str:
    """Return the URL for a single dashboard."""
    return (
        f"{_dashboard_base_url(team)}/_apis/dashboard/dashboards/"
        f"{urllib.parse.quote(dashboard_id, safe='')}?api-version={_DASHBOARD_API_VERSION}"
    )


def _widget_types_url(
    contribution_id: Optional[str] = None, scope: Optional[str] = None
) -> str:
    """Return the endpoint for available widget types or a single type."""
    suffix = ""
    if contribution_id is not None:
        suffix = f"/{urllib.parse.quote(contribution_id, safe='')}"
    scope_parameter = f"$scope={urllib.parse.quote(scope, safe='')}&" if scope else ""
    return (
        f"{devops_api_url}/_apis/dashboard/widgettypes{suffix}?"
        f"{scope_parameter}api-version={_WIDGET_TYPE_API_VERSION}"
    )


def _widget_url(dashboard_id: str, team: Optional[str]) -> str:
    return (
        f"{_dashboard_base_url(team)}/_apis/dashboard/dashboards/"
        f"{urllib.parse.quote(dashboard_id, safe='')}/widgets?api-version={_WIDGET_API_VERSION}"
    )


def _widget_item_url(dashboard_id: str, widget_id: str, team: Optional[str]) -> str:
    return (
        f"{_dashboard_base_url(team)}/_apis/dashboard/dashboards/"
        f"{urllib.parse.quote(dashboard_id, safe='')}/widgets/"
        f"{urllib.parse.quote(widget_id, safe='')}?api-version={_WIDGET_API_VERSION}"
    )


def _query_url(query_id: str) -> str:
    return (
        f"{devops_api_url}/_apis/wit/queries/{urllib.parse.quote(query_id, safe='')}"
        f"?api-version={DEVOPS_API_VERSION}"
    )


def _validate_widget_type(contribution_id: str) -> dict:
    """Fail before mutation when the requested widget isn't installed or enabled."""
    result = devops_api_get(_widget_types_url(contribution_id))
    metadata = result.get("widgetMetadata", result)
    if not metadata.get("isEnabled", True):
        raise ValueError(f"Widget type '{contribution_id}' is installed but disabled.")
    return metadata


_WIDGET_PAYLOAD_KEYS = (
    "id",
    "eTag",
    "name",
    "position",
    "size",
    "settings",
    "settingsVersion",
    "contributionId",
    "artifactId",
    "isEnabled",
    "dashboard",
)


def _build_widget_update_payload(
    existing: dict,
    name: Optional[str] = None,
    settings: Optional[dict | str] = None,
    row: Optional[int] = None,
    column: Optional[int] = None,
    row_span: Optional[int] = None,
    column_span: Optional[int] = None,
) -> dict:
    """Merge supplied fields into an existing widget body for a partial update."""
    payload: dict[str, object] = {
        key: existing[key] for key in _WIDGET_PAYLOAD_KEYS if key in existing
    }
    if name is not None:
        payload["name"] = name
    if settings is not None:
        payload["settings"] = (
            settings
            if isinstance(settings, str)
            else json.dumps(settings, separators=(",", ":"))
        )
    if row is not None or column is not None:
        position = dict(existing.get("position") or {})
        if row is not None:
            position["row"] = row
        if column is not None:
            position["column"] = column
        payload["position"] = position
    if row_span is not None or column_span is not None:
        size = dict(existing.get("size") or {})
        if row_span is not None:
            size["rowSpan"] = row_span
        if column_span is not None:
            size["columnSpan"] = column_span
        payload["size"] = size
    return payload


def _update_widget(
    dashboard_id: str,
    widget_id: str,
    team: Optional[str],
    name: Optional[str] = None,
    settings: Optional[dict | str] = None,
    row: Optional[int] = None,
    column: Optional[int] = None,
    row_span: Optional[int] = None,
    column_span: Optional[int] = None,
) -> object:
    """Read, merge, and PATCH a single widget (shared by generic and graph tools).

    Single-widget endpoints version the widget through the ``eTag`` body field,
    not an ``If-Match`` header: that header carries the dashboard widget-list
    version (see the bulk endpoints) and produces a 409 when sent here.
    """
    existing = devops_api_get(_widget_item_url(dashboard_id, widget_id, team))
    payload = _build_widget_update_payload(
        existing,
        name=name,
        settings=settings,
        row=row,
        column=column,
        row_span=row_span,
        column_span=column_span,
    )
    return devops_api_patch(_widget_item_url(dashboard_id, widget_id, team), payload)


# The Chart for Work Items widget (WitChartWidget on Azure DevOps Server 2022)
# stores a nested chart configuration, not the flat queryId/queryName shape used
# by Query Tile and the query chart REST samples. These aliases match the values
# the widget's configuration blade writes.
_CHART_TYPE_ALIASES = {
    "bar": "BarChart",
    "column": "ColumnChart",
    "pie": "PieChart",
    "pivot": "PivotTable",
    "pivottable": "PivotTable",
    "trend": "TrendChart",
    "line": "LineChart",
    "area": "AreaChart",
    # Azure DevOps Server's chart types come from Wit/QueriesHub/Charts/Common/
    # ChartTemplate: PieChart, BarChart, ColumnChart, stackBarChart, PivotTable,
    # StackAreaChart, AreaChart, LineChart. Note the lowercase "s" in
    # "stackBarChart"; "StackBarChart"/"StackedBarChart" are rejected by the widget.
    "stackbar": "stackBarChart",
    "stackarea": "StackAreaChart",
    "stackedarea": "StackAreaChart",
}


def _chart_for_work_items_settings(
    query_id: str,
    query_name: str,
    title: str,
    chart_type: str = "bar",
    group_by: str = "System.State",
    aggregation: str = "count",
    series_by: str | None = None,
) -> dict:

    normalized_chart_type = _normalize_chart_type(chart_type)
    is_stacked_bar = normalized_chart_type == "stackBarChart"

    transform_options = {
        "filter": query_id,
        "groupBy": group_by,
        "orderBy": {
            "direction": "descending",
            "propertyName": "value",
        },
        "measure": {
            "aggregation": aggregation,
            "propertyName": "",
        },
        "historyRange": None,
        "series": series_by,
        "groupByTags": is_stacked_bar,
        "FilteredGroups": [],
    }

    if not series_by:
        transform_options.pop("series")

    return {
        "scope": "WorkitemTracking.Queries",
        "groupKey": query_id,
        "title": title,
        "chartType": normalized_chart_type,
        "transformOptions": transform_options,
        "userColors": [],
        "lastArtifactName": query_name,
    }


def _normalize_chart_type(chart_type: str) -> str:
    key = "".join(char for char in chart_type.casefold() if char.isalnum())

    if key.endswith("chart"):
        key = key[:-5]

    aliases = {
        "bar": "BarChart",
        "column": "ColumnChart",
        "pie": "PieChart",
        "line": "LineChart",
        "area": "AreaChart",
        "stackbar": "stackBarChart",
        "stackedbar": "stackBarChart",
        "stackarea": "StackAreaChart",
        "stackedarea": "StackAreaChart",
        "pivot": "PivotTable",
        "pivottable": "PivotTable",
    }

    if key not in aliases:
        raise ValueError(f"Unsupported chart type: {chart_type}")

    return aliases[key]


@mcp.tool(
    name="devops_dashboard_create",
    description="Create a project or team dashboard.",
    annotations={"readOnlyHint": False},
)
def create_dashboard(
    name: Annotated[str, "Name for the new dashboard."],
    description: Annotated[Optional[str], "Optional dashboard description."] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID for a team-scoped dashboard."
    ] = None,
    refresh_interval: Annotated[
        Optional[int], "Optional automatic refresh interval in minutes."
    ] = None,
) -> object:
    """Create a dashboard and return the Azure DevOps dashboard resource."""
    payload: dict[str, object] = {"name": name}
    if description is not None:
        payload["description"] = description
    if refresh_interval is not None:
        payload["refreshInterval"] = refresh_interval

    return devops_api_post(_dashboards_url(team), payload)


@mcp.tool(
    name="devops_dashboard_get",
    description="Get a dashboard by its ID, including its widgets.",
    annotations={"readOnlyHint": True},
)
def get_dashboard(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard to retrieve."],
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Return a single dashboard resource."""
    return devops_api_get(_dashboard_item_url(dashboard_id, team))


@mcp.tool(
    name="devops_dashboard_list",
    description="List the dashboards under a project or team.",
    annotations={"readOnlyHint": True},
)
def list_dashboards(
    team: Annotated[
        Optional[str], "Optional team name or ID to scope the listing to a team."
    ] = None,
) -> object:
    """Return the dashboards available in the project or team dashboard group."""
    return devops_api_get(_dashboards_url(team))


@mcp.tool(
    name="devops_dashboard_delete",
    description="Delete a dashboard and all widgets it contains.",
    annotations={"readOnlyHint": False, "destructiveHint": True},
)
def delete_dashboard(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard to delete."],
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Delete a dashboard. Azure DevOps also deletes its associated widgets."""
    devops_api_delete(_dashboard_item_url(dashboard_id, team))
    return {"deleted": True, "dashboardId": dashboard_id}


@mcp.tool(
    name="devops_dashboard_update",
    description=(
        "Rename or re-describe a dashboard, or change its position and refresh "
        "interval. Reads the dashboard first so unchanged fields are preserved."
    ),
    annotations={"readOnlyHint": False},
)
def update_dashboard(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard to update."],
    name: Annotated[Optional[str], "Optional replacement dashboard name."] = None,
    description: Annotated[
        Optional[str], "Optional replacement dashboard description."
    ] = None,
    position: Annotated[
        Optional[int], "Optional position of the dashboard within its group."
    ] = None,
    refresh_interval: Annotated[
        Optional[int], "Optional automatic refresh interval in minutes."
    ] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Replace a dashboard resource, preserving fields that were not supplied."""
    if all(value is None for value in (name, description, position, refresh_interval)):
        raise ValueError("Provide at least one dashboard property to update.")
    if position is not None and position < 0:
        raise ValueError("position must be zero or greater when provided.")
    if refresh_interval is not None and refresh_interval < 0:
        raise ValueError("refresh_interval must be zero or greater when provided.")

    existing = devops_api_get(_dashboard_item_url(dashboard_id, team))
    payload: dict[str, object] = {
        key: existing[key]
        for key in (
            "id",
            "name",
            "description",
            "position",
            "refreshInterval",
            "dashboardScope",
            "groupId",
            "ownerId",
            "eTag",
        )
        if key in existing
    }
    if name is not None:
        payload["name"] = name
    if description is not None:
        payload["description"] = description
    if position is not None:
        payload["position"] = position
    if refresh_interval is not None:
        payload["refreshInterval"] = refresh_interval
    return devops_api_put(_dashboard_item_url(dashboard_id, team), payload)


@mcp.tool(
    name="devops_dashboard_replace_dashboards",
    description=(
        "Reorder or rename dashboards in a group and remove omitted dashboards. "
        "This replaces the dashboard list and does not modify dashboard content."
    ),
    annotations={"readOnlyHint": False, "destructiveHint": True},
)
def replace_dashboards(
    dashboard_entries: Annotated[
        list[dict],
        (
            "Dashboards to keep, in order. Each entry needs at least 'id'; "
            "include 'name' and 'position' to rename or reposition it."
        ),
    ],
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboards."
    ] = None,
) -> object:
    """Replace the dashboard group entries via the Replace Dashboards endpoint."""
    if not dashboard_entries:
        raise ValueError("dashboard_entries must contain at least one dashboard.")
    for entry in dashboard_entries:
        if not isinstance(entry, dict) or not entry.get("id"):
            raise ValueError("Each dashboard entry must be an object with an 'id'.")
    return devops_api_put(
        _dashboards_url(team), {"dashboardEntries": dashboard_entries}
    )


@mcp.tool(
    name="devops_shared_query_create",
    description="Create a flat-list WIQL query in Shared Queries.",
    annotations={"readOnlyHint": False},
)
def create_shared_query(
    name: Annotated[str, "Name for the new shared query."],
    wiql: Annotated[str, "Flat-list WIQL using FROM WorkItems."],
) -> object:
    """Save a flat-list WIQL query under the project's Shared Queries folder."""
    normalized_wiql = wiql.casefold()
    if (
        "from workitems" not in normalized_wiql
        or "from workitemlinks" in normalized_wiql
    ):
        raise ValueError(
            "A shared dashboard query requires flat-list WIQL using 'FROM WorkItems'."
        )
    return devops_api_post(_query_url("Shared Queries"), {"name": name, "wiql": wiql})


@mcp.tool(
    name="devops_shared_query_update",
    description="Rename or change the WIQL of a shared query.",
    annotations={"readOnlyHint": False},
)
def update_shared_query(
    query_id: Annotated[str, "ID of the shared query to update."],
    name: Annotated[Optional[str], "Optional replacement query name."] = None,
    wiql: Annotated[Optional[str], "Optional replacement flat-list WIQL."] = None,
) -> object:
    """Partially update a shared query by ID."""
    if name is None and wiql is None:
        raise ValueError("Provide name and/or wiql to update a shared query.")
    if wiql is not None:
        normalized_wiql = wiql.casefold()
        if (
            "from workitems" not in normalized_wiql
            or "from workitemlinks" in normalized_wiql
        ):
            raise ValueError(
                "A shared dashboard query requires flat-list WIQL using 'FROM WorkItems'."
            )
    payload = {
        key: value
        for key, value in {"name": name, "wiql": wiql}.items()
        if value is not None
    }
    return devops_api_patch(_query_url(query_id), payload)


@mcp.tool(
    name="devops_shared_query_delete",
    description="Delete a shared query by ID.",
    annotations={"readOnlyHint": False, "destructiveHint": True},
)
def delete_shared_query(
    query_id: Annotated[str, "ID of the shared query to delete."],
) -> object:
    """Delete a shared query. This does not delete graph widgets that reference it."""
    devops_api_delete(_query_url(query_id))
    return {"deleted": True, "queryId": query_id}


@mcp.tool(
    name="devops_dashboard_widget_types_list",
    description="List dashboard widget types installed and available on this Azure DevOps Server.",
    annotations={"readOnlyHint": True},
)
def list_dashboard_widget_types(
    scope: Annotated[
        str,
        "Widget scope: 'project_Team' for team dashboards or 'collection_User' for personal dashboards.",
    ] = "project_Team",
) -> object:
    """Return widget metadata, including the server-specific contribution IDs."""
    if scope not in {"project_Team", "collection_User"}:
        raise ValueError("scope must be either 'project_Team' or 'collection_User'.")
    return devops_api_get(_widget_types_url(scope=scope))


@mcp.tool(
    name="devops_dashboard_widget_type_get",
    description=(
        "Get the metadata for one installed widget type by its contribution ID, "
        "including its default size and configuration contribution."
    ),
    annotations={"readOnlyHint": True},
)
def get_dashboard_widget_type(
    contribution_id: Annotated[
        str,
        "Widget contribution ID returned by devops_dashboard_widget_types_list.",
    ],
    scope: Annotated[
        str,
        "Widget scope: 'project_Team' for team dashboards or 'collection_User' for personal dashboards.",
    ] = "project_Team",
) -> object:
    """Return metadata for a single installed widget type."""
    if scope not in {"project_Team", "collection_User"}:
        raise ValueError("scope must be either 'project_Team' or 'collection_User'.")
    result = devops_api_get(_widget_types_url(contribution_id, scope=scope))
    return result.get("widgetMetadata", result)


@mcp.tool(
    name="devops_dashboard_widget_add",
    description=(
        "Add any installed widget type to a dashboard. First use "
        "devops_dashboard_widget_types_list to choose its contribution ID."
    ),
    annotations={"readOnlyHint": False},
)
def add_dashboard_widget(
    dashboard_id: Annotated[
        str, "ID (GUID) of the dashboard that will receive the widget."
    ],
    contribution_id: Annotated[
        str,
        "Widget contribution ID returned by devops_dashboard_widget_types_list.",
    ],
    name: Annotated[str, "Title for the dashboard widget."],
    settings: Annotated[
        Optional[dict | str],
        "Optional widget settings object, or its already-serialized JSON string.",
    ] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
    row: Annotated[int, "One-based dashboard row for the widget."] = 1,
    column: Annotated[int, "One-based dashboard column for the widget."] = 1,
    row_span: Annotated[int, "Widget height in dashboard grid rows."] = 2,
    column_span: Annotated[int, "Widget width in dashboard grid columns."] = 2,
) -> object:
    """Validate an installed widget type, then add it to a dashboard."""
    if row < 1 or column < 1 or row_span < 1 or column_span < 1:
        raise ValueError(
            "row, column, row_span, and column_span must all be positive integers."
        )

    metadata = _validate_widget_type(contribution_id)
    serialized_settings = (
        settings
        if isinstance(settings, str) or settings is None
        else json.dumps(settings, separators=(",", ":"))
    )
    payload = {
        "name": name,
        "position": {"row": row, "column": column},
        "size": {"rowSpan": row_span, "columnSpan": column_span},
        "settings": serialized_settings,
        "settingsVersion": {"major": 1, "minor": 0, "patch": 0},
        "contributionId": metadata.get("contributionId", contribution_id),
    }
    return devops_api_post(_widget_url(dashboard_id, team), payload)


@mcp.tool(
    name="devops_dashboard_widgets_list",
    description=(
        "List every widget on a dashboard, with each widget's settings parsed "
        "from its JSON string. Use this to inspect the exact settings schema."
    ),
    annotations={"readOnlyHint": True},
)
def list_dashboard_widgets(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard."],
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Return dashboard widgets with their settings parsed for inspection."""
    result = devops_api_get(_widget_url(dashboard_id, team))
    widgets = result.get("value", []) if isinstance(result, dict) else result
    parsed: list[dict] = []
    for widget in widgets:
        item = dict(widget)
        raw = item.get("settings")
        if isinstance(raw, str):
            try:
                item["settings"] = json.loads(raw)
            except json.JSONDecodeError:
                pass
        parsed.append(item)
    return {"count": len(parsed), "value": parsed}


@mcp.tool(
    name="devops_dashboard_widget_get",
    description=(
        "Get one dashboard widget, with its settings parsed from the JSON string."
    ),
    annotations={"readOnlyHint": True},
)
def get_dashboard_widget(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard."],
    widget_id: Annotated[str, "ID of the widget to read."],
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Return a single widget with its settings parsed."""
    widget = devops_api_get(_widget_item_url(dashboard_id, widget_id, team))
    item = dict(widget)
    raw = item.get("settings")
    if isinstance(raw, str):
        try:
            item["settings"] = json.loads(raw)
        except json.JSONDecodeError:
            pass
    return item


@mcp.tool(
    name="devops_dashboard_widget_update",
    description=(
        "Partially update any widget on a dashboard: title, settings, position, "
        "or size. Works for every widget type, not just graphs."
    ),
    annotations={"readOnlyHint": False},
)
def update_dashboard_widget(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard containing the widget."],
    widget_id: Annotated[str, "ID of the widget to update."],
    name: Annotated[Optional[str], "Optional replacement widget title."] = None,
    settings: Annotated[
        Optional[dict | str],
        "Optional widget settings object, or its already-serialized JSON string.",
    ] = None,
    row: Annotated[Optional[int], "Optional one-based dashboard row."] = None,
    column: Annotated[Optional[int], "Optional one-based dashboard column."] = None,
    row_span: Annotated[Optional[int], "Optional widget height in grid rows."] = None,
    column_span: Annotated[
        Optional[int], "Optional widget width in grid columns."
    ] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Perform a partial update of any dashboard widget."""
    if all(
        value is None for value in (name, settings, row, column, row_span, column_span)
    ):
        raise ValueError("Provide at least one widget property to update.")
    numeric_values = (row, column, row_span, column_span)
    if any(value is not None and value < 1 for value in numeric_values):
        raise ValueError(
            "row, column, row_span, and column_span must be positive integers when provided."
        )
    return _update_widget(
        dashboard_id,
        widget_id,
        team,
        name=name,
        settings=settings,
        row=row,
        column=column,
        row_span=row_span,
        column_span=column_span,
    )


@mcp.tool(
    name="devops_dashboard_widget_replace",
    description=(
        "Override the complete state of one widget. Reads the current widget first, "
        "then replaces the supplied fields and keeps the rest as-is."
    ),
    annotations={"readOnlyHint": False},
)
def replace_dashboard_widget(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard containing the widget."],
    widget_id: Annotated[str, "ID of the widget to replace."],
    name: Annotated[Optional[str], "Optional replacement widget title."] = None,
    settings: Annotated[
        Optional[dict | str],
        "Optional widget settings object, or its already-serialized JSON string.",
    ] = None,
    row: Annotated[Optional[int], "Optional one-based dashboard row."] = None,
    column: Annotated[Optional[int], "Optional one-based dashboard column."] = None,
    row_span: Annotated[Optional[int], "Optional widget height in grid rows."] = None,
    column_span: Annotated[
        Optional[int], "Optional widget width in grid columns."
    ] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Replace a widget's state via PUT, preserving fields that were not supplied."""
    if all(
        value is None for value in (name, settings, row, column, row_span, column_span)
    ):
        raise ValueError("Provide at least one widget property to replace.")
    numeric_values = (row, column, row_span, column_span)
    if any(value is not None and value < 1 for value in numeric_values):
        raise ValueError(
            "row, column, row_span, and column_span must be positive integers when provided."
        )
    existing = devops_api_get(_widget_item_url(dashboard_id, widget_id, team))
    payload = _build_widget_update_payload(
        existing,
        name=name,
        settings=settings,
        row=row,
        column=column,
        row_span=row_span,
        column_span=column_span,
    )
    return devops_api_put(_widget_item_url(dashboard_id, widget_id, team), payload)


@mcp.tool(
    name="devops_dashboard_widget_delete",
    description="Delete any widget from a dashboard.",
    annotations={"readOnlyHint": False, "destructiveHint": True},
)
def delete_dashboard_widget(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard containing the widget."],
    widget_id: Annotated[str, "ID of the widget to delete."],
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Delete a widget of any type from a dashboard."""
    devops_api_delete(_widget_item_url(dashboard_id, widget_id, team))
    return {"deleted": True, "dashboardId": dashboard_id, "widgetId": widget_id}


def _widgets_list_etag(dashboard_id: str, team: Optional[str]) -> Optional[str]:
    """Return the dashboard widget-list version from the GET response ETag header.

    The bulk widget endpoints require the *list* version, which is not the same
    as an individual widget's ``eTag`` body field.
    """
    response = devops_api_get(_widget_url(dashboard_id, team), return_response=True)
    return response.headers.get("ETag") or response.headers.get("etag")


def _widgets_etag_header(
    dashboard_id: str, team: Optional[str], etag: Optional[str]
) -> Optional[dict]:
    """Return the ``eTag`` header for bulk widget writes, fetching it if omitted."""
    version = etag or _widgets_list_etag(dashboard_id, team)
    if version:
        return {"eTag": str(version)}
    return None


@mcp.tool(
    name="devops_dashboard_widgets_update",
    description=(
        "Update several widgets on a dashboard in one call. Widgets that are not "
        "supplied keep their current state."
    ),
    annotations={"readOnlyHint": False},
)
def update_dashboard_widgets(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard to update."],
    widgets: Annotated[
        list[dict],
        "Partial widget objects to update. Each must include 'id'; other supplied fields replace them.",
    ],
    etag: Annotated[
        Optional[str],
        "Optional dashboard widget-list eTag. Omit to use the current version.",
    ] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Perform a bulk partial update of widgets on a dashboard."""
    if not widgets:
        raise ValueError("widgets must contain at least one widget.")
    for widget in widgets:
        if not isinstance(widget, dict) or not widget.get("id"):
            raise ValueError("Each widget must be an object with an 'id'.")
    return devops_api_patch(
        _widget_url(dashboard_id, team),
        widgets,
        extra_headers=_widgets_etag_header(dashboard_id, team, etag),
    )


@mcp.tool(
    name="devops_dashboard_widgets_replace",
    description=(
        "Replace the whole widget list on a dashboard with the supplied widgets."
    ),
    annotations={"readOnlyHint": False, "destructiveHint": True},
)
def replace_dashboard_widgets(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard to replace."],
    widgets: Annotated[
        list[dict],
        "Complete widget objects for the dashboard. Widgets not listed are removed.",
    ],
    etag: Annotated[
        Optional[str],
        "Optional dashboard widget-list eTag. Omit to use the current version.",
    ] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Replace the widgets on a dashboard with the supplied list."""
    if not isinstance(widgets, list):
        raise ValueError("widgets must be a list of widget objects.")
    return devops_api_put(
        _widget_url(dashboard_id, team),
        widgets,
        extra_headers=_widgets_etag_header(dashboard_id, team, etag),
    )


@mcp.tool(
    name="devops_dashboard_graph_create",
    description="Add a graph widget based on an existing shared query.",
    annotations={"readOnlyHint": False},
)
def create_dashboard_graph(
    dashboard_id: Annotated[
        str, "ID (GUID) of the dashboard that will receive the graph."
    ],
    contribution_id: Annotated[str, "Installed graph widget contribution ID."],
    query_id: Annotated[str, "ID of the existing shared query for the graph."],
    query_name: Annotated[str, "Name of the existing shared query."],
    name: Annotated[Optional[str], "Optional graph title."] = None,
    settings: Annotated[
        Optional[dict], "Optional complete graph settings; overrides defaults."
    ] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
    row: Annotated[int, "One-based dashboard row for the graph."] = 1,
    column: Annotated[int, "One-based dashboard column for the graph."] = 1,
    row_span: Annotated[int, "Graph height in dashboard grid rows."] = 2,
    column_span: Annotated[int, "Graph width in dashboard grid columns."] = 4,
    chart_type: Annotated[
        str,
        "Chart type understood by the Chart for Work Items widget: "
        "'bar', 'column', 'pie', 'pivot', 'stackbar', or 'trend'.",
    ] = "bar",
    group_by: Annotated[
        str, "Field reference name used to group results, for example 'System.State'."
    ] = "System.State",
    aggregation: Annotated[
        str, "Aggregation used by the chart, normally 'count'."
    ] = "count",
    series_by: Annotated[
        Optional[str],
        "Optional second field for stacked charts (the stack segment), for example 'System.State'.",
    ] = None,
) -> object:
    """Add a graph widget without creating or changing the underlying shared query."""
    graph_settings = settings or _chart_for_work_items_settings(
        query_id=query_id,
        query_name=query_name,
        title=name or query_name,
        chart_type=chart_type,
        group_by=group_by,
        aggregation=aggregation,
        series_by=series_by,
    )
    return add_dashboard_widget(
        dashboard_id,
        contribution_id,
        name or query_name,
        graph_settings,
        team,
        row,
        column,
        row_span,
        column_span,
    )


@mcp.tool(
    name="devops_dashboard_graph_update",
    description="Change a graph widget's title, settings, position, or size.",
    annotations={"readOnlyHint": False},
)
def update_dashboard_graph(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard containing the graph."],
    widget_id: Annotated[str, "ID of the graph widget to update."],
    name: Annotated[Optional[str], "Optional replacement graph title."] = None,
    settings: Annotated[
        Optional[dict | str], "Optional complete replacement graph settings."
    ] = None,
    row: Annotated[Optional[int], "Optional one-based dashboard row."] = None,
    column: Annotated[Optional[int], "Optional one-based dashboard column."] = None,
    row_span: Annotated[Optional[int], "Optional graph height in grid rows."] = None,
    column_span: Annotated[
        Optional[int], "Optional graph width in grid columns."
    ] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Perform a partial update of a graph widget."""
    if all(
        value is None for value in (name, settings, row, column, row_span, column_span)
    ):
        raise ValueError("Provide at least one graph property to update.")
    numeric_values = (row, column, row_span, column_span)
    if any(value is not None and value < 1 for value in numeric_values):
        raise ValueError(
            "row, column, row_span, and column_span must be positive integers when provided."
        )

    return _update_widget(
        dashboard_id,
        widget_id,
        team,
        name=name,
        settings=settings,
        row=row,
        column=column,
        row_span=row_span,
        column_span=column_span,
    )


@mcp.tool(
    name="devops_dashboard_graph_delete",
    description="Delete a graph widget from a dashboard.",
    annotations={"readOnlyHint": False, "destructiveHint": True},
)
def delete_dashboard_graph(
    dashboard_id: Annotated[str, "ID (GUID) of the dashboard containing the graph."],
    widget_id: Annotated[str, "ID of the graph widget to delete."],
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
) -> object:
    """Delete a graph widget without deleting its underlying shared query."""
    devops_api_delete(_widget_item_url(dashboard_id, widget_id, team))
    return {"deleted": True, "dashboardId": dashboard_id, "widgetId": widget_id}


@mcp.tool(
    name="devops_dashboard_add_query_graph",
    description=(
        "Save a flat-list WIQL query under Shared Queries and add a Chart for Work Items "
        "graph based on it to a dashboard."
    ),
    annotations={"readOnlyHint": False},
)
def add_query_graph(
    dashboard_id: Annotated[
        str, "ID (GUID) of the dashboard that will receive the graph."
    ],
    contribution_id: Annotated[
        str,
        (
            "Installed Chart for Work Items contribution ID from "
            "devops_dashboard_widget_types_list."
        ),
    ],
    query_name: Annotated[str, "Name for the new shared query."],
    wiql: Annotated[
        str,
        "Flat-list WIQL for the graph. It must select FROM WorkItems, not FROM WorkItemLinks.",
    ],
    graph_name: Annotated[
        Optional[str], "Optional title for the dashboard graph."
    ] = None,
    group_by: Annotated[
        str, "Field reference name used to group results, for example 'System.State'."
    ] = "System.State",
    chart_type: Annotated[
        str,
        "Chart type understood by the Chart for Work Items widget, such as 'bar', 'column', 'pie', or 'stackbar'.",
    ] = "bar",
    series_by: Annotated[
        Optional[str],
        "Optional second field for stacked charts (the stack segment), for example 'System.State'.",
    ] = None,
    team: Annotated[
        Optional[str], "Optional team name or ID that owns the dashboard."
    ] = None,
    row: Annotated[int, "One-based dashboard row for the widget."] = 1,
    column: Annotated[int, "One-based dashboard column for the widget."] = 1,
    row_span: Annotated[int, "Widget height in dashboard grid rows."] = 2,
    column_span: Annotated[int, "Widget width in dashboard grid columns."] = 4,
    widget_settings: Annotated[
        Optional[dict],
        (
            "Optional complete Chart for Work Items settings object. Use this for "
            "Azure DevOps Server-specific chart settings; it overrides the defaults."
        ),
    ] = None,
) -> object:
    """Create a shared query, then add a configured query-chart widget to a dashboard."""
    normalized_wiql = wiql.casefold()
    if (
        "from workitems" not in normalized_wiql
        or "from workitemlinks" in normalized_wiql
    ):
        raise ValueError(
            "A dashboard graph requires a flat-list WIQL query using 'FROM WorkItems'."
        )
    if row < 1 or column < 1 or row_span < 1 or column_span < 1:
        raise ValueError(
            "row, column, row_span, and column_span must all be positive integers."
        )

    # Validate before creating the query so an invalid widget type doesn't leave a stray query.
    _validate_widget_type(contribution_id)

    query = create_shared_query(query_name, wiql)
    query_id = query.get("id")
    if not query_id:
        raise ValueError(
            "Azure DevOps created the shared query without returning its ID."
        )

    settings = widget_settings or _chart_for_work_items_settings(
        query_id=query_id,
        query_name=query.get("name", query_name),
        title=graph_name or query.get("name", query_name),
        chart_type=chart_type,
        group_by=group_by,
        series_by=series_by,
    )
    widget = add_dashboard_widget(
        dashboard_id=dashboard_id,
        contribution_id=contribution_id,
        name=graph_name or query.get("name", query_name),
        settings=settings,
        team=team,
        row=row,
        column=column,
        row_span=row_span,
        column_span=column_span,
    )
    return {"query": query, "widget": widget}
