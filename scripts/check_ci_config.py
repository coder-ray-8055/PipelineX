"""Check repository CI policy locally without running remote workflows."""
from pathlib import Path
import re
import yaml

root = Path(__file__).resolve().parents[1]
for path in (root / ".github/workflows").glob("*.yml"):
    workflow = yaml.load(path.read_text(encoding="utf-8-sig"), Loader=yaml.BaseLoader)
    assert workflow["permissions"]["contents"] == "read", path
    assert all(key in {"contents", "actions"} and value == "read" for key, value in workflow["permissions"].items()), path
    assert "pull_request_target" not in workflow["on"], path
    for job in workflow["jobs"].values():
        assert int(job["timeout-minutes"]) > 0, path
        for step in job.get("steps", []):
            if "uses" in step:
                assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", step["uses"]), step
                if step["uses"].startswith("actions/checkout@"):
                    assert step["with"]["persist-credentials"] == "false"
release = yaml.load((root / ".github/workflows/release.yml").read_text(encoding="utf-8-sig"), Loader=yaml.BaseLoader)
assert set(release["on"]) == {"workflow_dispatch"}
assert release["jobs"]["images"]["if"] == "github.ref == 'refs/heads/main'"
assert "head_sha=$GITHUB_SHA" in release["jobs"]["images"]["steps"][1]["run"]
assert "grep -Fx success" in release["jobs"]["images"]["steps"][1]["run"]
compose = yaml.safe_load((root / "deploy/compose.release.yaml").read_text(encoding="utf-8-sig"))
assert set(compose["services"]) == {"backend", "frontend"}
for name, service in compose["services"].items():
    assert set(service) == {"image", "pull_policy"}
    assert service["image"].startswith("${PIPELINEX_" + name.upper() + "_IMAGE:?")
    assert service["pull_policy"] == "always"
print("Workflow YAML, permission, pin, timeout, checkout, exact-SHA release gate and image override policy passed.")
