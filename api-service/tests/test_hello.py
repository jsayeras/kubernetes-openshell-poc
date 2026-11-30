import subprocess
import sys
import json
from pathlib import Path


def test_hello_world_prints_expected_result() -> None:
    app = Path(__file__).parents[2] / "hello-world" / "app.py"
    result = subprocess.run([sys.executable, str(app)], check=True, capture_output=True, text=True)
    assert json.loads(result.stdout)["reply"] == "hello world"
