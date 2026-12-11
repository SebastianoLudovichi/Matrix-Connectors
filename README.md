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

Use Python 3.11+ and an installed desktop whose `matric api help` includes `connector-install`. Run the desktop and installer under the same OS account. Axis and ONVIF use the standard library. The optional MJPEG relay requires a Python interpreter with PyGObject and GStreamer RTSP Server. Home Assistant is optional and independent.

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
python tools/bundle.py onvif local/onvif-package
python -m matrix_connectors install local/onvif-package --config local/onvif.json --user camera-reader --name Entrance
```

Use the returned instance ID to activate the reviewed package. Read the camera ID from its status once ready.

```console
matric api connector-enable INSTANCE
matric api connector INSTANCE
matric api desktop-autostart on
```

The last command opts into starting Matric at login. The terminal can close after activation. Static RTSP uses no resident translator. Matric renews a finite media lease at half-life. A rotating source without a declared lifetime can use `--refresh-seconds N` at bundle creation. Matric starts and supervises the MJPEG relay when that connector is enabled. See the [installation and removal guide](docs/demarrage.md), [package contract](docs/protocol.md) and [runtime diagnostics](docs/diagnostics.md). Older desktops support the one-shot `register` command. Persistent connector operation requires the native manager.

## Develop a connector with Codex

1. Read [AGENTS.md](AGENTS.md) and [the process protocol](docs/protocol.md). Start with [the runnable template](examples/template.py). Give the assistant the device model, firmware, documented API and a sanitized fixture.
2. Implement identification and media resolution in a separate process. Add fixture tests and an entry in `compatibility.json`.
3. Run the [conformance and camera lab](docs/testing.md). Resolve errors with the [diagnostic guide](docs/diagnostics.md).
4. Try the connector against your installation and the physical device. Record what you observed, including audio and recovery.
5. Open a pull request following [CONTRIBUTING.md](CONTRIBUTING.md). Automated tests use synthetic cameras. Hardware evidence has its own review.

The SDK and reference connectors run independently of Home Assistant. This repository contains the public kit, licensed under Apache-2.0. The [architecture notes](docs/architecture.md) explain the desktop boundary.
