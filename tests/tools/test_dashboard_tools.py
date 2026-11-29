# ruff: noqa: S101
"""Tests for dashboard creation, deletion, and shared-query graphs."""

import json

import pytest
import responses as rsps_lib

from tests.conftest import TEST_BASE_URL
from mcp_devops.tools.dashboard_tools import (
    add_dashboard_widget,
    add_query_graph,
    create_dashboard_graph,
    create_dashboard,
    create_shared_query,
    delete_dashboard,
    delete_dashboard_graph,
    delete_dashboard_widget,
    delete_shared_query,
    get_dashboard,
    get_dashboard_widget,
    get_dashboard_widget_type,
    list_dashboards,
    list_dashboard_widgets,
    list_dashboard_widget_types,
    replace_dashboard_widget,
    replace_dashboard_widgets,
    replace_dashboards,
    update_dashboard,
    update_dashboard_graph,
    update_dashboard_widget,
    update_dashboard_widgets,
    update_shared_query,
)

create_dashboard = create_dashboard.fn
delete_dashboard = delete_dashboard.fn
add_query_graph = add_query_graph.fn
add_dashboard_widget = add_dashboard_widget.fn
list_dashboard_widget_types = list_dashboard_widget_types.fn
create_shared_query = create_shared_query.fn
update_shared_query = update_shared_query.fn
delete_shared_query = delete_shared_query.fn
create_dashboard_graph = create_dashboard_graph.fn
update_dashboard_graph = update_dashboard_graph.fn
delete_dashboard_graph = delete_dashboard_graph.fn
get_dashboard = get_dashboard.fn
list_dashboards = list_dashboards.fn
update_dashboard = update_dashboard.fn
replace_dashboards = replace_dashboards.fn
get_dashboard_widget_type = get_dashboard_widget_type.fn
list_dashboard_widgets = list_dashboard_widgets.fn
get_dashboard_widget = get_dashboard_widget.fn
update_dashboard_widget = update_dashboard_widget.fn
replace_dashboard_widget = replace_dashboard_widget.fn
delete_dashboard_widget = delete_dashboard_widget.fn
update_dashboard_widgets = update_dashboard_widgets.fn
replace_dashboard_widgets = replace_dashboard_widgets.fn

DASHBOARD_ID = "f3b1c17c-42e1-40ee-91b5-6c575dc4cc2a"


@pytest.fixture()
def token_auth(monkeypatch):
    monkeypatch.setenv("DEVOPS_TOKEN", "test-token")


@pytest.fixture()
def dashboard_url(monkeypatch):
    monkeypatch.setattr(
        "mcp_devops.tools.dashboard_tools.devops_api_url", TEST_BASE_URL
    )
    return TEST_BASE_URL


@rsps_lib.activate
def test_create_dashboard_uses_project_dashboard_endpoint(dashboard_url, token_auth):
    url = f"{TEST_BASE_URL}/_apis/dashboard/dashboards?api-version=7.1-preview.3"
    rsps_lib.add(
        rsps_lib.POST, url, json={"id": DASHBOARD_ID, "name": "Delivery"}, status=200
    )

    result = create_dashboard(
        "Delivery", description="Delivery status", refresh_interval=15
    )

    assert result["id"] == DASHBOARD_ID
    assert json.loads(rsps_lib.calls[0].request.body) == {
        "name": "Delivery",
        "description": "Delivery status",
        "refreshInterval": 15,
    }


@rsps_lib.activate
def test_delete_dashboard_uses_team_scoped_endpoint(dashboard_url, token_auth):
    url = (
        f"{TEST_BASE_URL}/Platform%20Team/_apis/dashboard/dashboards/{DASHBOARD_ID}"
        "?api-version=7.1-preview.3"
    )
    rsps_lib.add(rsps_lib.DELETE, url, status=204)

    assert delete_dashboard(DASHBOARD_ID, team="Platform Team") == {
        "deleted": True,
        "dashboardId": DASHBOARD_ID,
    }
    assert rsps_lib.calls[0].request.url == url


