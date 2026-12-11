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

Each line above illustrates a separate response. A handled error exits with status zero and the failure envelope. A nonzero status, unrecognized response or invalid encoding is a process failure. The default host deadline is 25 seconds. Discovery in the reference connectors identifies the single address the operator supplies. Configure supported codecs and profile on the camera. A reported audio capability describes an advertised track; inspect a recording or decode audio to confirm it works.

Errors are `config` for invalid settings, `auth` for access refusal, `unavailable` for transient service/network failure, `unsupported` for an unsupported device, profile or version, and `protocol` for a malformed message or unexpected reply. Error payloads contain only the code. The SDK validates structure, semantics, and the operation-specific result, including the host and the output size. Add optional response fields within v1; the host ignores unknown result fields. Incompatible changes need an explicitly negotiated new major version. The package release version evolves independently. The machine-readable envelopes are in [contracts/v1.json](../contracts/v1.json).

The host reads `matric api help` before mutation. It uses `matric api camera-add -` or `matric api camera-update CAMERA_ID -` with a JSON stdin body on supporting builds. For registration on older v1 builds it gets the enabled local endpoint from `matric api status` and sends the documented camera-add JSON envelope directly over same-user IPC. It never replays an admission after an ambiguous failure. Those older desktops do not accept locator replacement. The connector's identity and the desktop camera ID have separate namespaces. The host never calls enable, disable, remove, or recording commands on behalf of a connector. The interactive user controls those actions.

The public Python helper is `from matrix_connectors import ConnectorError, serve`. Pass `serve` a handler accepting `(operation, config, secrets)` and returning a result dict. Signal handled failures by raising `ConnectorError(code)`. The [template](../examples/template.py) implements both operations. A suitable media relay can be authored independently as long as the resolved endpoint remains available after the control process exits.


An external executable has no installation contract with the desktop. For example, `python -m matrix_connectors diagnose vendor --exec /opt/camera/bin/vendor-adapter --config local/camera.json` runs the specified executable with the same two wire operations. On Windows pass an absolute path to the adapter executable. For a bundled Python module, run `python -m examples.template` from this checkout and send it one of the requests above with `{"fixture":true}` as its config.
