# Integration boundary

| Responsibility | Owner |
| --- | --- |
| Identify one configured camera, read supported profiles, authenticate to its control service, resolve a media URI | Selected connector process |
| Enforce message budgets and types, redact diagnostics, register or refresh an explicitly selected camera | Community host CLI |
| Adapt an incompatible wire format to a local RTSP source when necessary | Optional independently launched media relay |
| Connect to the resulting media source, decode, supervise capture, run analysis, index, record, store and serve events | Matrix desktop |
| Share fixtures, compatibility claims, release attestations and changes | This repository |

The public desktop API already admits LAN RTSP/RTSPS sources. This design uses that admission path and the OS-account-local `matric api` command. The additions to camera mutation input are bounded stdin JSON and replacement of the locator of the same camera. Older JSON argument forms continue to work in the desktop. The host selects the transport before its first mutation. A v1 desktop without JSON stdin accepts registration through its documented, same-user data endpoint. Newer versions accept the locator on CLI stdin, including credentials in query parameters. Only the newer version supports rotating a locator in place. A failed admission is never retried over a second transport.

A normal identification or resolution launches one connector, sends one request, reads one response and ends the process. A native RTSP camera sends media directly to Matrix. Frame bytes never pass through the host CLI. An HTTP-only camera can use a separate persistent relay, which serves the local RTSP endpoint while capture is required. Stopping the control process therefore has no effect on a direct stream. Stopping a relay interrupts its media.

Matrix owns its persistent camera identifier, admission policy and source credentials. A refresh operates on a supplied Matrix ID and can replace credentials or rotating query values for the same source. An incompatible change to host, path or identity-defining channel selectors is rejected. Registration never silently adopts an existing camera. Watch resolves periodically, refreshes only when the URI changes, and keeps the last successful value in memory. Matrix independently reconnects the media session. The operator supervises persistent relay and watch processes through their normal OS service mechanism when they must survive logout or reboot.

The desktop does not fetch community code or launch installed connectors. The host runs a selected local program without a shell; exported config and credentials are delivered in its stdin envelope. Its return URI must point to a numeric private or loopback address. A connector is ordinary executable code running with the privileges of its OS account. Use reviewed code and a least-privilege account for a persistent service. The SDK process boundary handles crashes, timeouts and malformed output. OS containment and package provenance are separate trust decisions. No inbound Matrix network service, cloud account, Home Assistant runtime, plugin loader or second recording engine is required.
