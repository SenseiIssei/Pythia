#!/usr/bin/env bash
# The lab's local language model (B4): llama.cpp's server with Qwen3 4B Instruct (GGUF Q4_K_M), container
# pythia-local-llm, reached on 127.0.0.1:8091 only. It words the briefing's summary line, the lab card's top line and
# tags the news (lab.ai.local); it decides nothing, never touches trading and never sees a key.
#
#   sudo /opt/pythia-ops/local-llm.sh [up|down|status|bench] [--models DIR] [--port N] [--units DIR]
#
#   up      (the default; job local-llm every 15 minutes) download the model once if it is missing (pinned file
#           and sha256, into --models, /srv/pythia-llm, outside the data store so no sync or backup carries it),
#           write the three systemd units below when they changed and keep the socket listening; never starts the
#           model itself. A container from the old always-on setup is removed first. Exit 1 when the model's
#           service failed on its last start (its journal lines go to the log), so the job turns red
#   down    stop the socket, the proxy and the container (the jobs fall back to the owner's PC or to their templates)
#   status  the socket, whether the model runs now, its memory now
#   bench   one short call through the socket (starts the model when it is down), the tokens a second it measured
#
# Started on demand (2026-12-09, the owner's rule: memory only for what is needed): systemd holds 127.0.0.1:8091
# (pythia-local-llm.socket, a few KB). The first connection starts pythia-local-llm.service, the container on
# 127.0.0.1:8092 (ready when /health answers, a few seconds from the page cache), and pythia-local-llm-proxy.service
# (systemd-socket-proxyd) hands the connection on. After IDLE without a connection the proxy exits, and the model's
# service, needed by nothing then (StopWhenUnneeded), stops the container: 0 bytes between the morning briefing,
# the news every 4 hours and the evening card, instead of about 2.4 GB all day. The jobs run in containers without
# docker, so they cannot start it themselves; through the socket they need not know.
#
# Limits: 3 CPUs at a low CPU share (256, other services first), 4 GB memory, no swap beyond it, read-only, no
# capabilities, the model folder read only. --no-repack keeps the weights in the mapped file (with repacking it held
# a second copy, 4.8 GB). Measured on the VPS with 3 threads: about 50 to 60 tokens a second in, 15 to 19 out,
# 3.2 GB at most.
set -euo pipefail

models=/srv/pythia-llm
units=/etc/systemd/system
cmd=up
name=pythia-local-llm
port=8091
backend=8092
idle=10min
image="ghcr.io/ggml-org/llama.cpp:server@sha256:5741ab30aae42af23ca57d9b98a6d4544cb09c21f372f92c5ee55312fa8b8b0c"
repo=unsloth/Qwen3-4B-Instruct-2507-GGUF
rev=a06e946bb6b655725eafa393f4a9745d460374c9
file=Qwen3-4B-Instruct-2507-Q4_K_M.gguf
sha=3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597
proxyd=/usr/lib/systemd/systemd-socket-proxyd
while [ $# -gt 0 ]; do
  case $1 in
    up|down|status|bench) cmd=$1 ;;
    --models) models=${2:?--models needs a folder}; shift ;;
    --port) port=${2:?--port needs a number}; shift ;;
    --units) units=${2:?--units needs a folder}; shift ;;
    -h|--help) sed -n '2,29p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
  shift
done

die() { echo "local-llm: $*" >&2; exit 1; }
command -v docker >/dev/null || die "docker is not installed"
command -v systemctl >/dev/null || die "systemctl is missing"
args=(-m "/models/$file" --host 0.0.0.0 --port 8080 --alias qwen3-4b-instruct -t 3 -c 4096 --parallel 1
      --no-repack --cache-ram 0)

running() { [ "$(docker container inspect -f '{{.State.Running}}' "$name" 2>/dev/null)" = true ]; }
mem() { docker stats --no-stream --format '{{.MemUsage}}' "$name" 2>/dev/null || echo "?"; }

