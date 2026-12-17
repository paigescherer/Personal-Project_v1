#!/usr/bin/env bash
# Starts the council on this node's preview port. Must bind 0.0.0.0.
cd "$(dirname "$0")"
exec uv run uvicorn server.app:app --host 0.0.0.0 --port 7105
