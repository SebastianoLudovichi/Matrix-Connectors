# Diagnosis

| Observation | How to narrow it down |
| --- | --- |
| `doctor` reports desktop_running false | Start the intended desktop instance under the same OS account. Check the actual CLI path with `--matric`. |
| Desktop running, api_enabled false | The desktop session owner can run `matric api enable`. |
| `config` | Check types, numeric private address, profile, service port and CA path. Put secrets in the credential prompt or private stdin. |
| `auth` | Check the device's reader role and enabled vendor service. For ONVIF UsernameToken verify that the device clock is correct. |
| `unavailable` | Check connectivity to this device, control-service port, TLS trust chain/IP certificate and power. |
| `unsupported` | Check protocol generation, enabled video profile, reusable URI and local address. See the device-specific notes. |
| `protocol` | Run schema and fixture tests, check stdout is one bounded JSON line and ensure the connector finishes. |
| Registration fails after diagnosis | Check `matric api help` for the v1 camera-add command, `doctor`, and existing cameras. Run the connector as the desktop OS user. Locator refresh requires the updated desktop. A duplicate admission, mistaken ID or changed source identity can be rejected. |
| Registered, no image | Check camera power, media port, RTP over TCP, video codec, credentials on the media service, and whether the camera is paused. Try `matric api frame CAMERA_ID NEW_FILE.jpg`. |
| No audio | Compare the advertised profile with a decoded sample. Unknown means the service did not supply enough information. An MJPEG source supplies video only. |
| Lost connection | Restore the source at the same endpoint and wait for the native capture retry. Use `watch` for rotating locators; keep your relay running for bridged media. |

The host drops extension stderr and never prints arbitrary native error messages. Diagnostic output is designed to be shared after checking device names and camera IDs. Use a synthetic reproduction for a public issue.
