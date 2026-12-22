import time
import httpx


async def check_text(url: str, text: str, lang: str = "en-US") -> tuple[dict, int]:
    """Call local LanguageTool /v2/check. Returns ({available, matches}, latency_ms)."""
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                f"{url.rstrip('/')}/v2/check",
                data={"text": text, "language": lang},
            )
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError:
        latency_ms = int((time.perf_counter() - start) * 1000)
        return {"available": False, "matches": []}, latency_ms

    out = []
    for m in data.get("matches", []):
        out.append(
            {
                "offset": m["offset"],
                "length": m["length"],
                "message": m["message"],
                "replacements": [x["value"] for x in m.get("replacements", [])[:5]],
            }
        )
    latency_ms = int((time.perf_counter() - start) * 1000)
    return {"available": True, "matches": out}, latency_ms
