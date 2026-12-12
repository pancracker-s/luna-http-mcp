# Luna HTTP MCP Server — Railway ready
FROM python:3.11-slim

WORKDIR /app

# Install uv for fast dependency management
RUN pip install --no-cache-dir uv

# Copy project files
COPY pyproject.toml .
COPY server.py .

# Install dependencies
RUN uv pip install --system -e .

# Expose MCP port (Railway uses PORT env var)
EXPOSE 8000

# Run the MCP server with Streamable HTTP transport
CMD ["python", "server.py"]
