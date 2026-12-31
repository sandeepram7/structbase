#!/bin/sh
# Start (or restart) the site. The VM can get a new public IP after a stop and start, and the
# sslip.io name is just that IP with dashes, so the domain is worked out fresh each time.
set -e
cd "$(dirname "$0")"
mkdir -p ../cache ../logs
export DOMAIN="$(curl -s -4 ifconfig.me | tr . -).sslip.io"
docker compose up -d --build
echo "Site: https://$DOMAIN"
