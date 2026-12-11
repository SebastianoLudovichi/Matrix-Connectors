# Conformance and camera lab

Run from the root of a clone or the extracted kit. Python 3.11+ suffices for host, wire and reference control-plane tests.

```console
python -m matrix_connectors check
python -m unittest discover -s tests -v
```

The SDK tests exercise real child processes as well as malformed messages, oversized replies, timeout, credential redaction and Matrix camera mutation arguments. Reference tests use synthetic HTTP/SOAP responses and known fixture data. The independent Draft 2020-12 validation runs with `python tools/check_contract.py` when the development validator is installed. See the [CI guide](releasing.md).

## Reproduce a complete media path

On Linux use the system Python with PyGObject, the GStreamer RTSP server typelib, GStreamer tools and the base/good/bad/ugly/libav plugins. The CI camera job gives the Ubuntu package names. The independent smoke starts on ephemeral loopback ports, negotiates the ONVIF video/audio stream and decodes both tracks. It also negotiates the VAPIX `Lab` profile, checks its `camera=1` selector and decodes video from the resulting Axis media URL.

```console
/usr/bin/python3 tools/simulate.py --smoke
```

To use the installed desktop, start the persistent fixture. It prints a local ONVIF configuration. The default ports are 18080 for control and 18554 for RTSP. Neither listener is exposed on the LAN.

```console
/usr/bin/python3 tools/simulate.py
```

For the Axis fixture on these default ports, save `{"host":"127.0.0.1","https":false,"port":18080,"media_port":18554,"profile":"Lab"}` as `local/axis-lab.json` and run `python -m matrix_connectors diagnose axis --config local/axis-lab.json`. This exercises the same API and selector as `--smoke`. To exercise the Axis source in a dedicated test desktop with its local API enabled, run `python -m matrix_connectors register axis --name "Axis lab" --config local/axis-lab.json`, then `matric api frame CAMERA_ID axis-frame.jpg` using the returned ID. Remove the registration with `matric api camera-remove CAMERA_ID`.

In a separate terminal with a **dedicated Matrix test profile**, start Matrix and enable the local API. Verify it is the intended instance. Then run:

```console
matric api status
matric api enable
python tools/e2e.py --matric matric
```

The script verifies the synthetic device identity, registers it, obtains a fresh JPEG, refreshes the same camera on supporting versions and removes its own test registration even on failure. A duplicate admission fails. Native automatic monitoring may produce recordings in the test profile. The script deliberately leaves retention under the desktop's control.

To check interruptions or audio manually, use the README's register command and save its returned ID. Stop the simulator, wait for Matrix to reject a stale image, and restart it on the same ports. Read a fresh frame without registering again. Use `matric api recordings`, `matric api media RECORDING_ID NEW_FILE.mp4`, and a media inspector to verify the resulting tracks. Remove that single test camera when done. A motion-triggered recording can already be active when a manual recording is requested.

The standard Windows/Linux CI jobs exercise the host, separate connector processes and distribution on both systems. Dedicated Windows and Linux jobs decode the MJPEG relay and check recovery. The Linux lab also decodes the ONVIF and VAPIX media fixtures. A model claim needs a separate hardware report covering authentication, live video, audio (if available), interruption, reconnection and recording on the specified platform.


## Test an installed instance

Start `python tools/simulate.py --rotate --mjpeg` under a Python with the media lab dependencies. The HTTP control and media ports are printed at startup. Use the Axis and ONVIF configs above and set the MJPEG upstream path to `/mjpeg`. To run a bounded installation test against a dedicated desktop, start the simulator and then run `python tools/e2e.py --installed --matric matric --python PATH_TO_GSTREAMER_PYTHON` with its local API enabled. It installs each package disabled, enables it, checks its native JPEG and relay state, disables it, then removes only that test instance. For restart, recordings and outage qualification, keep the packages installed for the following longer test.

Create three separate packages, leaving the ONVIF interval unset to exercise the automatic half-life renewal of its 60-second fixture lease. Follow the [installation guide](demarrage.md) for each. Inspect the disabled state before activation, then obtain three native camera IDs and fresh JPEGs.

Download and decode a recording with the native recording and media commands. Check an audio track for Axis/ONVIF and a silent MJPEG video. Keep camera and recording IDs for comparisons. Stop the fixture, observe the interruption, restart on the original ports, then check fresh frames and the earlier recording. Terminate the relay alone and check that Matric replaces it. Close the installing terminal, restart Matric, then test a full OS reboot and normal login with desktop autostart enabled. Verify each ID, new media and the previously downloaded recording. Disable and uninstall each test instance and restore the original autostart setting. Record the OS, desktop version, source type and actual observations. Public CI exercises the packaging contract and real media libraries. Record installed-desktop and physical-camera observations separately.
