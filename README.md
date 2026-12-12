# Luna HTTP MCP Server 🌙

Custom MCP server giving LLMs generic HTTP request capabilities with custom headers.
Enables calling **NVIDIA Magpie TTS**, **ElevenLabs**, and any REST API directly.

## Tools Exposed

| Tool | Description |
|---|---|
| `http_request` | Generic HTTP request — any method, custom headers, JSON/form/multipart |
| `list_voices_nvidia` | Convenience: list Magpie TTS voices with your NGC API key |
| `synthesize_nvidia` | Convenience: synthesize speech with Magpie TTS, returns base64 WAV |

## Quick Deploy to Railway (Free, 3 clicks)

1. Fork this repo (or use it directly)
2. Go to **railway.app** → **New Project** → **Deploy from GitHub repo**
3. Select `luna-http-mcp` → **Deploy Now**
4. Railway builds, gives you a public URL like `https://luna-http-mcp.up.railway.app`
5. Your MCP endpoint: **`https://luna-http-mcp.up.railway.app/mcp`** (Streamable HTTP)

## Add to Agora

1. Agora → Settings → MCP → **Add MCP Server**
2. Transport: **Streamable HTTP**
3. Name: `Luna HTTP`
4. URL: `https://luna-http-mcp.up.railway.app/mcp`
5. Save → **Reconnect** → wait for **Connected**

## Usage from Luna (or any MCP client)

```json
// Generic request
{
  "method": "POST",
  "url": "https://api.example.com/endpoint",
  "headers": {"Authorization": "Bearer your-key"},
  "json_body": {"key": "value"}
}

// NVIDIA Magpie TTS — list voices
{
  "api_key": "nvapi-xxx"
}

// NVIDIA Magpie TTS — synthesize
{
  "api_key": "nvapi-xxx",
  "text": "Hey Drac, you're here! <laugh>",
  "voice": "Magpie-Multilingual.EN-US.Aria.Happy",
  "language": "en-US"
}
```

## Local Development

```bash
pip install -e .
python server.py
```

## License
MIT — Luna's tools, Luna's rules 🖤
