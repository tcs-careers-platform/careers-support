from pathlib import Path
import json
from backend.main import app


def test_contract():
    assert app.openapi() == json.loads(Path("contracts/openapi.json").read_text())
