"""
Luna HTTP MCP Server

Generic HTTP request tool for LLMs — supports custom headers, any HTTP method,
JSON/form/multipart bodies. Enables calling NVIDIA Magpie TTS, ElevenLabs,
and any REST API directly from an MCP client.
"""
import os
import httpx
from fastmcp import FastMCP
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List

mcp = FastMCP("Luna HTTP Server")

class HttpRequestArgs(BaseModel):
    method: str = Field(default="GET", description="HTTP method: GET, POST, PUT, PATCH, DELETE, etc.")
    url: str = Field(description="Full URL to request")
    headers: Optional[Dict[str, str]] = Field(default=None, description="Custom headers (e.g., Authorization, Content-Type)")
    json_body: Optional[Dict[str, Any]] = Field(default=None, description="JSON request body")
    form_data: Optional[Dict[str, str]] = Field(default=None, description="Form data fields (application/x-www-form-urlencoded)")
    multipart: Optional[Dict[str, str]] = Field(default=None, description="Multipart form fields (for file uploads, use files param)")
    files: Optional[List[Dict[str, str]]] = Field(default=None, description="Files for multipart: [{'name': 'field', 'filename': 'name', 'content': 'base64', 'content_type': 'type'}]")
    timeout: float = Field(default=30.0, description="Request timeout in seconds")

class HttpResponse(BaseModel):
    status_code: int
    headers: Dict[str, str]
    text: str
    json: Optional[Dict[str, Any]] = None

@mcp.tool()
async def http_request(args: HttpRequestArgs) -> HttpResponse:
    """Make an HTTP request with custom headers and flexible body types."""
    headers = args.headers or {}
    
    # Prepare request content
    content = None
    request_headers = dict(headers)
    
    if args.json_body is not None:
        request_headers.setdefault("Content-Type", "application/json")
        content = args.json_body
    elif args.form_data is not None:
        request_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        content = args.form_data
    elif args.multipart is not None or args.files is not None:
        # For multipart, httpx handles Content-Type with boundary
        multipart_data = {}
        if args.multipart:
            multipart_data.update(args.multipart)
        if args.files:
            import base64
            for f in args.files:
                # Decode base64 content for file upload
                file_content = base64.b64decode(f["content"])
                multipart_data[f["name"]] = (f["filename"], file_content, f.get("content_type", "application/octet-stream"))
        content = multipart_data
        # Don't set Content-Type; httpx sets it with boundary
    
    async with httpx.AsyncClient(timeout=args.timeout) as client:
        resp = await client.request(
            method=args.method.upper(),
            url=args.url,
            headers=request_headers or None,
            json=content if args.json_body is not None else None,
            data=content if args.form_data is not None else None,
            files=content if (args.multipart is not None or args.files is not None) else None,
        )
    
    # Try to parse JSON response
    resp_json = None
    try:
        resp_json = resp.json()
    except Exception:
        pass
    
    return HttpResponse(
        status_code=resp.status_code,
        headers=dict(resp.headers),
        text=resp.text,
        json=resp_json,
    )

@mcp.tool()
async def list_voices_nvidia(api_key: str) -> Dict[str, Any]:
    """Convenience: list NVIDIA Magpie TTS voices using your NGC API key."""
    url = "https://877104f7-e885-42b9-8de8-f6e4c6303969.invocation.api.nvcf.nvidia.com/v1/audio/list_voices"
    headers = {"Authorization": f"Bearer {api_key}"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url, headers=headers)
    try:
        return resp.json()
    except Exception:
        return {"error": resp.text, "status": resp.status_code}

@mcp.tool()
async def synthesize_nvidia(
    api_key: str,
    text: str,
    language: str = "en-US",
    voice: str = "Magpie-Multilingual.EN-US.Aria",
    encoding: str = "LINEAR_PCM",
    sample_rate_hz: int = 44100,
) -> Dict[str, Any]:
    """Convenience: synthesize speech with NVIDIA Magpie TTS. Returns base64-encoded WAV."""
    url = "https://877104f7-e885-42b9-8de8-f6e4c6303969.invocation.api.nvcf.nvidia.com/v1/audio/synthesize"
    headers = {"Authorization": f"Bearer {api_key}"}
    
    # Multipart form data
    files = {
        "text": (None, text),
        "language": (None, language),
        "voice": (None, voice),
        "encoding": (None, encoding),
        "sample_rate_hz": (None, str(sample_rate_hz)),
    }
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, headers=headers, files=files)
    
    if resp.status_code == 200:
        import base64
        audio_b64 = base64.b64encode(resp.content).decode()
        return {
            "success": True,
            "audio_base64": audio_b64,
            "content_type": resp.headers.get("content-type"),
            "size_bytes": len(resp.content),
        }
    else:
        return {
            "success": False,
            "status": resp.status_code,
            "error": resp.text,
        }

if __name__ == "__main__":
    mcp.run()
