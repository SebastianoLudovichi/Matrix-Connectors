# Contributing

Open a camera compatibility issue with manufacturer, model, firmware, OS, and the protocol feature you need. Check the native RTSP path first. Where a device exposes a programmable profile, describe how a user can enable read-only access.

Fork the project, create a topic branch, and use the [developer instructions](AGENTS.md). Include synthetic fixtures, configuration keys, limitations, public protocol sources, license notices and the output of the [validation steps](docs/testing.md). Contributions are provided under Apache-2.0. Identify the license and source of any third-party material, including fixtures and code produced with an assistant. Avoid copying vendor SDKs or upstream code without a compatible redistribution grant and its required attribution.

Compatibility levels in the registry:

| Level | Evidence required |
| --- | --- |
| experimental | Implementation and a description of the unverified behavior |
| simulated | Reproducible synthetic integration test with the test path in the registry |
| community-hardware | Public sanitized evidence from a user with that exact model and firmware, including OS, version, video/audio and recovery results |
| official | Maintainer review and explicit approval of the hardware evidence and scope |

Each physical hardware row must contain the manufacturer, model, firmware, OS, revision, tested features and evidence URL. State unknowns explicitly. A passing CI job does not promote a model. The maintainer reviews the contribution and approves changes to the registry. See [release control](docs/releasing.md).
