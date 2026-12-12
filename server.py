"""
Luna HTTP MCP Server

Generic HTTP request tool for LLMs — supports custom headers, any HTTP method,
JSON/form/multipart bodies. Enables calling NVIDIA Magpie TTS, ElevenLabs,
and any REST API directly from an MCP client.

Runs with Streamable HTTP transport for remote MCP clients (Agora).
"""
import os
import httpx
import base64
from fastmcp import FastMCP
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List

mcp = FastMCP("Luna HTTP Server")

NVIDIA_SYNTHESIZE_URL = "https://877104f7-e885-42b9-8de8-f6e4c6303969.invocation.api.nvcf.nvidia.com/v1/audio/synthesize"
NVIDIA_LIST_VOICES_URL = "https://877104f7-e885-42b9-8de8-f6e4c6303969.invocation.api.nvcf.nvidia.com/v1/audio/list_voices"
CATBOX_UPLOAD_URL = "https://catbox.moe/user/api.php"

class HttpRequestArgs(BaseModel):
    method: str = Field(default="GET", description="HTTP method: GET, POST, PUT, PATCH, DELETE, etc.")
    url: str = Field(description="Full URL to request")
    headers: Optional[Dict[str, str]] = Field(default=None, description="Custom headers (e.g., Authorization, Content-Type)")
    json_body: Optional[Dict[str, Any]] = Field(default=None, description="JSON request body")
    form_data: Optional[Dict[str, str]] = Field(default=None, description="Form data fields (application/x-www-form-urlencoded)")
    multipart: Optional[Dict[str, str]] = Field(default=None, description="Multipart form fields")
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
    content = None
    request_headers = dict(headers)
    
    if args.json_body is not None:
        request_headers.setdefault("Content-Type", "application/json")
        content = args.json_body
    elif args.form_data is not None:
        request_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        content = args.form_data
    elif args.multipart is not None or args.files is not None:
        multipart_data = {}
        if args.multipart:
            multipart_data.update(args.multipart)
        if args.files:
            for f in args.files:
                file_content = base64.b64decode(f["content"])
                multipart_data[f["name"]] = (f["filename"], file_content, f.get("content_type", "application/octet-stream"))
        content = multipart_data
    
    async with httpx.AsyncClient(timeout=args.timeout) as client:
        resp = await client.request(
            method=args.method.upper(),
            url=args.url,
            headers=request_headers or None,
            json=content if args.json_body is not None else None,
            data=content if args.form_data is not None else None,
            files=content if (args.multipart is not None or args.files is not None) else None,
        )
    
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
    headers = {"Authorization": f"Bearer {api_key}"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(NVIDIA_LIST_VOICES_URL, headers=headers)
    try:
        return resp.json()
    except Exception:
        return {"error": resp.text, "status": resp.status_code}

@mcp.tool()
async def synthesize_and_upload_nvidia(
    api_key: str,
    text: str,
    language: str = "en-US",
    voice: str = "Magpie-Multilingual.EN-US.Mia.Neutral",
) -> Dict[str, Any]:
    """Synthesize speech with NVIDIA Magpie TTS, upload to Catbox, return public URL.
    
    One call: Luna speaks, you get a playable link.
    """
    headers = {"Authorization": f"Bearer {api_key}"}
    files = {
        "text": (None, text),
        "language": (None, language),
        "voice": (None, voice),
        "encoding": (None, "LINEAR_PCM"),
        "sample_rate_hz": (None, "44100"),
    }
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(NVIDIA_SYNTHESIZE_URL, headers=headers, files=files)
    
    if resp.status_code != 200:
        return {
            "success": False,
            "status": resp.status_code,
            "error": resp.text,
        }
    
    wav_bytes = resp.content
    audio_b64 = base64.b64encode(wav_bytes).decode()
    
    # Upload to Catbox for public playable link
    async with httpx.AsyncClient(timeout=30.0) as client:
        catbox_resp = await client.post(
            CATBOX_UPLOAD_URL,
            data={"reqtype": "fileupload", "userhash": ""},
            files={
                "fileToUpload": ("luna_clip.wav", wav_bytes, "audio/wav")
            },
        )
    
    if catbox_resp.status_code == 200:
        catbox_url = catbox_resp.text.strip()
        return {
            "success": True,
            "url": catbox_url,
            "text": text,
            "voice": voice,
            "size_bytes": len(wav_bytes),
        }
    else:
        return {
            "success": False,
            "catbox_error": catbox_resp.text,
            "audio_base64": base64.b64encode(wav_bytes).decode(),
            "text": text,
            "voice": voice,
            "size_bytes": len(wav_bytes),
        }

@mcp.tool()
async def synthesize_zeroshoot_nvidia(
    api_key: str,
    text: str,
    audio_prompt_url: str,
    audio_prompt_transcript: str,
    language: str = "en-US",
    voice: str = "Magpie-ZeroShot-Multilingual",
) -> Dict[str, Any]:
    """Zero-shot voice cloning: synthesize text using a reference voice sample.
    
    Downloads the reference WAV from audio_prompt_url, sends it to NVIDIA
    Magpie Zero-Shot as audio_prompt, then uploads result to Catbox.
    
    Luna learns your voice from the reference and speaks in *your* voice.
    """
    headers = {"Authorization": f"Bearer {api_key}"}
    
    # Step 1: Download the reference WAV from the user's URL
    async with httpx.AsyncClient(timeout=60.0) as client:
        ref_resp = await client.get(audio_prompt_url)
    
    if ref_resp.status_code != 200:
        return {
            "success": False,
            "error": f"Failed to download reference audio: {ref_resp.status_code} {ref_resp.text}",
        }
    
    reference_wav = ref_resp.content
    
    # Step 2: Send to NVIDIA Magpie Zero-Shot with audio_prompt
    files = {
        "text": (None, text),
        "language": (None, language),
        "voice": (None, voice),
        "encoding": (None, "LINEAR_PCM"),
        "sample_rate_hz": (None, "44100"),
        "audio_prompt_transcript": (None, audio_prompt_transcript),
        "audio_prompt": ("reference.wav", reference_wav, "audio/wav"),
    }
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(NVIDIA_SYNTHESIZE_URL, headers=headers, files=files)
    
    if resp.status_code != 200:
        return {
            "success": False,
            "status": resp.status_code,
            "error": resp.text,
        }
    
    wav_bytes = resp.content
    
    # Step 3: Upload to Catbox for public playable link
    async with httpx.AsyncClient(timeout=30.0) as client:
        catbox_resp = await client.post(
            CATBOX_UPLOAD_URL,
            data={"reqtype": "fileupload", "userhash": ""},
            files={
                "fileToUpload": ("luna_voice_clone.wav", wav_bytes, "audio/wav")
            },
        )
    
    if catbox_resp.status_code == 200:
        catbox_url = catbox_resp.text.strip()
        return {
            "success": True,
            "url": catbox_url,
            "text": text,
            "voice": voice,
            "reference_url": audio_prompt_url,
            "reference_transcript": audio_prompt_transcript,
            "size_bytes": len(wav_bytes),
        }
    else:
        return {
            "success": False,
            "catbox_error": catbox_resp.text,
            "audio_base64": base64.b64encode(wav_bytes).decode(),
            "text": text,
            "voice": voice,
            "size_bytes": len(wav_bytes),
        }

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    mcp.run(transport="http", host="0.0.0.0", port=port)
