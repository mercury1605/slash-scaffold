from fastapi.testclient import TestClient

DEV_ORIGIN = "http://localhost:5173"


def preflight(client: TestClient, origin: str) -> str | None:
    response = client.options(
        "/api/tasks/1",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    return response.headers.get("access-control-allow-origin")


def test_dev_frontend_origin_is_allowed(client: TestClient) -> None:
    assert preflight(client, DEV_ORIGIN) == DEV_ORIGIN


def test_other_origins_are_not_allowed(client: TestClient) -> None:
    assert preflight(client, "https://evil.example") is None
