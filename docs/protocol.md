# Camera connector process protocol v1

A host launches one explicitly selected executable per operation. The executable reads one UTF-8 JSON object followed by LF from stdin; the host closes stdin after the request. It writes exactly one JSON object followed by LF on stdout and exits. The budget is 16,384 bytes including LF in each direction. Bytes, logs and banners on stdout beyond the response invalidate it. JSON object keys are unique. The host discards stderr and starts bundled connectors with an environment limited to path, temporary directory, locale and Windows system location. Credentials belong in the request's secrets object. External programs can implement this contract in any language and be selected with `--exec ABSOLUTE_PATH`.

```json
{"version":1,"op":"identify","config":{"host":"192.168.1.40"},"secrets":{}}
```

| Operation | Successful result fields |
| --- | --- |
| `identify` | `id`, `manufacturer`, `model` are nonempty printable strings of at most 256 characters. The identity is local to that connector/configuration. |
| `resolve` | `uri` is an ASCII RTSP/RTSPS locator of at most 2048 characters on a numeric LAN or loopback address. Percent-encode URI credentials. `profile` is a nonempty printable label of at most 256 characters. `video` is true. `audio` is true, false or null for unknown. |

```json
{"version":1,"ok":true,"result":{"id":"fixture-1","manufacturer":"Example","model":"Fixture"}}
{"version":1,"ok":true,"result":{"uri":"rtsp://127.0.0.1:8554/demo","video":true,"audio":null,"profile":"demo"}}
{"version":1,"ok":false,"error":"auth"}
```

Each line above illustrates a separate response. A handled error exits with status zero and the failure envelope. A nonzero status, unrecognized response or invalid encoding is a process failure. The diagnostic CLI allows 25 seconds and the installed desktop allows 30 seconds per control operation. Discovery in the reference connectors identifies the single address the operator supplies. Configure supported codecs and profile on the camera. A reported audio capability describes an advertised track; inspect a recording or decode audio to confirm it works.

Errors are `config` for invalid settings, `auth` for access refusal, `unavailable` for transient service/network failure, `unsupported` for an unsupported device, profile or version, and `protocol` for a malformed message or unexpected reply. Error payloads contain only the code. The SDK validates structure, semantics, and the operation-specific result, including the host and the output size. Add optional response fields within v1; the host ignores unknown result fields. Incompatible changes need an explicitly negotiated new major version. The package release version evolves independently. The machine-readable envelopes are in [contracts/v1.json](../contracts/v1.json).

The public Python helper is `from matrix_connectors import ConnectorError, serve`. Pass `serve` a handler accepting `(operation, config, secrets)` and returning a result dict. Signal handled failures by raising `ConnectorError(code)`. The [template](../examples/template.py) implements both operations. A suitable media relay can be authored independently as long as the resolved endpoint remains available after the control process exits.


## Installed packages

Place `manifest.json` at the package root. See [the manifest schema](../contracts/package-v1.json) and [runnable template manifest](../examples/manifest.json). Build the template from the checkout with `python tools/bundle.py examples/manifest.json local/template --source-root .`. For an independent translator, place its manifest alongside its own sources, then run `python tools/bundle.py PATH/manifest.json NEW_DIRECTORY`. The builder copies only listed files. Use `{"fixture":true}` as the template config. It resolves a known loopback source and requires a running RTSP fixture at that address for media. For a registry connector, `python tools/bundle.py CONNECTOR NEW_DIRECTORY` prepares the directory automatically.

| Field | Contract |
| --- | --- |
| `id`, `version` | Package family ID, then manifest version 1. Each installation receives its own independent instance ID. |
| `runtime`, `entrypoint` | `python` runs the listed .py as a module in an isolated interpreter from its installed snapshot. `executable` launches the listed program directly. Supply a compatible executable (.exe on Windows) for the target OS. |
| `files` | Explicit package-relative forward-slash paths, including both entrypoints and their imports/resources. Up to 128 regular files, 16 MiB each, 64 MiB total. Use portable ASCII names, at most 12 components and 240 characters. Paths must be unique ignoring case. Links, reserved device names, hidden components, traversal and the manifest itself are excluded. |
| `refresh_seconds` | Optional integer from 5 through 86400. Choose an interval shorter than the known media lease. Omit for a permanent source. A resolver may also report `expires_in_seconds` (integer 2–2147483647). Matric persists the effective cadence and renews at half the advertised lifetime, capped at one day or the shorter configured interval. A fresh translator is started for each resolution. |
| `relay_entrypoint` | Optional separate resident child, started before resolution and supervised by Matric. Omit for direct RTSP. |

The native relay receives a single request followed by EOF. Its stdout contains versioned JSON status lines (maximum 16 KiB per line). Send `listening` only when the local listener is ready, then `online` or `retrying` on transitions. A relay that cannot continue exits and Matric retries. Use opaque error codes. Keep media, credentials and logs off stdout.

```json
{"version":1,"op":"relay","config":{"relay_port":8554},"secrets":{}}
{"version":1,"state":"listening"}
```

## Installation API

Run `matric api enable` in the user's session. Send UTF-8 JSON on stdin to `matric api connector-install -`. Required fields are `package` (absolute local directory), `name` and `config` (object). Supply `secrets` as an object when needed. For Python, supply `interpreter` as the absolute path to a permanent compatible Python installation. The kit's install helper does this for the current Python, or uses `--python PATH`. Both settings and secrets are retained by Matric. The initial state is disabled. A trusted program receives the configured secrets when invoked.

Use `connector-enable ID`, `connector ID`, `connectors`, `connector-disable ID` and `connector-uninstall ID` through the same CLI. `connector-configure ID -` accepts full `config` and optional replacement `secrets` while disabled. Read `camera_id` from the instance after admission for native frames, recordings and media. Keep the same instance through configuration and renewal. A fresh install intentionally creates a new identity. To restore access after a desktop restart run `matric api enable`; Matric resumes enabled instances independently of that external endpoint.

For development, `python -m matrix_connectors diagnose vendor --exec ABSOLUTE_PATH --config local/camera.json` probes an executable once. The kit retains `register` and `refresh` for one-shot native camera operations on compatible legacy desktops. For releases with native scheduling, migrate periodic shell jobs to installed instances. Existing manually registered cameras and their historical IDs remain owned by those original registrations.
