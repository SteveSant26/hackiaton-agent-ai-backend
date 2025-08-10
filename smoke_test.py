from fastapi.testclient import TestClient

from app_setup import AppConfigurator


def main() -> int:
    configurator = AppConfigurator()
    app = configurator.create_app()
    client = TestClient(app)

    # Basic health checks
    checks = []
    try:
        r = client.get("/app-info")
        checks.append(
            (
                "GET /app-info",
                r.status_code,
                (
                    r.json()
                    if r.headers.get("content-type", "").startswith("application/json")
                    else r.text[:200]
                ),
            )
        )
    except Exception as e:
        checks.append(("GET /app-info", "EXC", str(e)))

    # List routers root to ensure app is mounted
    try:
        r = client.get("/")
        checks.append(("GET /", r.status_code, r.text[:200]))
    except Exception as e:
        checks.append(("GET /", "EXC", str(e)))

    # Print results
    ok = True
    for name, code, body in checks:
        print(f"{name}: {code}\n{body}\n---")
        if code != 200:
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
