# Desktop acceptance record

## Native connector management

An installed Linux Matric desktop ran in a dedicated test profile. The three fixtures ran on loopback. Each package was installed disabled, then activated and admitted as a separate native camera. Each camera returned a decoded 640 × 480 JPEG. The exported Axis and ONVIF recordings decoded as H.264 video and AAC audio. The exported MJPEG recording decoded as H.264 video with no audio track.

The Axis instance had no resident relay or translator after admission. The MJPEG instance ran a separate supervised relay. A trace of the fixture recorded three different ONVIF locator leases used by the native RTSP client. Stopping all the fixtures interrupted all three fresh-frame requests. Restoring them recovered media under the same three camera IDs, and the earlier recordings remained accessible. All devices in this test were simulated.

A fresh graphical login session exercised the XDG autostart entry with the public data endpoint closed. Matric restarted the relay and native capture processes, consumed new ONVIF leases, and restored all three changing images and the previous recordings. Killing only the MJPEG relay caused Matric to replace it and restore video on the same camera ID. The three uninstallations left no test instances, camera admissions or connector workers. Disabling desktop autostart removed its XDG entry.

The packaged ONVIF translator also received a 60-second Media1 lease with no interval in its manifest. The native fixture observed successive renewals approximately 30 seconds apart. The public installed-desktop test was run from this checkout against a distinct loopback simulator. It installed and removed all three packages, received JPEGs of 9,784 bytes for Axis and ONVIF and 9,030 bytes for MJPEG, and restored the initial instance inventory. See the [public test procedure](testing.md).

## Windows installer baseline

An earlier commercial Windows MSI was downloaded, its digest checked against the signed release catalog, and the software installed and started inside an interactive Windows 11 Pro VM. In that build the one-shot path delivered an ONVIF JPEG. The desktop also exported an Axis recording with decodable H.264 and AAC and an MJPEG recording with H.264 only. These observations characterize the earlier installer and capture engine.

## Earlier one-shot registration tests

These tests used synthetic cameras and a real local Linux desktop. The desktop was isolated from the operator’s camera registry, credentials and network. A test recording contained generated shapes and a tone. The following results apply to these fixtures and software paths.

| Path exercised | Observed result |
| --- | --- |
| ONVIF Media1 → native RTSP | The public host selected a profile and registered one camera. The desktop returned a decoded JPEG and indexed a motion-triggered recording. The downloaded MP4 contained H.264 video and AAC audio. |
| Interrupted native capture | Stopping the simulator caused the fresh-frame request to fail. Starting it at the same address produced a new frame with the original camera ID. |
| Camera credential/locator refresh | A change to a query value on the same media source preserved the camera ID. Refresh was also exercised while paused, followed by successful capture on resume. |
| Axis VAPIX → native RTSP | The public connector selected the simulated named profile and its camera selector. The desktop returned a decoded frame. The camera was refreshed and removed. |
| HTTP multipart JPEG → community relay → desktop | The relay required RTSP authentication. Matrix returned a red frame, the upstream HTTP connection was interrupted, then the same Matrix camera returned a blue frame after recovery. |
| Existing v1 desktop without stdin mutations | An earlier, unmodified local build used the published same-user v1 endpoint for admission. The desktop returned a decoded JPEG. Locator replacement requires a newer build. |

Each test removed its own registration. The test inventory was empty afterwards. For the commands, fixtures and prerequisites see [the testing guide](testing.md). GitHub Actions runs the public kit, including Windows named pipes and the optional Windows/Linux relay. The installed-desktop acceptance test is run separately from public CI. None of these observations qualifies a physical camera model.
