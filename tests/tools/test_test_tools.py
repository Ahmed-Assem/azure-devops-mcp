# ruff: noqa: S101
"""Tests for test_tools (test runs, results, and attachments)."""

import base64

import pytest
import responses as rsps_lib

from mcp_devops.tools.test_tools import (
    get_test_attachment,
    get_test_run,
    list_test_attachments,
    list_test_results,
    list_test_runs,
)

list_test_runs = list_test_runs.fn
get_test_run = get_test_run.fn
list_test_results = list_test_results.fn
list_test_attachments = list_test_attachments.fn
get_test_attachment = get_test_attachment.fn

BASE_URL = "https://devops.example.com/org/project"
TEST_BASE = f"{BASE_URL}/_apis/test"


@pytest.fixture()
def token_auth(monkeypatch):
    monkeypatch.setenv("DEVOPS_TOKEN", "test-token")


# ---------------------------------------------------------------------------
# devops_test_runs_list
# ---------------------------------------------------------------------------


class TestListTestRuns:
    @rsps_lib.activate
    def test_builds_url_and_maps_runs(self, devops_url, token_auth):
        url = f"{TEST_BASE}/runs?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={
                "value": [
                    {
                        "id": 1,
                        "name": "run",
                        "state": "Completed",
                        "totalTests": 10,
                        "passedTests": 8,
                        "failedTests": 2,
                        "startedDate": "t1",
                        "completedDate": "t2",
                        "build": {"id": 100},
                    }
                ]
            },
            status=200,
        )

        result = list_test_runs()

        assert rsps_lib.calls[0].request.url == url
        assert result["count"] == 1
        assert result["runs"][0]["id"] == 1
        assert result["runs"][0]["build"] == 100
        assert result["runs"][0]["failedTests"] == 2

    @rsps_lib.activate
    def test_includes_filters(self, devops_url, token_auth):
        url = (
            f"{TEST_BASE}/runs?buildUri=vstfs%3A///Build/Build/1"
            "&planId=5&automated=true&$top=10&$skip=0&api-version=7.1"
        )
        rsps_lib.add(rsps_lib.GET, url, json={"value": []}, status=200)

        result = list_test_runs(
            build_uri="vstfs:///Build/Build/1",
            plan_id=5,
            automated=True,
            top=10,
            skip=0,
        )

        assert rsps_lib.calls[0].request.url == url
        assert result["count"] == 0


# ---------------------------------------------------------------------------
# devops_test_run_get
# ---------------------------------------------------------------------------


class TestGetTestRun:
    @rsps_lib.activate
    def test_includes_statistics(self, devops_url, token_auth):
        run_url = f"{TEST_BASE}/runs/1?includeDetails=true&api-version=7.1"
        stats_url = f"{TEST_BASE}/runs/1/Statistics?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            run_url,
            json={
                "id": 1,
                "name": "run",
                "state": "Completed",
                "totalTests": 10,
                "passedTests": 8,
                "failedTests": 2,
                "incompleteTests": 0,
                "startedDate": "t1",
                "completedDate": "t2",
                "build": {"id": 100},
                "release": {"id": 7},
                "owner": {"displayName": "Alice"},
            },
            status=200,
        )
        rsps_lib.add(
            rsps_lib.GET, stats_url, json={"passed": 8, "failed": 2}, status=200
        )

        result = get_test_run(1)

        assert result["id"] == 1
        assert result["owner"] == "Alice"
        assert result["release"] == 7
        assert result["statistics"] == {"passed": 8, "failed": 2}

    @rsps_lib.activate
    def test_skips_statistics_when_disabled(self, devops_url, token_auth):
        run_url = f"{TEST_BASE}/runs/1?includeDetails=true&api-version=7.1"
        rsps_lib.add(rsps_lib.GET, run_url, json={"id": 1}, status=200)

        result = get_test_run(1, include_statistics=False)

        assert "statistics" not in result
        assert len(rsps_lib.calls) == 1


# ---------------------------------------------------------------------------
# devops_test_results_list
# ---------------------------------------------------------------------------


_RESULTS_PAYLOAD = {
    "value": [
        {
            "id": 11,
            "testCaseTitle": "Login works",
            "outcome": "Failed",
            "automatedTestName": "Test.Login",
            "durationInMs": 12,
            "errorMessage": "boom",
            "stackTrace": "trace",
            "completedDate": "t",
        }
    ]
}