@rsps_lib.activate
def test_add_query_graph_creates_shared_query_then_widget(dashboard_url, token_auth):
    contribution_id = "server.widgets.ChartForWorkItems"
    metadata_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/widgettypes/{contribution_id}"
        "?api-version=7.1-preview.1"
    )
    query_url = f"{TEST_BASE_URL}/_apis/wit/queries/Shared%20Queries?api-version=7.1"
    widget_url = f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets?api-version=7.1-preview.2"
    rsps_lib.add(
        rsps_lib.GET,
        metadata_url,
        json={"widgetMetadata": {"contributionId": contribution_id, "isEnabled": True}},
        status=200,
    )
    rsps_lib.add(
        rsps_lib.POST,
        query_url,
        json={
            "id": "query-123",
            "name": "Open bugs",
            "path": "Shared Queries/Open bugs",
        },
        status=200,
    )
    rsps_lib.add(rsps_lib.POST, widget_url, json={"id": "widget-456"}, status=200)

    result = add_query_graph(
        DASHBOARD_ID,
        contribution_id,
        "Open bugs",
        "SELECT [System.Id], [System.State] FROM WorkItems WHERE [System.WorkItemType] = 'Bug'",
        chart_type="pie",
    )

    assert result["query"]["path"] == "Shared Queries/Open bugs"
    assert result["widget"]["id"] == "widget-456"
    assert json.loads(rsps_lib.calls[1].request.body)["name"] == "Open bugs"
    widget_payload = json.loads(rsps_lib.calls[3].request.body)
    assert widget_payload["contributionId"] == contribution_id
    assert json.loads(widget_payload["settings"]) == {
        "scope": "WorkitemTracking.Queries",
        "groupKey": "query-123",
        "title": "Open bugs",
        "chartType": "PieChart",
        "transformOptions": {
            "filter": "query-123",
            "groupBy": "System.State",
            "orderBy": {"direction": "descending", "propertyName": "value"},
            "measure": {"aggregation": "count", "propertyName": ""},
            "historyRange": None,
            "groupByTags": False,
            "FilteredGroups": [],
        },
        "userColors": [],
        "lastArtifactName": "Open bugs",
    }


def test_add_query_graph_rejects_non_flat_list_query():
    with pytest.raises(ValueError, match="flat-list"):
        add_query_graph(
            DASHBOARD_ID,
            "server.widgets.ChartForWorkItems",
            "Linked",
            "SELECT [System.Id] FROM WorkItemLinks",
        )


@rsps_lib.activate
def test_list_and_add_widget_use_server_contribution_id(dashboard_url, token_auth):
    contribution_id = "company.widgets.ReleaseHealth"
    types_url = f"{TEST_BASE_URL}/_apis/dashboard/widgettypes?$scope=project_Team&api-version=7.1-preview.1"
    metadata_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/widgettypes/{contribution_id}"
        "?api-version=7.1-preview.1"
    )
    widget_url = f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets?api-version=7.1-preview.2"
    rsps_lib.add(
        rsps_lib.GET,
        types_url,
        json={"widgetTypes": [{"contributionId": contribution_id}]},
        status=200,
    )
    rsps_lib.add(
        rsps_lib.GET,
        metadata_url,
        json={"widgetMetadata": {"contributionId": contribution_id}},
        status=200,
    )
    rsps_lib.add(rsps_lib.POST, widget_url, json={"id": "widget-789"}, status=200)

    assert (
        list_dashboard_widget_types()["widgetTypes"][0]["contributionId"]
        == contribution_id
    )
    result = add_dashboard_widget(
        DASHBOARD_ID, contribution_id, "Release health", settings={"pipeline": 7}
    )

    assert result["id"] == "widget-789"
    payload = json.loads(rsps_lib.calls[2].request.body)
    assert payload["contributionId"] == contribution_id
    assert json.loads(payload["settings"]) == {"pipeline": 7}


