"""Run the actual n8n demo against a disposable, local database-backed API.

Requires Docker Engine on Linux (host networking) and the API dependencies.
No external workflow actions or credentials are used.
"""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = Path(__file__).with_name("support-triage.json")
IMAGE = "n8nio/n8n:2.50.22"
API = "http://127.0.0.1:8000"
CASES = (
    ("security", "Unauthorized payment", True, "human_review", "security"),
    ("payment", "Refund requested", False, "payments", "payment"),
    ("unclassified", "Please help", True, "human_review", "unclassified"),
)


def make_case(workflow, name, message):
    case = copy.deepcopy(workflow)
    # Import into a fresh test-only n8n instance with a predictable ID.
    case["id"] = "TriageSmokeTest1"
    case["name"] = f"Synthetic smoke test: {name}"
    node = next(n for n in case["nodes"] if n["name"] == "Synthetic Ticket")
    assignment = next(a for a in node["parameters"]["assignments"]["assignments"]
                      if a["name"] == "message")
    assignment["value"] = message
    return case


def extract_execution(stdout):
    """Read the CLI JSON execution object, tolerating startup log lines."""
    decoder = json.JSONDecoder()
    for index, line in enumerate(stdout.splitlines()):
        if not line.lstrip().startswith("{"):
            continue
        try:
            value, _ = decoder.raw_decode("\n".join(stdout.splitlines()[index:]).lstrip())
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and isinstance(value.get("data"), dict):
            if isinstance(value["data"].get("resultData"), dict):
                return value
    raise ValueError("n8n did not return an execution result")


def validate_execution(execution, review, queue, category):
    result = execution["data"]["resultData"]
    if result.get("error"):
        raise ValueError("n8n reported an execution error")
    target = "Human Review Suggestion" if review else "Routine Queue Suggestion"
    other = "Routine Queue Suggestion" if review else "Human Review Suggestion"
    runs = result["runData"]
    if result.get("lastNodeExecuted") != target or other in runs:
        raise ValueError("Unexpected n8n routing branch")
    items = runs[target][-1]["data"]["main"][0]
    if len(items) != 1:
        raise ValueError("Expected one routed ticket")
    data = items[0]["json"]
    if (data.get("requires_human_review") is not review
            or data.get("queue") != queue
            or data.get("category") != category
            or data.get("workflow_outcome") != ("human_review" if review else "routine_queue")
            or not isinstance(data.get("ticket_id"), str)
            or not data["ticket_id"].startswith("N8N-")
            or "message" in data):
        raise ValueError("Unexpected workflow output")
    return data


def read_json(url):
    with urlopen(url, timeout=3) as response:
        return json.load(response)


def wait_for_api(process):
    for _ in range(50):
        if process.poll() is not None:
            raise RuntimeError("FastAPI exited during startup")
        try:
            if read_json(API + "/health") == {"status": "ok"}:
                return
        except OSError:
            pass
        time.sleep(0.2)
    raise RuntimeError("FastAPI did not become healthy")


def run_case(path):
    # The official n8n image includes the runtime and database bindings.
    # Each run gets a fresh SQLite database internal to its disposable container.
    argv = [
        "docker", "run", "--rm", "--network", "host",
        "--mount", f"type=bind,src={path},dst=/workflow.json,readonly",
        "-e", "N8N_DIAGNOSTICS_ENABLED=false",
        "-e", "N8N_VERSION_NOTIFICATIONS_ENABLED=false",
        "-e", "N8N_TEMPLATES_ENABLED=false",
        "--entrypoint", "/bin/sh", IMAGE, "-ec",
        "n8n import:workflow --input=/workflow.json >&2; "
        "n8n execute --id=TriageSmokeTest1 --rawOutput",
    ]
    result = subprocess.run(argv, text=True, capture_output=True, timeout=180)
    if result.returncode:
        print(result.stderr, file=sys.stderr)
        print(result.stdout, file=sys.stderr)
        raise RuntimeError("n8n container execution failed")
    try:
        return extract_execution(result.stdout)
    except ValueError:
        print(result.stderr, file=sys.stderr)
        print(result.stdout, file=sys.stderr)
        raise


def main():
    workflow = json.loads(WORKFLOW.read_text(encoding="utf-8"))
    subprocess.run(["docker", "pull", IMAGE], check=True, timeout=300)
    with tempfile.TemporaryDirectory(prefix="support-n8n-") as directory:
        directory = Path(directory)
        # The API DB stays private; only each synthetic JSON file is mounted.
        env = {**os.environ, "SUPPORT_DATABASE_URL": f"sqlite:///{directory / 'tickets.sqlite'}"}
        with (directory / "api.log").open("w+") as log:
            api = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "support_automation.api:app",
                 "--host", "127.0.0.1", "--port", "8000"],
                cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                wait_for_api(api)
                for name, message, review, queue, category in CASES:
                    path = directory / f"{name}.json"
                    path.write_text(json.dumps(make_case(workflow, name, message)), encoding="utf-8")
                    path.chmod(0o644)  # Readable by the container's unprivileged node user.
                    actual = validate_execution(run_case(path), review, queue, category)
                    stored = read_json(API + "/tickets/classification?" +
                                       urlencode({"ticket_id": actual["ticket_id"]}))
                    expected = {k: v for k, v in actual.items() if k != "workflow_outcome"}
                    if stored != expected:
                        raise ValueError("Persisted classification differs from workflow output")
                    print(f"PASS: {name} -> {actual['workflow_outcome']} ({queue}); persisted")
            except Exception:
                log.seek(0)
                print(log.read(), file=sys.stderr)
                raise
            finally:
                api.terminate()
                try:
                    api.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    api.kill()
                    api.wait()


if __name__ == "__main__":
    main()
