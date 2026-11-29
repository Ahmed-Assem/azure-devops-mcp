# ruff: noqa: S101
"""Tests for board and iteration chart-image tools."""

import base64

import pytest
import responses as rsps_lib

from tests.conftest import TEST_BASE_URL
from mcp_devops.tools.chart_tools import (
    get_board_chart_image,
    get_iteration_chart_image,
    get_iterations_chart_image,
)

get_board_chart_image = get_board_chart_image.fn
get_iteration_chart_image = get_iteration_chart_image.fn
get_iterations_chart_image = get_iterations_chart_image.fn

PNG_BYTES = b"\x89PNG\r\n\x1a\n"


@pytest.fixture()
def token_auth(monkeypatch):
    monkeypatch.setenv("DEVOPS_TOKEN", "test-token")


@pytest.fixture()
def chart_url(monkeypatch):
    monkeypatch.setattr("mcp_devops.tools.chart_tools.devops_api_url", TEST_BASE_URL)
    return TEST_BASE_URL


@rsps_lib.activate
def test_board_chart_image_returns_base64(chart_url, token_auth):
    url = (
        f"{TEST_BASE_URL}/My%20Team/_apis/work/boards/Issues/"
        "chartimages/CumulativeFlow?api-version=7.1&width=600&height=400"
    )
    rsps_lib.add(
        rsps_lib.GET,
        url,
        body=PNG_BYTES,
        status=200,
        content_type="image/png",
    )

    result = get_board_chart_image(
        "Issues", "CumulativeFlow", "My Team", width=600, height=400
    )

    assert result["fileName"] == "CumulativeFlow.png"
    assert result["mimeType"] == "image/png"
    assert base64.b64decode(result["content_base64"]) == PNG_BYTES


@rsps_lib.activate
def test_iteration_chart_image_includes_details_and_title(chart_url, token_auth):
    iteration_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    url = (
        f"{TEST_BASE_URL}/Team/_apis/work/iterations/{iteration_id}/"
        "chartimages/Burndown?api-version=7.1&showDetails=true&title=Sprint%201"
    )
    rsps_lib.add(
        rsps_lib.GET, url, body=PNG_BYTES, status=200, content_type="image/png"
    )

    result = get_iteration_chart_image(
        iteration_id, "Burndown", "Team", show_details=True, title="Sprint 1"
    )

    assert base64.b64decode(result["content_base64"]) == PNG_BYTES


@rsps_lib.activate
def test_iterations_chart_image_adds_iterations_number(chart_url, token_auth):
    url = (
        f"{TEST_BASE_URL}/Team/_apis/work/iterations/chartimages/Velocity"
        "?api-version=7.1&iterationsNumber=6"
    )
    rsps_lib.add(
        rsps_lib.GET, url, body=PNG_BYTES, status=200, content_type="image/png"
    )

    result = get_iterations_chart_image("Velocity", "Team", iterations_number=6)

    assert result["fileName"] == "Velocity.png"


@rsps_lib.activate
def test_chart_image_saves_to_disk(chart_url, token_auth, tmp_path):
    url = (
        f"{TEST_BASE_URL}/Team/_apis/work/iterations/chartimages/Velocity"
        "?api-version=7.1"
    )
    rsps_lib.add(
        rsps_lib.GET, url, body=PNG_BYTES, status=200, content_type="image/png"
    )

    result = get_iterations_chart_image("Velocity", "Team", save_path=str(tmp_path))

    saved = tmp_path / "Velocity.png"
    assert saved.read_bytes() == PNG_BYTES
    assert result["size_bytes"] == len(PNG_BYTES)


def test_chart_image_rejects_non_positive_size():
    with pytest.raises(ValueError, match="width must be greater than 0"):
        get_board_chart_image("Issues", "CumulativeFlow", "Team", width=0)


def test_iterations_chart_image_rejects_bad_iterations_number():
    with pytest.raises(ValueError, match="iterations_number must be greater than 0"):
        get_iterations_chart_image("Velocity", "Team", iterations_number=0)


def test_chart_image_rejects_traversing_save_path():
    with pytest.raises(ValueError, match="must not traverse"):
        get_board_chart_image("Issues", "CumulativeFlow", "Team", save_path="../escape")
