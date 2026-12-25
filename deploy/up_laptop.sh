#!/bin/sh
# Fallback: the same three containers on this laptop, started from Git Bash. Docker is given no GPU,
# so the model runs on the CPU, and the app and the model sit on the same sealed network as on the server.
# Caddy serves plain http on port 80; a Cloudflare tunnel in front of it gives the public https link:
#   cloudflared tunnel --url http://localhost:80
set -e
cd "$(dirname "$0")"
mkdir -p ../cache ../logs
export DOMAIN=":80" MODELS_DIR="$HOME/.ollama/models"
docker compose up -d --build
echo "Site: http://localhost (start the tunnel for a public link)"