case $cmd in
  down)
    systemctl disable --now "$name.socket" >/dev/null 2>&1 || true
    systemctl stop "$name-proxy.service" "$name.service" >/dev/null 2>&1 || true
    docker rm -f "$name" >/dev/null 2>&1 || true
    echo "local-llm: socket, proxy and $name stopped"
    exit 0 ;;
  status)
    sock=$(systemctl is-active "$name.socket" 2>/dev/null || true)
    if running; then
      echo "local-llm: socket ${sock:-unknown}, model running, $(mem)"
    else
      echo "local-llm: socket ${sock:-unknown}, model not running (starts on the next call)"
    fi
    exit 0 ;;
  bench)
    out=$(curl -s -m 180 -H 'Content-Type: application/json' "http://127.0.0.1:$port/v1/chat/completions" \
      -d '{"messages":[{"role":"user","content":"Write two short sentences about a quiet market day."}],"max_tokens":64}') \
      || die "no answer on 127.0.0.1:$port"
    echo "$out" | python3 -c 'import json,sys; t=json.load(sys.stdin).get("timings") or {}; print("local-llm: %s tokens in at %.1f/s, %s out at %.1f/s" % (t.get("prompt_n"), t.get("prompt_per_second") or 0, t.get("predicted_n"), t.get("predicted_per_second") or 0))'
    echo "local-llm: $(mem)"
    exit 0 ;;
esac

[ "$(id -u)" -eq 0 ] || die "run it as root (docker, systemd, $models)"
install -d -m 755 "$models"
if [ ! -f "$models/$file" ]; then
  echo "local-llm: downloading $file (about 2.5 GB)"
  tmp="$models/.$file.part"
  curl -fsSL --retry 3 -o "$tmp" "https://huggingface.co/$repo/resolve/$rev/$file" || { rm -f "$tmp"; die "download failed"; }
  echo "$sha  $tmp" | sha256sum -c --quiet - || { rm -f "$tmp"; die "sha256 of $file does not match, removed"; }
  chmod 644 "$tmp"
  mv "$tmp" "$models/$file"
fi

# The old setup ran the container always on (docker run -d --restart unless-stopped) on the socket's port.
if [ "$(docker container inspect -f '{{.HostConfig.RestartPolicy.Name}}' "$name" 2>/dev/null)" = unless-stopped ]; then
  docker rm -f "$name" >/dev/null
  echo "local-llm: removed the always-on $name, the socket takes 127.0.0.1:$port"
fi

# Something else on the port makes the socket fail (and would answer the jobs' calls with its own errors).
if [ "$(systemctl is-active "$name.socket" 2>/dev/null)" != active ] && (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
  holder=$(command -v ss >/dev/null && ss -Hltnp "sport = :$port" 2>/dev/null | tr -s ' ' | head -n 3 || true)
  die "port $port on 127.0.0.1 is taken by another program, $name.socket not started${holder:+: $holder}"
fi

changed=false
write() {   # write($file, $text): only when the text differs
  if [ "$(cat "$units/$1" 2>/dev/null)" != "$2" ]; then
    printf '%s\n' "$2" > "$units/$1"
    changed=true
  fi
}
install -d -m 755 "$units"
write "$name.socket" "[Unit]
Description=Pythia local language model, started on the first call (research/ops/local-llm.sh)

[Socket]
ListenStream=127.0.0.1:$port
Service=$name-proxy.service

[Install]
WantedBy=sockets.target"
write "$name-proxy.service" "[Unit]
Description=Pythia local language model, hands 127.0.0.1:$port on to the model and exits after $idle idle
Requires=$name.service
After=$name.service

[Service]
ExecStart=$proxyd --exit-idle-time=$idle 127.0.0.1:$backend
PrivateTmp=yes"
write "$name.service" "[Unit]
Description=Pythia local language model (llama.cpp, Qwen3 4B), stopped when no proxy needs it
StopWhenUnneeded=yes

[Service]
ExecStartPre=-/usr/bin/docker rm -f $name
ExecStart=/usr/bin/docker run --rm --name $name --label pythia.llm=on-demand --cpus 3 --cpu-shares 256 --memory 4g --memory-swap 4g -p 127.0.0.1:$backend:8080 -v $models:/models:ro --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --log-opt max-size=10m --log-opt max-file=3 $image ${args[*]}
ExecStartPost=/usr/bin/curl -fs -o /dev/null -m 2 --retry 120 --retry-delay 1 --retry-connrefused --retry-all-errors http://127.0.0.1:$backend/health
ExecStop=/usr/bin/docker stop -t 10 $name
TimeoutStartSec=180
TimeoutStopSec=30"
if $changed; then
  systemctl daemon-reload
  echo "local-llm: units written to $units"
fi
systemctl enable --now "$name.socket" >/dev/null
if systemctl is-failed --quiet "$name.service"; then
  journalctl -u "$name.service" -n 20 --no-pager >&2 2>/dev/null || true
  systemctl reset-failed "$name.service" >/dev/null 2>&1 || true
  die "$name.service failed on its last start (journalctl -u $name.service)"
fi
echo "local-llm: $name.socket on 127.0.0.1:$port, the model starts on the first call and stops after $idle idle"
