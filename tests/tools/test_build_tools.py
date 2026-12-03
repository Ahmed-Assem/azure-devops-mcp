# ruff: noqa: S101
"""Tests for build_tools (builds and YAML pipeline runs)."""

import json

import pytest
import responses as rsps_lib

from mcp_devops.tools.build_tools import (
    cancel_build,
    get_build,
    get_build_log,
    get_pipeline_run,
    list_build_artifacts,
    list_build_definitions,
    list_build_logs,
    list_builds,
    list_pipeline_runs,
    queue_build,
)

list_build_definitions = list_build_definitions.fn
queue_build = queue_build.fn
get_build = get_build.fn
list_builds = list_builds.fn
list_build_logs = list_build_logs.fn
get_build_log = get_build_log.fn
list_build_artifacts = list_build_artifacts.fn
cancel_build = cancel_build.fn
list_pipeline_runs = list_pipeline_runs.fn
get_pipeline_run = get_pipeline_run.fn

BASE_URL = "https://devops.example.com/org/project"
BUILD_BASE = f"{BASE_URL}/_apis/build"
PIPE_BASE = f"{BASE_URL}/_apis/pipelines"


@pytest.fixture()
def token_auth(monkeypatch):
    monkeypatch.setenv("DEVOPS_TOKEN", "test-token")


# ---------------------------------------------------------------------------
# devops_build_definitions_list
# ---------------------------------------------------------------------------


