# Desktop and connector responsibilities

| Component | Responsibility | Lifetime |
| --- | --- | --- |
| Installer in this kit | Build a bundle from explicit files and pass its absolute path, config and credentials to the local desktop API | Exits when Matric confirms installation |
| Matric desktop | Copy the package, retain its integrity hashes, protect instance settings and credentials, persist the camera binding and supervise enabled instances | Runs in the user's desktop session |
| Camera translator | Identify the configured device and resolve its RTSP/RTSPS source | One new process per operation |
| Optional media relay | Serve media when the upstream format needs conversion | A separate child of Matric while enabled |
| Matric capture engine | Connect to the resolved source, decode, reconnect, record and index media | Native camera lifecycle |

Installation and activation are separate operator actions. Each installation has a unique instance ID. Matric binds it to a stable camera ID on first admission. Locator changes within that instance preserve the camera binding. The package is copied at install time and checked before launch. Changing the original checkout or closing the installer leaves the installed snapshot intact. The selected Python interpreter and any OS media libraries must remain available.

A static direct source has no resident translator after registration. For a rotating source, Matric schedules a new short-lived resolver at the interval declared by the package or at half the reusable media URI lifetime returned by the translator, whichever comes first. Updating a lease retains the established RTSP session. A reconnect uses the latest accepted URI, including when the camera worker reconnects internally. This lets a recording span several URL renewals. Enable a relay only when a separate media server is required. Matric retries failed operations with increasing delays. Media bytes travel directly through the native camera path, or through the selected relay to that path.

The session owner chooses whether to start Matric after login using its native desktop-autostart command. The desktop registers one user-level entry on Windows or Linux. Enabled connectors resume when the workspace opens, including when the external data API is closed. The community kit installs no service and requires no Home Assistant runtime.

Installed code executes with the permissions of the user's OS account. Review the package and its origin before installation. A file hash detects changes to the snapshot and does not establish publisher identity. Secrets travel over local stdin and same-user IPC. The management API returns status and IDs. Keep credentials, URL query strings and raw device responses out of diagnostics.