@rsps_lib.activate
def test_shared_query_lifecycle(dashboard_url, token_auth):
    query_id = "query-123"
    shared_url = f"{TEST_BASE_URL}/_apis/wit/queries/Shared%20Queries?api-version=7.1"
    query_url = f"{TEST_BASE_URL}/_apis/wit/queries/{query_id}?api-version=7.1"
    rsps_lib.add(
        rsps_lib.POST,
        shared_url,
        json={"id": query_id, "name": "Open bugs"},
        status=200,
    )
    rsps_lib.add(
        rsps_lib.PATCH,
        query_url,
        json={"id": query_id, "name": "Active bugs"},
        status=200,
    )
    rsps_lib.add(rsps_lib.DELETE, query_url, status=204)

    created = create_shared_query("Open bugs", "SELECT [System.Id] FROM WorkItems")
    updated = update_shared_query(query_id, name="Active bugs")
    deleted = delete_shared_query(query_id)

    assert created["id"] == query_id
    assert updated["name"] == "Active bugs"
    assert deleted == {"deleted": True, "queryId": query_id}
    assert json.loads(rsps_lib.calls[1].request.body) == {"name": "Active bugs"}


@rsps_lib.activate
def test_graph_lifecycle(dashboard_url, token_auth):
    contribution_id = "server.widgets.ChartForWorkItems"
    widget_id = "widget-456"
    metadata_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/widgettypes/{contribution_id}"
        "?api-version=7.1-preview.1"
    )
    widgets_url = f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets?api-version=7.1-preview.2"
    widget_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets/{widget_id}"
        "?api-version=7.1-preview.2"
    )
    rsps_lib.add(
        rsps_lib.GET,
        metadata_url,
        json={"widgetMetadata": {"contributionId": contribution_id}},
        status=200,
    )
    rsps_lib.add(rsps_lib.POST, widgets_url, json={"id": widget_id}, status=200)
    rsps_lib.add(
        rsps_lib.GET,
        widget_url,
        json={
            "id": widget_id,
            "eTag": "1",
            "name": "Open bugs",
            "position": {"row": 1, "column": 1},
            "size": {"rowSpan": 2, "columnSpan": 4},
        },
        status=200,
    )
    rsps_lib.add(
        rsps_lib.PATCH,
        widget_url,
        json={"id": widget_id, "name": "Bug status"},
        status=200,
    )
    rsps_lib.add(rsps_lib.DELETE, widget_url, status=204)

    created = create_dashboard_graph(
        DASHBOARD_ID, contribution_id, "query-123", "Open bugs"
    )
    updated = update_dashboard_graph(DASHBOARD_ID, widget_id, name="Bug status", row=2)
    deleted = delete_dashboard_graph(DASHBOARD_ID, widget_id)

    assert created["id"] == widget_id
    assert updated["name"] == "Bug status"
    assert deleted == {
        "deleted": True,
        "dashboardId": DASHBOARD_ID,
        "widgetId": widget_id,
    }
    create_payload = json.loads(rsps_lib.calls[1].request.body)
    assert json.loads(create_payload["settings"]) == {
        "scope": "WorkitemTracking.Queries",
        "groupKey": "query-123",
        "title": "Open bugs",
        "chartType": "BarChart",
        "transformOptions": {
            "filter": "query-123",
            "groupBy": "System.State",
            "orderBy": {"direction": "descending", "propertyName": "value"},
            "measure": {"aggregation": "count", "propertyName": ""},
            "historyRange": None,
            "groupByTags": False,
            "FilteredGroups": [],
        },
        "userColors": [],
        "lastArtifactName": "Open bugs",
    }
    patch_payload = json.loads(rsps_lib.calls[3].request.body)
    assert patch_payload["name"] == "Bug status"
    assert patch_payload["position"] == {"row": 2, "column": 1}
    assert patch_payload["size"] == {"rowSpan": 2, "columnSpan": 4}


