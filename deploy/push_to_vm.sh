#!/bin/sh
# Copy the project to a fresh VM and set it up there. Runs on the laptop (Git Bash):
#   sh deploy/push_to_vm.sh ubuntu@IP
# Copies only committed files (git archive), the same set as the repository,
# plus the two things git does not hold: the search index and the PDFs.
set -e
host="$1"
[ -n "$host" ] || { echo "usage: sh deploy/push_to_vm.sh ubuntu@IP"; exit 1; }
cd "$(dirname "$0")/.."
ssh_opts="-o StrictHostKeyChecking=accept-new"  # a new VM has a new key and often a new IP

ssh $ssh_opts "$host" 'mkdir -p ~/fabrik/index'
git archive HEAD | ssh $ssh_opts "$host" 'tar -x -C ~/fabrik'
scp $ssh_opts index/units.db index/emb.npy index/table_positions.json "$host":~/fabrik/index/
scp $ssh_opts ./*.pdf "$host":~/fabrik/
ssh $ssh_opts "$host" 'sh ~/fabrik/deploy/setup_vm.sh'
