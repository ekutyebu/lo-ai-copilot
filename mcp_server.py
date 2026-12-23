"""Model Context Protocol (MCP) stdio JSON-RPC 2.0 server for LibreOffice AI Copilot."""
import asyncio
import json
import sys

from app.adapters import languagetool_adapter, ollama_adapter, uno_adapter
from app.config import settings
from app.services.diff_utils import compute_word_diff

MCP_TOOLS = [
    {
        "name": "list_paragraphs",
        "description": "Extract paragraphs, Calc sheets, or Impress slides from a LibreOffice document (read-only).",
        "inputSchema": {
            "type": "object",
            "properties": {"file_path": {"type": "string"}},
            "required": ["file_path"],
        },
    },
    {
        "name": "propose_rewrite",
        "description": "Propose a structured rewrite via local Ollama without modifying any file.",
        "inputSchema": {
            "type": "object",
            "properties": {"instruction": {"type": "string"}, "text": {"type": "string"}},
            "required": ["instruction", "text"],
        },
    },
    {
        "name": "proofread_text",
        "description": "Check grammar and spelling via local LanguageTool.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "language": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "compute_word_diff",
        "description": "Compute word-level diff tokens between original and suggested text.",
        "inputSchema": {
            "type": "object",
            "properties": {"original": {"type": "string"}, "suggested": {"type": "string"}},
            "required": ["original", "suggested"],
        },
    },
]


async def handle_rpc(req: dict) -> dict:
    rpc_id = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "libreoffice-ai-copilot-mcp", "version": "3.4.0"},
                "capabilities": {"tools": {}},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": MCP_TOOLS}}

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "list_paragraphs":
                out = uno_adapter.list_paragraphs(args["file_path"])
            elif name == "propose_rewrite":
                res, _, _ = await ollama_adapter.propose_rewrite(
                    settings.OLLAMA_URL, settings.OLLAMA_MODEL, args["instruction"], args["text"]
                )
                out = res.model_dump()
            elif name == "proofread_text":
                out, _ = await languagetool_adapter.check_text(
                    settings.LANGUAGETOOL_URL, args["text"], args.get("language", "en-US")
                )
            elif name == "compute_word_diff":
                out = compute_word_diff(args["original"], args["suggested"])
            else:
                return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {"content": [{"type": "text", "text": json.dumps(out)}]},
            }
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32000, "message": str(exc)}}

    return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32601, "message": f"Unknown method: {method}"}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        resp = asyncio.run(handle_rpc(req))
        print(json.dumps(resp), flush=True)


if __name__ == "__main__":
    main()