@rsps_lib.activate
def test_create_dashboard_graph_uses_wit_chart_settings(dashboard_url, token_auth):
    contribution_id = "server.widgets.ChartForWorkItems"
    metadata_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/widgettypes/{contribution_id}"
        "?api-version=7.1-preview.1"
    )
    widget_url = f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets?api-version=7.1-preview.2"
    rsps_lib.add(
        rsps_lib.GET,
        metadata_url,
        json={"widgetMetadata": {"contributionId": contribution_id}},
        status=200,
    )
    rsps_lib.add(rsps_lib.POST, widget_url, json={"id": "widget-456"}, status=200)

    create_dashboard_graph(
        DASHBOARD_ID,
        contribution_id,
        "query-123",
        "Bugs by Assignee",
        chart_type="column",
        group_by="System.AssignedTo",
    )

    payload = json.loads(rsps_lib.calls[1].request.body)
    settings = json.loads(payload["settings"])
    assert settings["chartType"] == "ColumnChart"
    assert settings["groupKey"] == "query-123"
    assert settings["transformOptions"]["filter"] == "query-123"
    assert settings["transformOptions"]["groupBy"] == "System.AssignedTo"
    assert settings["lastArtifactName"] == "Bugs by Assignee"


@rsps_lib.activate
def test_get_and_list_dashboards(dashboard_url, token_auth):
    item_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}"
        "?api-version=7.1-preview.3"
    )
    list_url = f"{TEST_BASE_URL}/_apis/dashboard/dashboards?api-version=7.1-preview.3"
    rsps_lib.add(rsps_lib.GET, item_url, json={"id": DASHBOARD_ID}, status=200)
    rsps_lib.add(
        rsps_lib.GET,
        list_url,
        json={"count": 1, "value": [{"id": DASHBOARD_ID}]},
        status=200,
    )

    assert get_dashboard(DASHBOARD_ID)["id"] == DASHBOARD_ID
    assert list_dashboards()["count"] == 1


@rsps_lib.activate
def test_update_dashboard_preserves_unset_fields(dashboard_url, token_auth):
    item_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}"
        "?api-version=7.1-preview.3"
    )
    existing = {
        "id": DASHBOARD_ID,
        "name": "Old",
        "description": "Keep me",
        "position": 1,
        "refreshInterval": 0,
        "eTag": "3",
    }
    rsps_lib.add(rsps_lib.GET, item_url, json=existing, status=200)
    rsps_lib.add(
        rsps_lib.PUT,
        item_url,
        json={**existing, "name": "New"},
        status=200,
    )

    result = update_dashboard(DASHBOARD_ID, name="New")

    assert result["name"] == "New"
    payload = json.loads(rsps_lib.calls[1].request.body)
    assert payload["name"] == "New"
    assert payload["description"] == "Keep me"
    assert payload["refreshInterval"] == 0


def test_update_dashboard_requires_a_change():
    with pytest.raises(ValueError, match="at least one dashboard property"):
        update_dashboard(DASHBOARD_ID)


@rsps_lib.activate
def test_replace_dashboards_uses_group_endpoint(dashboard_url, token_auth):
    list_url = f"{TEST_BASE_URL}/_apis/dashboard/dashboards?api-version=7.1-preview.3"
    rsps_lib.add(rsps_lib.PUT, list_url, json={"widgets": []}, status=200)

    replace_dashboards([{"id": DASHBOARD_ID, "name": "Overview", "position": 1}])

    payload = json.loads(rsps_lib.calls[0].request.body)
    assert payload == {
        "dashboardEntries": [{"id": DASHBOARD_ID, "name": "Overview", "position": 1}]
    }


