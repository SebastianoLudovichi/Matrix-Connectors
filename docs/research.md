# Reference cameras and protocol research

The Home Assistant Core checkout used for this review contains 61 `homeassistant/components/*/camera.py` files. Those files include weather images, recorders, doorbells and device protocols. The table describes the integrations relevant to this collection. The implementation in `connectors/` is original Python written against documented protocol operations. The repository contains no Home Assistant, vendor SDK, WSDL, camera capture, vendor firmware or vendor example code. [Home Assistant Core revision reviewed](https://github.com/home-assistant/core/tree/c512a71a2b1f133dbde36d55ae8b277feebb1f8a/homeassistant/components) · [Upstream Apache-2.0 license](https://github.com/home-assistant/core/blob/c512a71a2b1f133dbde36d55ae8b277feebb1f8a/LICENSE.md)

| Reference | What the upstream integration taught us | What the Matrix connector implements |
| --- | --- | --- |
| [ONVIF](https://github.com/home-assistant/core/blob/c512a71a2b1f133dbde36d55ae8b277feebb1f8a/homeassistant/components/onvif/device.py) | The device advertises its media service. A profile token selects an encoder and can be exchanged for an RTSP URI. | Addressed Media1 device identification, profile negotiation, clock-sensitive UsernameToken authentication and native RTSP handoff. |
| [Axis](https://github.com/home-assistant/core/blob/c512a71a2b1f133dbde36d55ae8b277feebb1f8a/homeassistant/components/axis/camera.py) | A named profile and a video-source selector can change what the same RTSP path delivers. | VAPIX identification, validation of an existing named profile and RTSP handoff. |
| [MJPEG IP Camera](https://github.com/home-assistant/core/blob/c512a71a2b1f133dbde36d55ae8b277feebb1f8a/homeassistant/components/mjpeg/camera.py) | Some cameras supply JPEG frames in a continuous HTTP response. Authentication and still-image URLs vary. | Read-only multipart acquisition and an optional authenticated loopback RTSP service for cameras offering this format only. |
| [Foscam](https://github.com/home-assistant/core/blob/c512a71a2b1f133dbde36d55ae8b277feebb1f8a/homeassistant/components/foscam/camera.py), [VIVOTEK](https://github.com/home-assistant/core/blob/c512a71a2b1f133dbde36d55ae8b277feebb1f8a/homeassistant/components/vivotek/camera.py) | Known ports and stream selectors can be sufficient to construct an RTSP URL. | Use native RTSP when the address is known. No separate adapter shipped for this use case. |
| [Reolink](https://github.com/home-assistant/core/blob/c512a71a2b1f133dbde36d55ae8b277feebb1f8a/homeassistant/components/reolink/camera.py), [Amcrest](https://github.com/home-assistant/core/blob/c512a71a2b1f133dbde36d55ae8b277feebb1f8a/homeassistant/components/amcrest/camera.py) | The recorder/channel, stream variant and firmware capabilities matter. The integrations delegate device details to `reolink-aio` and `amcrest`. | No vendor-specific implementation or model claim. An operator may test an advertised ONVIF Media1 service on individual hardware. |

The SDK, Axis, ONVIF and MJPEG protocol clients use the Python standard library. Optional upstream PyGObject, GStreamer, GStreamer RTSP Server and GStreamer plugins run from the operator’s installation. FFmpeg generates synthetic input during the optional media test. Upstream binaries and their licenses are managed through the respective distributions. Contributors who add copied source, fixtures, or a dependency must identify the upstream revision and license, retain required notices and include redistribution terms with any bundled material. [GStreamer licensing](https://gstreamer.freedesktop.org/documentation/frequently-asked-questions/licensing.html) · [PyGObject](https://pygobject.gnome.org/)

## Axis and ONVIF

Run from the extracted kit with Python 3.11+. Create a local JSON config containing the numeric LAN address, for example `{"host":"192.168.1.20","https":true,"port":443}`. An address must be supplied by the operator. These connectors perform identification at that address. They do not enumerate the LAN. Set `ca_file` to a trusted PEM CA file when the control service uses a private CA. The certificate must match the configured IP. HTTP sends no Axis/MJPEG Basic credentials. ONVIF can use WS-Security PasswordDigest over HTTP with explicit `"https":false`; HTTPS additionally protects the device response and authentication exchange. Match the device and host clocks for UsernameToken. Management HTTPS and the subsequent media transport are independent.

```bash
python -m matrix_connectors diagnose axis --config camera.json --user viewer
python -m matrix_connectors register onvif --config camera.json --user viewer --name "Workshop"
```

**Axis.** Use the Basic Device Information API supporting `getAllUnrestrictedProperties` version 1.2. A named `profile` additionally requires `list` on the Stream Profile API 1.0. Use a viewer account with stream access. `media_scheme` accepts `rtsp` (port 554 by default) or `rtsps` (port 322 by default). Configure `media_port` to match the device listener. The connector reads `audio=1` or `audio=0` from the selected profile, otherwise audio is unknown until media playback. The connector forwards an explicit numeric `camera` selector advertised by the profile. A profile name without a distinct channel can select another encoding of the same physical source. Register one active profile per physical source. [Basic device information](https://developer.axis.com/vapix/network-video/basic-device-information/) · [Stream profiles](https://developer.axis.com/vapix/network-video/stream-profiles/) · [Media URL parameters](https://developer.axis.com/vapix/network-video/video-streaming/)

**ONVIF.** Enable the device’s ONVIF service and grant a media-reading account. Supply `profile` to select an exact profile token. Without a token the connector prefers H.264, then the first profile with a video encoder. It reports whether that profile includes an audio encoder. The device and Media1 SOAP services must share a management origin. The resulting RTSP/RTSPS URI must use the configured numeric address. Reusable media URIs allow the engine to reconnect across restarts. Expiring, single-use and reboot-sensitive URIs are declined. Media2-only devices, HTTP Digest-only management endpoints, alternate hosts, WS-Discovery, PTZ and two-way audio are outside this implementation. Address-based IDs can change if the camera’s IP or management port changes. [ONVIF network specifications and WSDLs](https://www.onvif.org/profiles/specifications/) · [Media1 operations](https://github.com/onvif/specs/blob/development/wsdl/ver10/media/wsdl/media.wsdl)

## HTTP multipart JPEG relay

Start a separate relay process for an HTTP-only media source. Keep it running while Matrix uses the camera. It reads an explicit numeric LAN address, a relative `path`, and an optional camera credential from its private input. The upstream management settings are shared with the other reference connectors. An upstream HTTPS service can use Basic credentials over verified TLS. Plain HTTP is supported for anonymous cameras on a trusted LAN. Supply a path without secret query parameters. Each camera needs a free `relay_port` on this machine.

Example `camera.json` for an anonymous source on an isolated LAN:

```json
{"host":"192.168.1.21","https":false,"port":80,"path":"/video.mjpg","relay_port":8554}
```

Generate a unique token once per relay. Store the credential document outside the checkout, with read permissions restricted to the account running the relay. This Linux shell example creates a new file with owner-only permissions. The exclusive create fails if it already exists. `relay_token` must be a random 32–128 character base64url value; optionally add `username` and `password` for the upstream HTTPS camera in the credential store.

```bash
mkdir -p -m 700 "$HOME/.config/matrix-connectors"
(umask 077; cd "$HOME/.config/matrix-connectors" && python -c 'import json,secrets; f=open("relay-credentials.json","x"); json.dump({"relay_token":secrets.token_urlsafe(32)}, f); f.close()')
python -m connectors.mjpeg_relay --config camera.json < "$HOME/.config/matrix-connectors/relay-credentials.json"
```

In a second terminal, use the same configuration and credentials. Keep the credential document outside the repository for both commands.

```bash
python -m matrix_connectors diagnose mjpeg --config camera.json --credentials-stdin < "$HOME/.config/matrix-connectors/relay-credentials.json"
python -m matrix_connectors register mjpeg --name "Workshop" --config camera.json --credentials-stdin < "$HOME/.config/matrix-connectors/relay-credentials.json"
```

The connector probes the multipart source during identification. Resolution returns a stable loopback URL. The relay authenticates RTSP readers, uses TCP, shares the upstream connection across readers, and only fetches media when a reader requests it. Control messages on stderr report `listening`, `online`, `retrying` or `stopped`; retry delays range from 1 to 30 seconds. An upstream frame can be at most 4 MiB, buffering is limited to two queued frames in the GStreamer source, and the relay submits at most 15 frames per second. Four RTSP sessions can share this source. There is no audio track in multipart JPEG.

For Linux, use a matched system Python/PyGObject environment with GStreamer 1.20+, GstRtspServer typelibs and the Base/Good plugins. On Debian/Ubuntu the CI uses `python3-gi`, `gir1.2-gstreamer-1.0`, `gir1.2-gst-rtsp-server-1.0`, `gstreamer1.0-plugins-good` and `ffmpeg`. Use `/usr/bin/python3` for that test. On Windows a matching 64-bit Python, PyGObject, GStreamer typelibs, Base/Good plugins, and GstRtspServer must be discoverable from the same environment. Verify with `python -c "from connectors.mjpeg_relay import load_gst; load_gst()"`. Then run the media test with `MATRIX_TEST_MJPEG=1` in the environment. The mandatory decoded-media tests run on Linux and on Windows with MSYS2 UCRT64. See the Windows media job for the exact packages. [GStreamer installation on Windows](https://gstreamer.freedesktop.org/documentation/installing/on-windows.html) · [PyGObject installation](https://pygobject.gnome.org/getting_started.html)

The relay packetizes RFC 2435-compatible JPEG frames without decoding and re-encoding them. Baseline YUV 4:2:0/4:2:2 JPEG with standard Huffman tables is the target. For baseline cameras with optimized Huffman tables or incompatible chroma sampling, set `"normalize_jpeg":true`. This optional path decodes and re-encodes at the same size before RTP packetization and uses more CPU. Both paths cap width and height at 2040 pixels. Progressive JPEG remains unsupported. For a device already serving RTSP/RTSPS, use native playback. [RTP/JPEG](https://www.rfc-editor.org/rfc/rfc2435) · [GStreamer JPEG packetizer](https://gstreamer.freedesktop.org/documentation/rtp/rtpjpegpay.html)
