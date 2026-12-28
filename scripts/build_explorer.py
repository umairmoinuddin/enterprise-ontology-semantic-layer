from pathlib import Path
import json

base = Path(__file__).resolve().parents[1]
template = (base / "scripts/template.html").read_text()
data = json.loads((base / "evidence.json").read_text())
(base / "explorer.html").write_text(
    template.replace("__EVIDENCE__", json.dumps(data).replace("<", r"\u003c"))
)