def test_replace_dashboards_requires_entries():
    with pytest.raises(ValueError, match="at least one dashboard"):
        replace_dashboards([])


@rsps_lib.activate
def test_get_dashboard_widget_type_returns_metadata(dashboard_url, token_auth):
    contribution_id = "server.widgets.ChartForWorkItems"
    metadata_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/widgettypes/{contribution_id}"
        "?$scope=project_Team&api-version=7.1-preview.1"
    )
    rsps_lib.add(
        rsps_lib.GET,
        metadata_url,
        json={"widgetMetadata": {"contributionId": contribution_id}},
        status=200,
    )

    result = get_dashboard_widget_type(contribution_id)

    assert result["contributionId"] == contribution_id


@rsps_lib.activate
def test_widget_get_list_and_delete(dashboard_url, token_auth):
    widgets_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets"
        "?api-version=7.1-preview.2"
    )
    widget_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets/{DASHBOARD_ID}"
        "?api-version=7.1-preview.2"
    )
    rsps_lib.add(
        rsps_lib.GET,
        widgets_url,
        json={"value": [{"id": DASHBOARD_ID, "settings": '{"a": 1}'}]},
        status=200,
    )
    rsps_lib.add(
        rsps_lib.GET,
        widget_url,
        json={"id": DASHBOARD_ID, "settings": '{"b": 2}'},
        status=200,
    )
    rsps_lib.add(rsps_lib.DELETE, widget_url, status=204)

    listed = list_dashboard_widgets(DASHBOARD_ID)
    assert listed["count"] == 1
    assert listed["value"][0]["settings"] == {"a": 1}

    fetched = get_dashboard_widget(DASHBOARD_ID, DASHBOARD_ID)
    assert fetched["settings"] == {"b": 2}

    assert delete_dashboard_widget(DASHBOARD_ID, DASHBOARD_ID) == {
        "deleted": True,
        "dashboardId": DASHBOARD_ID,
        "widgetId": DASHBOARD_ID,
    }


@rsps_lib.activate
def test_update_dashboard_widget_patches_only_given_fields(dashboard_url, token_auth):
    widget_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets/w1"
        "?api-version=7.1-preview.2"
    )
    existing = {
        "id": "w1",
        "eTag": "7",
        "name": "Old",
        "position": {"row": 1, "column": 1},
        "size": {"rowSpan": 2, "columnSpan": 2},
        "settings": '{"k": 1}',
        "contributionId": "x.widget",
    }
    rsps_lib.add(rsps_lib.GET, widget_url, json=existing, status=200)
    rsps_lib.add(rsps_lib.PATCH, widget_url, json={"id": "w1"}, status=200)

    update_dashboard_widget(DASHBOARD_ID, "w1", name="New", row_span=4)

    payload = json.loads(rsps_lib.calls[1].request.body)
    assert payload["name"] == "New"
    assert payload["size"] == {"rowSpan": 4, "columnSpan": 2}
    assert payload["settings"] == '{"k": 1}'
    # Widget version travels in the eTag body field, not an If-Match header.
    assert payload["eTag"] == "7"
    assert "If-Match" not in rsps_lib.calls[1].request.headers


def test_update_dashboard_widget_requires_a_change():
    with pytest.raises(ValueError, match="at least one widget property"):
        update_dashboard_widget(DASHBOARD_ID, "w1")


@rsps_lib.activate
def test_replace_dashboard_widget_uses_put(dashboard_url, token_auth):
    widget_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets/w1"
        "?api-version=7.1-preview.2"
    )
    existing = {
        "id": "w1",
        "name": "Old",
        "position": {"row": 1, "column": 1},
        "size": {"rowSpan": 2, "columnSpan": 2},
    }
    rsps_lib.add(rsps_lib.GET, widget_url, json=existing, status=200)
    rsps_lib.add(rsps_lib.PUT, widget_url, json={"id": "w1"}, status=200)

    replace_dashboard_widget(DASHBOARD_ID, "w1", column=3)

    payload = json.loads(rsps_lib.calls[1].request.body)
    assert payload["position"] == {"row": 1, "column": 3}