class TestListTestResults:
    @rsps_lib.activate
    def test_maps_results(self, devops_url, token_auth):
        url = f"{TEST_BASE}/Runs/1/Results?api-version=7.1"
        rsps_lib.add(rsps_lib.GET, url, json=_RESULTS_PAYLOAD, status=200)

        result = list_test_results(1)

        assert rsps_lib.calls[0].request.url == url
        assert result["count"] == 1
        assert result["outcomes"] is None
        assert result["results"][0]["outcome"] == "Failed"
        assert result["results"][0]["errorMessage"] == "boom"

    @rsps_lib.activate
    def test_failed_only_sets_failed_outcome(self, devops_url, token_auth):
        url = f"{TEST_BASE}/Runs/1/Results?outcomes=Failed&api-version=7.1"
        rsps_lib.add(rsps_lib.GET, url, json=_RESULTS_PAYLOAD, status=200)

        result = list_test_results(1, failed_only=True)

        assert rsps_lib.calls[0].request.url == url
        assert result["outcomes"] == "Failed"

    @rsps_lib.activate
    def test_explicit_outcomes_win_over_failed_only(self, devops_url, token_auth):
        url = f"{TEST_BASE}/Runs/1/Results?outcomes=Failed%2CAborted&api-version=7.1"
        rsps_lib.add(rsps_lib.GET, url, json={"value": []}, status=200)

        result = list_test_results(1, outcomes="Failed,Aborted", failed_only=True)

        assert rsps_lib.calls[0].request.url == url
        assert result["outcomes"] == "Failed,Aborted"

    @rsps_lib.activate
    def test_includes_top(self, devops_url, token_auth):
        url = f"{TEST_BASE}/Runs/1/Results?$top=5&api-version=7.1"
        rsps_lib.add(rsps_lib.GET, url, json={"value": []}, status=200)

        list_test_results(1, top=5)

        assert rsps_lib.calls[0].request.url == url


# ---------------------------------------------------------------------------
# devops_test_attachments_list
# ---------------------------------------------------------------------------


class TestListTestAttachments:
    @rsps_lib.activate
    def test_run_level_attachments(self, devops_url, token_auth):
        url = f"{TEST_BASE}/Runs/1/attachments?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            json={
                "value": [{"id": 3, "fileName": "log.txt", "size": 12, "comment": "c"}]
            },
            status=200,
        )

        result = list_test_attachments(1)

        assert result["count"] == 1
        assert result["attachments"][0]["fileName"] == "log.txt"

    @rsps_lib.activate
    def test_result_level_attachments(self, devops_url, token_auth):
        url = f"{TEST_BASE}/Runs/1/Results/11/attachments?api-version=7.1"
        rsps_lib.add(rsps_lib.GET, url, json={"value": []}, status=200)

        result = list_test_attachments(1, result_id=11)

        assert rsps_lib.calls[0].request.url == url
        assert result["count"] == 0


# ---------------------------------------------------------------------------
# devops_test_attachment_get
# ---------------------------------------------------------------------------


class TestGetTestAttachment:
    @rsps_lib.activate
    def test_run_attachment_base64(self, devops_url, token_auth):
        url = f"{TEST_BASE}/Runs/1/attachments/3?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            body=b"binary",
            status=200,
            content_type="application/octet-stream",
        )

        result = get_test_attachment(1, 3, "log.txt")

        assert result["fileName"] == "log.txt"
        assert result["mimeType"] == "text/plain"
        assert base64.b64decode(result["content_base64"]) == b"binary"

    @rsps_lib.activate
    def test_result_attachment_base64(self, devops_url, token_auth):
        url = f"{TEST_BASE}/Runs/1/Results/11/attachments/3?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            body=b"x",
            status=200,
            content_type="application/octet-stream",
        )

        result = get_test_attachment(1, 3, "file.bin", result_id=11)

        assert result["mimeType"] == "application/octet-stream"

    @rsps_lib.activate
    def test_saves_to_disk(self, devops_url, token_auth, tmp_path):
        url = f"{TEST_BASE}/Runs/1/attachments/3?api-version=7.1"
        rsps_lib.add(
            rsps_lib.GET,
            url,
            body=b"data",
            status=200,
            content_type="application/octet-stream",
        )

        result = get_test_attachment(1, 3, "out.bin", save_path=str(tmp_path))

        assert (tmp_path / "out.bin").read_bytes() == b"data"
        assert result["size_bytes"] == 4

    def test_rejects_traversing_save_path(self):
        with pytest.raises(ValueError, match="must not traverse"):
            get_test_attachment(1, 3, "out.bin", save_path="../escape")
