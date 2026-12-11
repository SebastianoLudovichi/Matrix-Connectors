# Working on Matrix Connectors

Work entirely from this public checkout, public device documentation and explicitly supplied test hardware. Read README.md, docs/protocol.md, docs/research.md and the connector closest to the hardware.

1. Establish the missing capability. A camera with a reliable known RTSP URI already has a native Matrix path. Capture the actual gap, device family, control protocol and sanitized evidence.
2. Implement a single-device connector in connectors/ using examples/template.py. Use timeouts, limited response sizes and read-only device operations. Prefer stdlib and the documented vendor interface. Keep user credentials in stdin, validate origins before sending them and preserve TLS validation. A separate relay is appropriate for a genuinely different media transport.
3. Add deterministic fixtures in tests/, reviewed settings and a compatibility.json entry. Cover identification, authentication refusal, invalid input, capability handling and interruption. Redact addresses, credentials, video, device identifiers and diagnostic dumps. Document public references, licensing and any optional platform runtime.
4. Use python -m matrix_connectors check and python -m unittest discover -s tests -v. Follow docs/testing.md for independent schema and media tests. Verify both operating systems in CI. Use only an explicitly authorized camera or the loopback simulator.
5. Hard evidence for a model includes firmware, connector revision, OS, observed tests and a public sanitized report. Record unknown results as unknown. Hardware and official status both require a maintainer review.
6. Submit a small pull request. Stable releases require maintainer action. Keep this repository independent of commercial source trees, assets, credentials, release tooling and histories.
