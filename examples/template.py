"""Replace identify/resolve with your device's documented read-only control API."""

from matrix_connectors import ConnectorError, serve


def handle(operation, config, secrets):
    if config.get("fixture") is not True:
        raise ConnectorError("config")
    if operation == "identify":
        return {"id": "fixture-1", "manufacturer": "Example", "model": "Fixture"}
    if operation == "resolve":
        return {
            "uri": "rtsp://127.0.0.1:8554/demo",
            "profile": "demo",
            "video": True,
            "audio": None,
        }
    raise ConnectorError("unsupported")


if __name__ == "__main__":
    serve(handle)
