"""Static checks for the container configuration when Docker is unavailable."""
from pathlib import Path
import yaml


ROOT = Path(__file__).resolve().parents[1]


def check():
    document = yaml.safe_load((ROOT / "compose.yaml").read_text())
    services = document["services"]
    assert set(services) == {"mongo", "mongo-init", "backend", "frontend"}
    assert document["networks"]["database"]["internal"] is True
    assert services["mongo"]["networks"] == ["database"]
    assert services["mongo-init"]["networks"] == ["database"]
    assert not any("ports" in services[name] for name in ("mongo", "mongo-init", "backend"))
    assert services["frontend"]["ports"][0].startswith("127.0.0.1:")
    assert services["backend"]["hostname"] == "pipelinex-runtime"
    assert services["backend"]["depends_on"]["mongo-init"]["condition"] == "service_completed_successfully"
    assert {"mongo_data", "mongo_config", "artifacts"} == set(document["volumes"])
    assert services["backend"]["secrets"] == ["mongo_app_password"]
    for name, service in services.items():
        assert not service.get("privileged")
        assert not any("docker.sock" in volume for volume in service.get("volumes", []))
        if "build" in service:
            assert (ROOT / service["build"]["dockerfile"]).is_file()
            assert service["read_only"] is True
            assert service["cap_drop"] == ["ALL"]
        if name != "mongo-init":
            assert service["healthcheck"]["test"]
    backend = (ROOT / "backend/Dockerfile").read_text()
    frontend = (ROOT / "frontend/Dockerfile").read_text()
    assert "USER 10001:10001" in backend and '"--workers", "1"' in backend
    assert "USER 101:101" in frontend and "npm ci" in frontend
    assert 'VITE_API_BASE_URL=""' in frontend
    print("Static Compose structure, service isolation, persistence, secret scope and image declarations passed.")


if __name__ == "__main__":
    check()