class TestListBuildDefinitions:
    @rsps_lib.activate
    def test_builds_url_and_maps_definitions(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/definitions?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={
                "value": [
                    {
                        "id": 1,
                        "name": "CI",
                        "path": "\\",
                        "queueStatus": "enabled",
                        "revision": 3,
                    }
                ]
            },
            status=200,
        )

        result = list_build_definitions()

        assert rsps_lib.calls[0].request.url == url
        assert result["count"] == 1
        assert result["definitions"][0] == {
            "id": 1,
            "name": "CI",
            "path": "\\",
            "queueStatus": "enabled",
            "revision": 3,
        }

    @rsps_lib.activate
    def test_includes_filters(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/definitions?name=CI&path=%5C&$top=5&api-version=7.1"
        rsps_lib.add(rsps_lib.GET, url, json={"value": []}, status=200)

        result = list_build_definitions(name="CI", path="\\", top=5)

        assert rsps_lib.calls[0].request.url == url
        assert result["count"] == 0


# ---------------------------------------------------------------------------
# devops_build_queue
# ---------------------------------------------------------------------------


class TestQueueBuild:
    @rsps_lib.activate
    def test_posts_definition_and_branch(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/builds?api-version=7.1"
        rsps_lib.add(
            rsps_lib.POST,
            url,
            json={
                "id": 10,
                "buildNumber": "20240101.1",
                "status": "notStarted",
                "result": None,
                "definition": {"name": "CI"},
                "url": "u",
            },
            status=200,
        )

        result = queue_build(7, source_branch="refs/heads/main", parameters='{"a":"b"}')

        body = json.loads(rsps_lib.calls[0].request.body)
        assert body == {
            "definition": {"id": 7},
            "sourceBranch": "refs/heads/main",
            "parameters": '{"a":"b"}',
        }
        assert result["id"] == 10
        assert result["definition"] == "CI"

    @rsps_lib.activate
    def test_minimal_payload(self, devops_url, token_auth):
        rsps_lib.add(
            rsps_lib.POST,
            f"{BUILD_BASE}/builds?api-version=7.1",
            json={"id": 1},
            status=200,
        )

        queue_build(3)

        body = json.loads(rsps_lib.calls[0].request.body)
        assert body == {"definition": {"id": 3}}


# ---------------------------------------------------------------------------
# devops_build_get
# ---------------------------------------------------------------------------


class TestGetBuild:
    @rsps_lib.activate
    def test_maps_build_fields(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/builds/10?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={
                "id": 10,
                "buildNumber": "10",
                "status": "completed",
                "result": "succeeded",
                "definition": {"name": "CI"},
                "sourceBranch": "refs/heads/main",
                "sourceVersion": "abc",
                "startTime": "t1",
                "finishTime": "t2",
                "requestedFor": {"displayName": "Alice"},
                "url": "u",
            },
            status=200,
        )

        result = get_build(10)

        assert rsps_lib.calls[0].request.url == url
        assert result["status"] == "completed"
        assert result["result"] == "succeeded"
        assert result["definition"] == "CI"
        assert result["requestedFor"] == "Alice"


# ---------------------------------------------------------------------------
# devops_build_list
# ---------------------------------------------------------------------------


class TestListBuilds:
    @rsps_lib.activate
    def test_builds_url_with_filters(self, devops_url, token_auth):
        url = (
            f"{BUILD_BASE}/builds?$top=5&definitions=1,2"
            "&branchName=refs/heads/main&statusFilter=completed&api-version=7.1"
        )
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={"value": [{"id": 1, "status": "completed"}]},
            status=200,
        )

        result = list_builds(
            definitions=[1, 2],
            branch_name="refs/heads/main",
            status_filter="completed",
            top=5,
        )

        assert rsps_lib.calls[0].request.url == url
        assert result["count"] == 1
        assert result["builds"][0]["id"] == 1

    def test_rejects_non_positive_top(self):
        with pytest.raises(ValueError, match="top must be greater than 0"):
            list_builds(top=0)


# ---------------------------------------------------------------------------
# devops_build_logs_list / devops_build_log_get
# ---------------------------------------------------------------------------


class TestBuildLogs:
    @rsps_lib.activate
    def test_lists_logs(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/builds/10/logs?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={"value": [{"id": 1, "type": "Container", "lineCount": 5}]},
            status=200,
        )

        result = list_build_logs(10)

        assert result["count"] == 1
        assert result["logs"][0]["id"] == 1

    @rsps_lib.activate
    def test_gets_log_text(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/builds/10/logs/1?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            body=b"hello build",
            status=200,
            content_type="text/plain",
        )

        result = get_build_log(10, 1)

        assert result["content"] == "hello build"
        assert result["truncated"] is False

    @rsps_lib.activate
    def test_truncates_log_text(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/builds/10/logs/1?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET, url, body=b"0123456789", status=200, content_type="text/plain"
        )

        result = get_build_log(10, 1, max_chars=4)

        assert result["content"] == "0123"
        assert result["truncated"] is True
        assert result["size_bytes"] == 10


# ---------------------------------------------------------------------------
# devops_build_artifacts_list
# ---------------------------------------------------------------------------


class TestBuildArtifacts:
    @rsps_lib.activate
    def test_lists_artifacts(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/builds/10/artifacts?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={
                "value": [
                    {
                        "id": 1,
                        "name": "drop",
                        "source": "Container",
                        "resource": {"downloadUrl": "dl"},
                    }
                ]
            },
            status=200,
        )

        result = list_build_artifacts(10)

        assert result["count"] == 1
        assert result["artifacts"][0]["resource"] == "dl"

    @rsps_lib.activate
    def test_single_artifact_by_name(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/builds/10/artifacts?artifactName=drop&api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={
                "id": 1,
                "name": "drop",
                "source": "Container",
                "resource": {"downloadUrl": "dl"},
            },
            status=200,
        )

        result = list_build_artifacts(10, artifact_name="drop")

        assert result["count"] == 1
        assert result["artifacts"][0]["name"] == "drop"


# ---------------------------------------------------------------------------
# devops_build_cancel
# ---------------------------------------------------------------------------


class TestCancelBuild:
    @rsps_lib.activate
    def test_patches_status_cancelling(self, devops_url, token_auth):
        url = f"{BUILD_BASE}/builds/10?api-version=7.1"
        rsps_lib.add(
            rsps_lib.PATCH, url, json={"id": 10, "status": "cancelling"}, status=200
        )

        result = cancel_build(10)

        assert rsps_lib.calls[0].request.method == "PATCH"
        assert json.loads(rsps_lib.calls[0].request.body) == {"status": "cancelling"}
        assert result["status"] == "cancelling"


# ---------------------------------------------------------------------------
# devops_pipeline_runs_list / devops_pipeline_run_get
# ---------------------------------------------------------------------------


class TestPipelineRuns:
    @rsps_lib.activate
    def test_lists_runs(self, devops_url, token_auth):
        url = f"{PIPE_BASE}/5/runs?$top=3&api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={
                "value": [
                    {
                        "id": 1,
                        "name": "run1",
                        "state": "completed",
                        "result": "succeeded",
                    }
                ]
            },
            status=200,
        )

        result = list_pipeline_runs(5, top=3)

        assert rsps_lib.calls[0].request.url == url
        assert result["count"] == 1
        assert result["runs"][0]["id"] == 1

    @rsps_lib.activate
    def test_gets_one_run(self, devops_url, token_auth):
        url = f"{PIPE_BASE}/5/runs/1?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={
                "id": 1,
                "name": "run1",
                "state": "completed",
                "result": "succeeded",
                "pipeline": {"name": "P"},
            },
            status=200,
        )

        result = get_pipeline_run(5, 1)

        assert result["id"] == 1
        assert result["pipeline"] == "P"
