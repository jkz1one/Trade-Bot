from __future__ import annotations

import json
import os
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Protocol


RedirectHandler = Callable[[str], Awaitable[None]]
CallbackHandler = Callable[[], Awaitable[Any]]


class ToolClient(Protocol):
    async def list_tools(self) -> list[dict[str, Any]]: ...

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class JsonOAuthStorage:
    """Persistent MCP OAuth storage with owner-only file permissions.

    The file is deliberately outside the repository by default. Both OAuth tokens and
    dynamic-registration client metadata are retained so subsequent connections can reuse
    the same authorization rather than registering a new client every run.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser()

    def _read(self) -> dict[str, Any]:
        try:
            return json.loads(self.path.read_text())
        except FileNotFoundError:
            return {}
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"OAuth storage is invalid JSON: {self.path}") from exc

    def _write(self, payload: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, tmp_name = tempfile.mkstemp(prefix=".oauth-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w") as handle:
                json.dump(payload, handle, separators=(",", ":"))
                # A rotated refresh token must not be acknowledged from page
                # cache alone. Fix the private mode even under a restrictive umask.
                os.fchmod(handle.fileno(), 0o600)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
            if os.name == "posix":
                directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)

    async def get_tokens(self):
        raw = self._read().get("tokens")
        if raw is None:
            return None
        from mcp.shared.auth import OAuthToken

        return OAuthToken.model_validate(raw)

    async def set_tokens(self, tokens) -> None:
        payload = self._read()
        payload["tokens"] = tokens.model_dump(mode="json")
        self._write(payload)

    async def get_client_info(self):
        raw = self._read().get("client_info")
        if raw is None:
            return None
        from mcp.shared.auth import OAuthClientInformationFull

        return OAuthClientInformationFull.model_validate(raw)

    async def set_client_info(self, client_info) -> None:
        payload = self._read()
        payload["client_info"] = client_info.model_dump(mode="json")
        self._write(payload)


class McpSdkToolClient:
    """Thin adapter over the official MCP Python SDK v2 client.

    Imports are lazy so the deterministic PAPER core and unit tests do not require the MCP
    dependency unless Robinhood integration is actually used.
    """

    def __init__(self, client: Any):
        self._client = client

    async def list_tools(self) -> list[dict[str, Any]]:
        tools, seen, cursor = [], set(), None
        for _ in range(8):
            result = await self._client.list_tools(**({"cursor": cursor} if cursor else {}))
            # Retain wire aliases, and never mistake the first page for the full inventory.
            tools.extend(tool.model_dump(mode="json", by_alias=True) for tool in result.tools)
            if len(tools) > 256:
                raise ValueError("Tool inventory exceeds bound")
            cursor = getattr(result, "next_cursor", None)
            if cursor is None:
                return tools
            if not isinstance(cursor, str) or not 0 < len(cursor) <= 4096 or cursor in seen:
                raise ValueError("Invalid or repeated tool inventory cursor")
            seen.add(cursor)
        raise ValueError("Tool inventory pagination exceeds bound")

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = await self._client.call_tool(name, arguments)
        if hasattr(result, "model_dump"):
            return result.model_dump(mode="json", by_alias=True)
        raise RuntimeError(f"Unexpected MCP result type for {name}: {type(result)!r}")


class RobinhoodMcpConnection:
    """Authenticated Streamable-HTTP connection to Robinhood Trading MCP.

    The OAuth provider performs discovery/PKCE/token refresh. This class does not know or
    store Robinhood credentials; it only persists OAuth tokens/client registration metadata.
    """

    def __init__(
        self,
        *,
        url: str,
        redirect_uri: str,
        oauth_storage_path: str | Path,
        redirect_handler: RedirectHandler,
        callback_handler: CallbackHandler,
    ):
        self.url = url
        self.redirect_uri = redirect_uri
        self.storage = JsonOAuthStorage(oauth_storage_path)
        self.redirect_handler = redirect_handler
        self.callback_handler = callback_handler
        self.connection_progress: Callable[[str], None] | None = None

    @asynccontextmanager
    async def client(self) -> AsyncIterator[ToolClient]:
        def note(stage):
            if self.connection_progress is not None:
                self.connection_progress(stage)

        # Keep local SDK loading distinct from opening the authenticated MCP
        # session. Fixed labels only; no URLs, tokens, headers or provider text.
        note("SDK_IMPORTS")
        try:
            import httpx2
            from mcp import Client
            from app.robinhood.oauth import RestartRefreshOAuthClientProvider
            from mcp.client.streamable_http import streamable_http_client
            from mcp.shared.auth import OAuthClientMetadata
            from pydantic import AnyUrl
        except ImportError as exc:
            raise RuntimeError(
                "Robinhood integration requires the MCP Python SDK v2 dependencies. "
                "Install the project dependencies before running schema discovery."
            ) from exc

        note("OAUTH_SETUP")
        oauth = RestartRefreshOAuthClientProvider(
            server_url=self.url,
            client_metadata=OAuthClientMetadata(
                client_name="Trade-Bot",
                redirect_uris=[AnyUrl(self.redirect_uri)],
            ),
            storage=self.storage,
            redirect_handler=self.redirect_handler,
            callback_handler=self.callback_handler,
        )
        async with httpx2.AsyncClient(auth=oauth, follow_redirects=True) as http_client:
            transport = streamable_http_client(
                self.url,
                http_client=http_client,
                # Robinhood currently returns HTTP 400 to MCP session DELETE. Closing the
                # HTTP client is sufficient; avoid a noisy non-fatal termination warning.
                terminate_on_close=False,
            )
            note("MCP_INITIALIZE")
            async with Client(transport) as client:
                yield McpSdkToolClient(client)
