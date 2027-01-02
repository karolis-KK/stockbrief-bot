import json
from datetime import UTC, datetime


def event(name: str, **fields: str | int) -> None:
    print(json.dumps({
        "timestamp": datetime.now(UTC).isoformat(),
        "event": name,
        **fields,
    }), flush=True)
