"""Protocol-level integration tests for the MCP server transports and auth.

These tests start the installed console command as a real subprocess and talk to
it over STDIO or Streamable HTTP. Azure DevOps is replaced by a small local HTTP
server so the tests work without real infrastructure.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version as distribution_version
from pathlib import Path

import pytest
import requests
import spnego
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

import mcp_devops

EXPECTED_TOOL_COUNT = 91
REPOSITORIES_URL_MARKER = "/_apis/git/repositories"
REPOSITORIES_PAYLOAD = {
    "count": 2,
    "value": [
        {"id": "repo-1", "name": "Repo One"},
        {"id": "repo-2", "name": "Repo Two"},
    ],
}


def _server_command() -> str:
    command = shutil.which("azure-devops-mcp") or shutil.which("azdo-mcp-server")
    assert command, "azure-devops-mcp console script is not installed in the test environment"
    return command


class _FakeDevOpsHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):  # noqa: A002 - BaseHTTPRequestHandler signature
        pass

    def _send(self, status: int, body: bytes = b"", headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _handle_ntlm(self, auth: str) -> bool:
        if not auth.startswith("NTLM "):
            self._send(401, headers={"WWW-Authenticate": "NTLM"})
            return False

        token = base64.b64decode(auth[5:])
        if not hasattr(self, "_ntlm_context"):
            self._ntlm_context = spnego.server(protocol="ntlm", options=spnego.NegotiateOptions.use_ntlm)
            challenge = self._ntlm_context.step(token)
            encoded = base64.b64encode(challenge).decode("ascii")
            self._send(401, headers={"WWW-Authenticate": f"NTLM {encoded}"})
            return False

        self._ntlm_context.step(token)
        if not self._ntlm_context.complete:
            self._send(401, headers={"WWW-Authenticate": "NTLM"})
            return False
        return True

    def do_GET(self):
        auth = self.headers.get("Authorization", "")
        self.server.auth_headers.append(auth)
        if self.server.require_ntlm and not self._handle_ntlm(auth):
            return

        if self.path.split("?", 1)[0].endswith(REPOSITORIES_URL_MARKER):
            body = json.dumps(REPOSITORIES_PAYLOAD).encode("utf-8")
            self._send(200, body)
        else:
            self._send(404, json.dumps({"message": "not found"}).encode("utf-8"))


class _FakeDevOpsServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, require_ntlm: bool = False):
        super().__init__(("127.0.0.1", 0), _FakeDevOpsHandler)
        self.require_ntlm = require_ntlm
        self.auth_headers: list[str] = []


@pytest.fixture()
def fake_devops():
    servers: list[_FakeDevOpsServer] = []

    def start(require_ntlm: bool = False) -> _FakeDevOpsServer:
        server = _FakeDevOpsServer(require_ntlm=require_ntlm)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return server

    yield start

    for server in servers:
        server.shutdown()
        server.server_close()


def _api_url(server: _FakeDevOpsServer) -> str:
    port = server.server_address[1]
    return f"http://127.0.0.1:{port}/org/project"


def _server_env(api_url: str, **credentials: str) -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DEVOPS_", "FASTMCP_"))
        and key not in {"MCP_TRANSPORT", "MCP_HOST", "MCP_PORT", "MCP_PATH", "NTLM_USER_FILE"}
    }
    env["DEVOPS_API_URL"] = api_url
    env.update(credentials)
    return env


@contextlib.asynccontextmanager
async def _stdio_client(env: dict[str, str]):
    transport = StdioTransport(command=_server_command(), args=[], env=env)
    async with Client(transport) as client:
        yield client


def _tool_json(result) -> dict:
    for item in result.content:
        text = getattr(item, "text", None)
        if text:
            try:
                return json.loads(text)
            except ValueError:
                continue
    data = result.structured_content
    if isinstance(data, dict) and set(data) == {"result"}:
        return data["result"]
    return data


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextlib.contextmanager
def _running_http_server(
    tmp_path: Path,
    env: dict[str, str],
    *,
    transport: str = "http",
    path: str | None = None,
    extra_args: tuple[str, ...] = (),
):
    port = _free_port()
    command = [
        _server_command(),
        "--transport",
        transport,
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    if path:
        command += ["--path", path]
    command += list(extra_args)

    log_path = tmp_path / "mcp-server.log"
    with open(log_path, "wb") as log_file:
        process = subprocess.Popen(command, env=env, stdout=log_file, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    output = log_path.read_text(encoding="utf-8", errors="replace")
                    raise AssertionError(f"MCP server exited with {process.returncode}:\n{output}")
                with socket.socket() as sock:
                    sock.settimeout(0.2)
                    if sock.connect_ex(("127.0.0.1", port)) == 0:
                        break
                time.sleep(0.1)
            else:
                output = log_path.read_text(encoding="utf-8", errors="replace")
                raise AssertionError(f"MCP server did not start in time:\n{output}")
            yield port
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)


@pytest.mark.asyncio
async def test_stdio_initialization_tools_list_read_only_and_pat(fake_devops):
    devops = fake_devops()
    env = _server_env(_api_url(devops), DEVOPS_PAT="test-pat")

    async with _stdio_client(env) as client:
        tools = await client.list_tools()
        assert len(tools) == EXPECTED_TOOL_COUNT
        assert "devops_repository_list" in {tool.name for tool in tools}

        result = await client.call_tool("devops_repository_list", {})
        assert not result.is_error
        data = _tool_json(result)
        assert [repo["name"] for repo in data["value"]] == ["Repo One", "Repo Two"]

    expected = "Basic " + base64.b64encode(b":test-pat").decode("ascii")
    assert devops.auth_headers[-1] == expected


@pytest.mark.asyncio
async def test_tool_error_is_returned_as_error_result(fake_devops):
    devops = fake_devops()
    env = _server_env(_api_url(devops), DEVOPS_PAT="test-pat")

    async with _stdio_client(env) as client:
        result = await client.call_tool(
            "devops_repository_commit_changes",
            {"repository_id": "repo-1", "commit_id": "not-a-sha"},
            raise_on_error=False,
        )

    assert result.is_error is True
    text = "".join(getattr(item, "text", "") for item in result.content)
    assert "Invalid commit SHA" in text


@pytest.mark.asyncio
async def test_oauth_bearer_authentication(fake_devops):
    devops = fake_devops()
    env = _server_env(_api_url(devops), DEVOPS_TOKEN="oauth-token-123")

    async with _stdio_client(env) as client:
        result = await client.call_tool("devops_repository_list", {})

    assert not result.is_error
    assert devops.auth_headers[-1] == "Bearer oauth-token-123"


@pytest.mark.asyncio
async def test_ntlm_authentication(fake_devops, tmp_path, monkeypatch):
    user_file = tmp_path / "ntlm-users.txt"
    user_file.write_text("DOMAIN:user:pass\n", encoding="utf-8")
    monkeypatch.setenv("NTLM_USER_FILE", str(user_file))

    devops = fake_devops(require_ntlm=True)
    env = _server_env(
        _api_url(devops),
        DEVOPS_AUTH_METHOD="ntlm",
        DEVOPS_USERNAME="DOMAIN\\user",
        DEVOPS_PASSWORD="pass",
    )

    async with _stdio_client(env) as client:
        result = await client.call_tool("devops_repository_list", {})

    assert not result.is_error
    ntlm_headers = [header for header in devops.auth_headers if header.startswith("NTLM ")]
    assert len(ntlm_headers) >= 2


@pytest.mark.asyncio
async def test_streamable_http_modes_and_custom_path(fake_devops, tmp_path):
    devops = fake_devops()
    env = _server_env(_api_url(devops), DEVOPS_PAT="test-pat")

    with _running_http_server(tmp_path, env, transport="http") as port:
        url = f"http://127.0.0.1:{port}/mcp"
        for mode in ("auto", "legacy"):
            async with Client(url, mode=mode) as client:
                tools = await client.list_tools()
                assert len(tools) == EXPECTED_TOOL_COUNT
                result = await client.call_tool("devops_repository_list", {})
                assert not result.is_error
                assert [repo["name"] for repo in _tool_json(result)["value"]] == ["Repo One", "Repo Two"]

    with _running_http_server(tmp_path, env, transport="streamable-http", path="/custom-mcp") as port:
        async with Client(f"http://127.0.0.1:{port}/custom-mcp") as client:
            tools = await client.list_tools()
            assert len(tools) == EXPECTED_TOOL_COUNT


def _post_mcp(port: int, *, host: str | None = None, origin: str | None = None) -> requests.Response:
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if host:
        headers["Host"] = host
    if origin:
        headers["Origin"] = origin
    return requests.post(
        f"http://127.0.0.1:{port}/mcp",
        headers=headers,
        data=b"{}",
        timeout=10,
    )


def test_http_host_origin_protection(fake_devops, tmp_path):
    devops = fake_devops()
    env = _server_env(_api_url(devops), DEVOPS_PAT="test-pat")
    local = "127.0.0.1"
    local_origin = "http://127.0.0.1"

    with _running_http_server(tmp_path, env, transport="http") as port:
        assert _post_mcp(port, host="evil.example", origin=local_origin).status_code == 421
        assert _post_mcp(port, host=local, origin="http://evil.example").status_code == 403

    with _running_http_server(
        tmp_path,
        env,
        transport="http",
        extra_args=("--allowed-host", "public.example", "--allowed-origin", "http://allowed.example"),
    ) as port:
        allowed = _post_mcp(port, host="public.example", origin="http://allowed.example")
        assert allowed.status_code not in {403, 421}
        assert _post_mcp(port, host="public.example", origin="http://evil.example").status_code == 403


def test_version_metadata_and_console_commands_consistent():
    assert mcp_devops.__version__ == distribution_version("azdo-mcp-server")

    for name in ("azure-devops-mcp", "azdo-mcp-server"):
        command = shutil.which(name)
        assert command, f"{name} console script is not installed in the test environment"
        result = subprocess.run([command, "--version"], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0
        assert result.stdout.strip() == mcp_devops.__version__


@pytest.mark.asyncio
async def test_fastmcp4_schema_and_annotation_contract():
    from mcp_devops.shared import mcp

    async with Client(mcp) as client:
        tools = await client.list_tools()

    assert len(tools) == EXPECTED_TOOL_COUNT
    by_name = {tool.name: tool for tool in tools}
    for tool in tools:
        assert tool.input_schema.get("additionalProperties") is False, tool.name

    comment_tool = by_name["devops_pull_request_create_comment"]
    comment_schema = comment_tool.input_schema
    for parameter in ("file_path", "line_number"):
        assert "default" not in comment_schema["properties"][parameter]
        assert parameter not in comment_schema["required"]

    for name in ("devops_pull_request_delete_comment", "devops_wiki_page_delete"):
        annotations = by_name[name].annotations
        dumped = annotations.model_dump(exclude_none=True) if annotations is not None else {}
        assert "returnType" not in dumped
        assert "return_type" not in dumped


@pytest.mark.asyncio
async def test_fastmcp4_rejects_unknown_arguments_and_explicit_nulls():
    from mcp_devops.shared import mcp

    async with Client(mcp) as client:
        unknown = await client.call_tool("devops_repository_list", {"unexpected": True}, raise_on_error=False)
        assert unknown.is_error is True
        unknown_text = "".join(getattr(item, "text", "") for item in unknown.content)
        assert "unexpected" in unknown_text

        null_comment = await client.call_tool(
            "devops_pull_request_create_comment",
            {
                "repository_id": "repo-1",
                "pull_request_id": 1,
                "comment_content": "hello",
                "file_path": None,
                "line_number": None,
            },
            raise_on_error=False,
        )
        assert null_comment.is_error is True
        null_text = "".join(getattr(item, "text", "") for item in null_comment.content)
        assert "file_path" in null_text
        assert "line_number" in null_text