@rsps_lib.activate
def test_update_dashboard_widget_does_not_send_list_version_as_if_match(
    dashboard_url, token_auth
):
    """Regression: the widget eTag must not leak into an If-Match header.

    Azure DevOps versions single widgets through the eTag body field. Sending
    the widget eTag as If-Match compares it to the dashboard widget-list
    version and fails with 409 Conflict.
    """
    widget_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets/w1"
        "?api-version=7.1-preview.2"
    )
    existing = {
        "id": "w1",
        "eTag": "42",  # widget version, unrelated to the list version
        "name": "Old",
        "position": {"row": 1, "column": 1},
        "size": {"rowSpan": 2, "columnSpan": 2},
        "settings": None,
        "settingsVersion": {"major": 1, "minor": 0, "patch": 0},
        "contributionId": "x.widget",
        "dashboard": {"eTag": "18"},  # list version the server expects
    }
    rsps_lib.add(rsps_lib.GET, widget_url, json=existing, status=200)
    rsps_lib.add(rsps_lib.PATCH, widget_url, json={"id": "w1"}, status=200)

    update_dashboard_widget(DASHBOARD_ID, "w1", name="New")

    patch = rsps_lib.calls[1].request
    assert "If-Match" not in patch.headers
    payload = json.loads(patch.body)
    assert payload["eTag"] == "42"
    # The dashboard-level eTag round-trips so the server can version the list.
    assert payload["dashboard"] == {"eTag": "18"}


@rsps_lib.activate
def test_bulk_widget_update_and_replace(dashboard_url, token_auth):
    widgets_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets"
        "?api-version=7.1-preview.2"
    )
    rsps_lib.add(rsps_lib.GET, widgets_url, json={"value": []}, status=200)
    rsps_lib.add(rsps_lib.PATCH, widgets_url, json=[], status=200)
    rsps_lib.add(rsps_lib.PUT, widgets_url, json=[], status=200)

    update_dashboard_widgets(DASHBOARD_ID, [{"id": "w1", "name": "A"}], etag="9")
    replace_dashboard_widgets(DASHBOARD_ID, [{"id": "w1", "name": "B"}])

    # calls: [0] PATCH, [1] GET (list eTag for the PUT), [2] PUT
    assert json.loads(rsps_lib.calls[0].request.body) == [{"id": "w1", "name": "A"}]
    # Bulk endpoints take the list version in an `eTag` header.
    assert rsps_lib.calls[0].request.headers["eTag"] == "9"
    assert json.loads(rsps_lib.calls[2].request.body) == [{"id": "w1", "name": "B"}]


@rsps_lib.activate
def test_bulk_widget_update_fetches_list_etag_when_omitted(dashboard_url, token_auth):
    widgets_url = (
        f"{TEST_BASE_URL}/_apis/dashboard/dashboards/{DASHBOARD_ID}/widgets"
        "?api-version=7.1-preview.2"
    )
    rsps_lib.add(
        rsps_lib.GET,
        widgets_url,
        json={"value": []},
        status=200,
        headers={"ETag": "55"},
    )
    rsps_lib.add(rsps_lib.PATCH, widgets_url, json=[], status=200)

    update_dashboard_widgets(DASHBOARD_ID, [{"id": "w1", "name": "A"}])

    assert rsps_lib.calls[1].request.headers["eTag"] == "55"


def test_bulk_widget_update_requires_ids():
    with pytest.raises(ValueError, match="must contain at least one widget"):
        update_dashboard_widgets(DASHBOARD_ID, [])
    with pytest.raises(ValueError, match="must be an object with an 'id'"):
        update_dashboard_widgets(DASHBOARD_ID, [{"name": "no id"}])
