# Matrix Connectors

Community camera adapters for Matrix. Run them on the same machine as the desktop application. A connector identifies a device and delivers an RTSP or RTSPS source. Matrix opens that source with its normal camera pipeline and owns analysis, events, recordings and storage.

Already have a working local RTSP URL? Add it directly in Matrix. Use this kit when the camera needs a vendor API, ONVIF profile negotiation or a bridge from HTTP multipart JPEG.

| Connector | What it adds | Evidence |
| --- | --- | --- |
| `axis` | Identifies a VAPIX camera and resolves its named stream profile | Synthetic control API |
| `onvif` | Selects a Media1 profile and requests its stream URI | Synthetic SOAP device with decoded RTSP video and audio |
| `mjpeg` | Makes an HTTP multipart JPEG source available to Matrix through a local RTSP service | See the compatibility registry and relay tests |

The [desktop acceptance record](docs/desktop-validation.md) describes the simulated media observed in Matrix. See [device settings and source research](docs/research.md), the [compatibility registry](compatibility.json) and the [French quick start](docs/demarrage.md). No physical model is certified by these fixture results.

## Try a camera

Requirements for the core kit are Python 3.11 or newer and an installed local Matrix desktop with the `matric` command. Identification and diagnostics work on their own. Registration works with the local matric-ipc v1 API. The host selects native JSON stdin when available, or the existing same-user IPC endpoint on older v1 desktops. Credentials travel through private local IPC. Refreshing a rotating locator requires a desktop with the source-update extension. The optional MJPEG relay and the media lab have separate GStreamer dependencies.

Clone or extract the kit, open a terminal in its root, and run:

```console
python -m matrix_connectors check
python -m matrix_connectors list
```

Create `local/onvif.json` in an untracked local directory. Replace the example address with the numeric LAN address of your own camera. HTTPS certificate verification is enabled by default. Use its trusted CA and a certificate valid for that IP.

```json
{"host":"192.168.1.40","https":true,"profile":"main"}
```

```console
python -m matrix_connectors diagnose onvif --config local/onvif.json --user camera-reader
matric api enable
python -m matrix_connectors doctor
python -m matrix_connectors register onvif --config local/onvif.json --user camera-reader --name "Entrance"
```

Each command with `--user` prompts for a password. Registration returns a Matrix camera ID. Keep it for future operations and wait for a picture in the desktop. When a provider changes its credentials or issues fresh URLs, run `refresh` or `watch` against this same ID. To remove a registration explicitly, run `matric api camera-remove CAMERA_ID`. Closing access with `matric api disable` also closes other active API transfers for this desktop session.

## Develop a connector with Codex

1. Read [AGENTS.md](AGENTS.md) and [the process protocol](docs/protocol.md). Start with [the runnable template](examples/template.py). Give the assistant the device model, firmware, documented API and a sanitized fixture.
2. Implement identification and media resolution in a separate process. Add fixture tests and an entry in `compatibility.json`.
3. Run the [conformance and camera lab](docs/testing.md). Resolve errors with the [diagnostic guide](docs/diagnostics.md).
4. Try the connector against your installation and the physical device. Record what you observed, including audio and recovery.
5. Open a pull request following [CONTRIBUTING.md](CONTRIBUTING.md). Automated tests use synthetic cameras. Hardware evidence has its own review.

The SDK and reference connectors run independently of Home Assistant. This repository contains the public kit, licensed under Apache-2.0. The [architecture notes](docs/architecture.md) explain the desktop boundary.
