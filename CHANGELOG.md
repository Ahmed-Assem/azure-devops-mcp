# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

## [1.0.0] - 2026-12-25

First official public release. Previous versions, including 2.1.0, were published only on TestPyPI.

### Breaking Changes
- Python 3.11 or later is now required; Python 3.10 is no longer supported.
- All MCP tool input schemas now set `additionalProperties: false`, so calls with unknown arguments are rejected during validation.
- `devops_pull_request_create_comment`: the optional `file_path` and `line_number` parameters no longer advertise `"default": null`; omit them instead of sending explicit `null` values.
- `devops_pull_request_delete_comment` and `devops_wiki_page_delete` no longer expose the non-standard `returnType: "void"` annotation.
- HTTP transport: Host/Origin protection is enabled by default for loopback-bound servers (requests with another `Host` are rejected with HTTP 421; another browser `Origin` with HTTP 403). Configure `--allowed-host` / `--allowed-origin` or `FASTMCP_HTTP_ALLOWED_HOSTS` / `FASTMCP_HTTP_ALLOWED_ORIGINS` behind a reverse proxy or tunnel.
- Streamable HTTP request bodies are limited to 4 MiB by default; larger requests receive HTTP 413.
- `--transport http` and `--transport streamable-http` are both accepted and normalized to FastMCP's `http` transport.

### Added
- Dashboard tools to create and delete project/team dashboards, inspect installed widget types, add any installed widget, and create a shared WIQL query with a graph widget.
- Separate shared-query and graph-widget create, update, and delete tools.
- `devops_dashboard_get` and `devops_dashboard_list` to read a single dashboard or list project/team dashboards.
- `devops_dashboard_update` and `devops_dashboard_replace_dashboards` to rename, reposition, or reorder dashboards.
- `devops_dashboard_widget_type_get` to read the metadata for one installed widget type.
- Generic widget tools for any widget type: `devops_dashboard_widgets_list`, `devops_dashboard_widget_get`, `devops_dashboard_widget_update`, `devops_dashboard_widget_replace`, `devops_dashboard_widget_delete`, `devops_dashboard_widgets_update`, and `devops_dashboard_widgets_replace`.
- Chart image tools: `devops_chart_board_image_get`, `devops_chart_iteration_image_get`, and `devops_chart_iterations_image_get` for board and iteration PNG charts.
- Work item tools: `devops_work_item_relations_get` (raw relations + resolved links) and `devops_work_item_history_get` (revision history).
- Repository/branch tools: `devops_repository_branches_list`, `devops_repository_branch_get`, `devops_repository_branch_create`, `devops_repository_tree_get`, `devops_repository_commit_history`, `devops_repository_commit_get`, and `devops_repository_compare_branches`. `devops_repository_item_content` now accepts `version_type` (commit/branch/tag).
- Pull request tools: `devops_pull_request_list`, `devops_pull_request_reviewers_list`, `devops_pull_request_statuses_list`, `devops_pull_request_changes`, and `devops_pull_request_link_work_item`.
- Build and pipeline tools (new `build_tools.py`): `devops_build_definitions_list`, `devops_build_queue`, `devops_build_get`, `devops_build_list`, `devops_build_logs_list`, `devops_build_log_get`, `devops_build_artifacts_list`, `devops_build_cancel`, `devops_pipeline_runs_list`, and `devops_pipeline_run_get`.
- Test tools (new `test_tools.py`, using the on-prem `_apis/test` service): `devops_test_runs_list`, `devops_test_run_get`, `devops_test_results_list` (with `failed_only`), `devops_test_attachments_list`, and `devops_test_attachment_get`.
- HTTP helpers now raise for non-success API responses instead of returning error payloads as successful tool results.
- Protocol-level integration tests covering STDIO, Streamable HTTP, custom paths, Host/Origin protection, and PAT/NTLM/OAuth authentication.

### Fixed
- Widget updates and replaces no longer send the individual widget `eTag` as an `If-Match` header, which Azure DevOps compared against the dashboard widget-list version and rejected with `409 Conflict`. Single-widget endpoints now version through the `eTag` body field while preserving the dashboard-level `eTag`.
- Bulk widget update/replace now send the dashboard widget-list version in the `eTag` request header (fetched automatically from the widgets GET when not supplied), fixing `400 Bad Request` responses.

