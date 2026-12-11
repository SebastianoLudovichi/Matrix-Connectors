# Desktop acceptance record

The Windows and Linux tests below ran the commercial Matric application with simulated cameras. They cover application behavior with these sources. Physical camera models and microphone hardware still require separate qualification.

## Linux native connector management

The commercial Linux Matric desktop was built from its release target and run in a dedicated graphical test profile. The three fixtures ran on loopback. Each package was installed disabled, then activated and admitted as a separate native camera. Each camera returned a decoded 640 × 480 JPEG. The exported Axis and ONVIF recordings decoded as H.264 video and AAC audio. The exported MJPEG recording decoded as H.264 video with no audio track.

The Axis instance had no resident relay or translator after admission. The MJPEG instance ran a separate supervised relay. Stopping all the fixtures interrupted all three fresh-frame requests. Restoring them recovered media under the same three camera IDs, and the earlier recordings remained accessible. All devices in this test were simulated.

A fresh graphical login session exercised the XDG autostart entry with the public data endpoint closed. Matric restarted the relay and native capture processes, consumed new ONVIF leases, and restored all three changing images and the previous recordings. Killing only the MJPEG relay caused Matric to replace it and restore video on the same camera ID. The three uninstallations left no test instances, camera admissions or connector workers. Disabling desktop autostart removed its XDG entry.

The packaged ONVIF translator also received a 60-second Media1 lease with no interval in its manifest. The native fixture observed successive renewals 30.1 seconds apart. Across two further desktop restarts, renewals resumed while the data API was closed. The SOAP fixture checked each UsernameToken digest against the original synthetic password, and the camera ID and previous recording survived both restarts. The public installed-desktop test was run from this checkout against a distinct loopback simulator. It installed and removed all three packages, received JPEGs of 9,784 bytes for Axis and ONVIF and 9,030 bytes for MJPEG, and restored the initial instance inventory. See the [public test procedure](testing.md).

A KVM guest then exercised the release build against an ONVIF locator that changed every five seconds. An exported H.264/AAC recording spanned seven renewals and 31.53 seconds. The largest video timestamp gap was 0.03 seconds. The RTSP listener observed no new DESCRIBE during three consecutive renewals on the healthy connection. When the fixture interrupted that connection, Matric established a fresh session with the most recently issued URI and supplied a new frame.

The guest also performed an orderly full Linux reboot using a persistent ext4 profile. Matric and its workers finished shutting down before the kernel restarted. At the next test login, XDG launched Matric. The relay and an RTSP connection returned before the data API was opened. All three camera IDs matched the preceding boot, all three live images changed over time, and all three prior MP4s were downloaded and decoded again. After removing the instances and disabling login startup, the guest had an empty inventory. This test used the locally compiled commercial release binary and workers mounted read-only in the guest.

### Interrupted recording recovery

An additional test cut power to the Linux guest with recording active. On the pre-fix build, two recordings had complete staging files and empty destination directories. Recovery left the recordings pending, and their cameras supplied no new frame during a 360-second observation. The same preserved disk state was then booted with the corrected commercial build. All three cameras returned changing frames with the original IDs, ONVIF provided its first frame after 5.3 seconds, and earlier recordings were available again. A second independent copy of the interrupted disk recovered both previously pending clips under their original recording IDs. Both exported files decoded with video and audio (4.000 and 4.001 seconds respectively). The regression tests cover a valid staged clip with an empty destination, a nonempty competing destination and invalid staging data.

## Native management on Windows 11 Pro

In the interactive VM, Windows Installer upgraded the earlier installed commercial build and removed its old product registration. Using only the public kit, the test installed Axis, ONVIF and MJPEG into the new desktop, activated each instance, and read three native camera IDs. Matric exported decodable H.264/AAC recordings for Axis and ONVIF and video-only H.264 for MJPEG.

The default Axis handoff became idle after resolution. ONVIF scheduled short-lived control calls and the fixture verified the stored synthetic password on each request. MJPEG kept one relay child of Matric. After the original SDK and bundle directories were moved, the guest had no Codex process, installation client or visible terminal. Its fixture accepted six further authenticated renewals.

The ONVIF fixture rejected a superseded URI with RTSP 403. While new leases were issued, Matric continued to return distinct fresh JPEGs without reconnecting a healthy RTSP session. A subsequent outage stopped all three simulated sources. After their return Axis and ONVIF reconnected, and the MJPEG preview switched from red to blue. The same three IDs and recordings remained accessible. Closing and restarting Matric also restored the cameras while the public inspection API was still closed. The guest separately verified creation and removal of the opted-in Windows login entry.

### Commercial MSI verification

The final Matric 0.3.0 MSI has Windows Installer ProductVersion `19.208.7258`, size 888,890,284 bytes and SHA-256 `1a1d8b02a1c04fe4097814e0eb5e97441c2a87856700c9e2c00da861ce28edaa`. Windows Installer returned 0 and replaced the preceding product registration. The new application opened the saved Axis and ONVIF sources before the inspection API was enabled. Each original camera ID returned a fresh frame on this build, including the blue MJPEG fixture. The desktop exported all three pre-upgrade recordings and each decoded successfully. New captures on this build also decoded (Axis 56.77 s with AAC, ONVIF 17.62 s with AAC and MJPEG 17 s with video only). In Matric's graphical Calendar player, the generated target moved 280 pixels across four window captures after playback began.

The Windows guest downloaded all 888,890,284 bytes from the production site after the full OS restart. It verified the catalog's Ed25519 signature against the pinned active public key and compared the SHA-256 to the installer tested on that guest. The signed catalog contains only the Windows MSI. This Windows release uses the Ed25519 release catalog and has no Authenticode signature. [Official download page](https://matrixnpu.com/downloads/windows) · [Signed release catalog](https://matrixnpu.com/downloads/releases/matric/026e1162-d054-43bf-9663-7e81940fe940/release.json)

### Windows reboot, reconfiguration and removal

Windows completed a full reboot at 07:35:32 UTC on 11 December 2026. Following normal user sign-in, its startup entry launched Matric at 07:42:03 UTC. The lab's separate login task started the synthetic camera sources. Before opening the inspection API, the fixture had already received two MJPEG connections, two Axis opens and two ONVIF opens against a fresh lease with valid camera authentication. The user launched no application or connector after signing in. The guest had no Codex process, installation client or open terminal.

After the API was enabled for inspection, all three fresh JPEGs decoded. The original camera IDs matched and recordings from before the upgrade and reboot remained available. Terminating only the supervised MJPEG child caused Matric to start a replacement process on the same port. The native camera returned a new red frame in place of the previous blue frame with the same ID.

A separate ONVIF instance was installed, enabled, disabled and reconfigured to select the explicit `main` profile. The public client sent the full configuration over standard input and omitted the `secrets` field. On reactivation, the fixture validated the digest using the original camera password. A fresh frame was available under the same native camera and connector instance IDs.

All four instances were removed through the native API. The instance inventory was empty, their private directories were gone and the relay port was closed. The six sampled recordings remained available, consistent with Matric's retention of camera history. The test removed its simulator, temporary credentials, login task and tools, and restored the original desktop autostart and inspection API preferences.

## Windows installer baseline

An earlier commercial Windows MSI was downloaded, its digest checked against the signed release catalog, and the software installed and started inside an interactive Windows 11 Pro VM. In that build the one-shot path delivered an ONVIF JPEG. The desktop exported decodable ONVIF and Axis recordings with H.264 and AAC, and an MJPEG recording with H.264 only. These observations characterize the earlier installer and capture engine.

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
