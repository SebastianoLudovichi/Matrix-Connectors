"""Register one camera through an enabled, same-user matric-ipc v1 endpoint."""

import asyncio
import os
import re
import socket
import stat
import struct
import sys
from pathlib import Path

from .protocol import LIMIT, ConnectorError, decode, encode, valid_text, validate_uri

TIMEOUT = 10


class LegacyError(ValueError):
    """The registration could not be confirmed. Do not retry it automatically."""


def _private_unix_endpoint(endpoint):
    path = Path(endpoint)
    if not path.is_absolute() or ".." in path.parts or "\x00" in endpoint:
        raise ValueError("invalid endpoint")
    for entry, kind in ((path.parent, stat.S_ISDIR), (path, stat.S_ISSOCK)):
        info = entry.lstat()
        if (
            not kind(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o077
        ):
            raise ValueError("endpoint must be private")


def _check_windows_peer(handle):
    """Compare TokenUser SIDs from the named-pipe server and the calling process."""
    import ctypes as c
    from ctypes import wintypes as w

    kernel = c.WinDLL("kernel32", use_last_error=True)
    security = c.WinDLL("advapi32", use_last_error=True)
    kernel.OpenProcess.restype = w.HANDLE

    def token_user(process):
        token = w.HANDLE()
        if not security.OpenProcessToken(
            process, 0x0008, c.byref(token)
        ):  # TOKEN_QUERY
            raise OSError("cannot inspect peer")
        try:
            size = w.DWORD()
            # TokenUser structures contain a SID pointer followed by the SID data.
            security.GetTokenInformation(token, 1, None, 0, c.byref(size))
            if not 0 < size.value <= 65536:
                raise OSError("invalid token information")
            info = c.create_string_buffer(size.value)
            if not security.GetTokenInformation(token, 1, info, size, c.byref(size)):
                raise OSError("cannot inspect token")
            return info
        finally:
            kernel.CloseHandle(token)

    pid = w.DWORD()
    if not kernel.GetNamedPipeServerProcessId(w.HANDLE(handle), c.byref(pid)):
        raise OSError("cannot identify pipe server")
    process = kernel.OpenProcess(
        0x1000, False, pid
    )  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        raise OSError("cannot inspect pipe server")
    try:
        peer = token_user(w.HANDLE(process))
        mine = token_user(w.HANDLE(-1))  # GetCurrentProcess pseudo-handle
        if not security.EqualSid(
            c.c_void_p.from_buffer(peer), c.c_void_p.from_buffer(mine)
        ):
            raise PermissionError("unexpected pipe server")
    finally:
        kernel.CloseHandle(w.HANDLE(process))


async def _exchange(endpoint, payload):
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader(limit=LIMIT - 1)
    protocol = asyncio.StreamReaderProtocol(reader)
    if os.name == "nt":
        if not re.fullmatch(
            r"\\\\\.\\pipe\\[a-z0-9_.-]{1,220}", endpoint, re.IGNORECASE | re.ASCII
        ):
            raise ValueError("expected a local named pipe")
        transport, _ = await loop.create_pipe_connection(lambda: protocol, endpoint)
    elif sys.platform.startswith("linux"):
        _private_unix_endpoint(endpoint)
        transport, _ = await loop.create_unix_connection(lambda: protocol, endpoint)
    else:
        raise ValueError("unsupported platform")
    try:
        if os.name == "nt":
            _check_windows_peer(transport.get_extra_info("pipe").fileno())
        else:
            peer = transport.get_extra_info("socket").getsockopt(
                socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("iII")
            )
            if struct.unpack("iII", peer)[1] != os.geteuid():
                raise PermissionError("unexpected socket peer")
        transport.write(payload)
        return decode(await reader.readuntil(b"\n"))
    finally:
        transport.abort()


def register_legacy(endpoint: str, data: dict) -> dict:
    """Send one bounded camera-add request to the endpoint reported by api status."""
    try:
        if (
            not isinstance(endpoint, str)
            or not isinstance(data, dict)
            or set(data) != {"name", "rtsp_url"}
        ):
            raise ValueError("invalid registration")
        if not valid_text(data["name"], 100):
            raise ValueError("invalid camera name")
        validate_uri(data["rtsp_url"])
        payload = encode({"op": "camera-add", "data": data})
        response = asyncio.run(asyncio.wait_for(_exchange(endpoint, payload), TIMEOUT))
        if (
            not isinstance(response, dict)
            or response.get("ok") is not True
            or not isinstance(response.get("data"), dict)
        ):
            raise ValueError("unexpected response")
        return response["data"]
    except (
        OSError,
        ValueError,
        ConnectorError,
        asyncio.IncompleteReadError,
        asyncio.LimitOverrunError,
    ):
        raise LegacyError(
            "Local IPC registration could not be confirmed. Check the camera list before retrying."
        ) from None