### Changed
- Migrated from FastMCP 2.14.7 to FastMCP 4.2.11 (MCP SDK 2.x).
- HTTP deployment: added repeatable `--allowed-host` and `--allowed-origin` options for reverse-proxy/tunnel deployments; Host/Origin protection and the 4 MiB request limit are documented in the Getting Started guide.
- Runtime dependencies no longer include `authlib`, `fakeredis`, `redis`, `pydocket`, `burner-redis`, or `diskcache`; `cryptography` remains installed through `requests-ntlm` (and MCP's `pyjwt[crypto]`).
- Removed `FunctionTool` `.fn` unwrapping from tests and internal tool calls; FastMCP 4 tool decorators return the original function.
- The PyPI distribution name is now `azdo-mcp-server` (not yet published), because `azure-devops-mcp` on PyPI belongs to another project. The import package and `azure-devops-mcp` command are unchanged; `azdo-mcp-server` was added as a command alias.
- Renamed the project to `azure-devops-mcp` (package, console script, PyPI identifier, and manifest `name`) under the `Ahmed-Assem` GitHub account. Install/launch references change from `mcp-devops-onpremise` to `azure-devops-mcp`.

---

## [2.1.0] - 2026-09-07

### Added
- `devops_pull_request_write`: create or update pull requests, update reviewers, and cast the authenticated user's PR vote

### Changed
- tests: expanded focused coverage for `pull_request_tools.py` and `search_tools.py` to cover all project lines in both modules

### Fixed
- tests: changed the invalid `http\(s\)` regex literal to a raw string to remove the Python deprecation warning

---

## [2.0.1] - 2026-09-03

### Changed
- MCP Registry metadata: updated the listing title and concise description for Azure DevOps Server and TFS discovery

---

## [2.0.0] - 2026-07-21

### Added
- `devops_code_search`: search source code with repository, path, and branch filters
- `devops_work_item_search`: search work items with area, type, state, and assigned-to filters
- `devops_wiki_search`: search wiki pages with optional wiki filtering

### Changed
- wiki tools: derive the project from `DEVOPS_API_URL` and use `wiki_id`/`page_id` parameters
- `devops_wiki_page_get`: replace the URL-based `devops_wiki_page_get_by_url` interface

### Removed
- `devops_wiki_page_get_by_url`: replaced by `devops_wiki_page_get`

## [1.1.1] - 2026-06-18

### Fixed
- packaging: added the PyPI README ownership marker required by the official MCP Registry verification
- registry metadata: added a root `server.json` file using the current MCP Registry schema and field names

---

## [1.1.0] - 2026-06-16

### Added
- added CLI transport selection for `stdio`, `streamable-http`, and `http`, with configurable host, port, and optional path
- added validation of configuration: now fails fast at startup when `DEVOPS_API_URL` is missing/invalid or multiple auth modes are configured

### Fixed
- `_decode_json_response`: now handles Azure DevOps JSON responses with a UTF-8 BOM
- `_normalize_mcp_url`: HTTP client connections now target the FastMCP `/mcp` endpoint automatically

---

## [1.0.0-testpy] - 2026-06-15

TestPyPI-only release; superseded by the first official public `1.0.0` release.

### Added
- `devops_work_item_query_by_wiql`: execute a WIQL (Work Item Query Language) query and return matching work items, with automatic field resolution and batched item lookup (up to 200 results)

### Changed
- `shared.py`: extracted `DEVOPS_API_VERSION` constant to a single location in `shared.py`; all tool modules now import and use this constant
- `pyproject.toml`: updated development status classifier to `Production/Stable`

---

## [0.3.0] - 2026-06-07

### Added
- `devops_work_item_type_get`: get the definition of a work item type by name
- `devops_work_item_create`: create a new work item with typed fields and optional Html/Markdown format hint
- `devops_work_item_update`: update fields on an existing work item using JSON Patch (add/replace/remove)
- `devops_work_item_delete`: delete a work item by ID; soft-deletes to Recycle Bin by default, or permanently with `destroy=True` (requires project permission)
- `devops_work_item_undelete`: restore a soft-deleted work item from the Recycle Bin
- `devops_work_item_link_update`: add or remove a relation link between two work items (parent, child, related, successor, predecessor, etc.)
- `devops_work_item_artifact_link_update`: add or remove an artifact link (Pull Request, Build, Commit, Branch, Changeset, Versioned Item) on a work item
- `devops_work_item_comment_list`: list comments on a work item with configurable format and count
- `devops_work_item_comment_add`: add a comment to a work item
- `devops_work_item_comment_update`: update an existing comment on a work item
- `devops_work_item_comment_delete`: delete a comment from a work item

### Changed
- `devops_work_item_create`: default field format is Html (not Markdown); Markdown is opt-in per field
- `repository_tools.py`: moved private helpers to top of file for consistency

---

## [0.2.0] - 2026-06-02

### Changed
- `devops_work_item_get`: reworked to return a compact, focused object instead of the raw API response

### Added
- `devops_work_item_attachment_get`: new tool to download a work item attachment by GUID; returns base64-encoded content or saves to a local path

---

## [0.1.0] - 2026-05-14

### Added
- Initial release
- Pull request tools: get, list threads, list thread comments, create/reply/update/delete comment, update thread status
- Repository tools: list, get, commit changes, diff commits, item content, line-level content diff
- Work item tool: get by numeric ID (raw API response)
- Wiki tools: get by URL, create or update, update, delete
- NTLM, PAT, and OAuth Bearer token authentication
- GitHub Actions CI and PyPI publish workflows

[Unreleased]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v2.1.0...v1.0.0
[2.1.0]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v2.0.1...v2.1.0
[2.0.1]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v1.1.1...v2.0.0
[1.1.1]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v1.0.0...v1.1.0
[1.0.0-testpy]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v0.3.0...v1.0.0
[0.3.0]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Ahmed-Assem/azure-devops-mcp/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Ahmed-Assem/azure-devops-mcp/releases/tag/v0.1.0
