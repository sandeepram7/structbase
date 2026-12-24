#!/bin/sh
# Set up a fresh Ubuntu VM and start the site. Runs on the VM; push_to_vm.sh calls it.
# Safe to run again: every step skips work that is already done.
set -e
cd "$(dirname "$0")/.."

# 1. Docker. Jarvis VMs come with it.
command -v docker >/dev/null || { echo "Docker is missing: install it first (https://get.docker.com)"; exit 1; }

# 2. Ollama on the VM itself, only to download the models into /usr/share/ollama/.ollama/models.
#    compose.yml mounts that folder into the ollama container, which has no internet.
command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
sudo systemctl start ollama
until ollama list >/dev/null 2>&1; do sleep 1; done
models=$(python3 -c "import json; c = json.load(open('config.json')); print(c['embedding_model'], c['answer_model'])")
for model in $models; do ollama pull "$model"; done

# 3. Switch the VM's own Ollama off: from now on the container serves the models.
sudo systemctl disable --now ollama

# 4. Start the three containers, with an HTTPS name made from this VM's IP.
sh deploy/up.sh
