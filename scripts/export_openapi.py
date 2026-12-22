"""Export OpenAPI 3.x specification to docs/openapi.json."""
import json
import pathlib
from app.main import app


def main():
    out = pathlib.Path("docs/openapi.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(app.openapi(), indent=2), encoding="utf-8")
    print(f"Exported OpenAPI schema to {out}")


if __name__ == "__main__":
    main()
