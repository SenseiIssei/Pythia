#!/usr/bin/env bash
# Hourly check of everything Pythia runs on the VPS, written to
# /srv/pythia-data/_health/system.json for the Lab page: containers, streams,
# every job of the job table (jobs.py checks), paper books, models, market
# data, disk and data growth per dataset. It looks, it never restarts
# anything; the only files it writes are the health and job status files.
#
#   install: research/ops/deploy_ops.sh; runs as the job "health" of jobs.yaml
set -uo pipefail

main() {
  local data=${PYTHIA_HEALTH_DATA:-/srv/pythia-data}
  local out="$data/_health/system.json"
  local now today
  now=$(date -u +%s)
  today=$(date -u +%F)
  local checks=()

  add() { # name ok detail
    local d=${3//\\/\/}
    d=${d//\"/\'}
    checks+=("{\"name\":\"$1\",\"ok\":$2,\"detail\":\"$d\"}")
  }

  for c in pythia-recorder pythia-server pythia-autopilot pythia-pumpfun-live; do
    # The owner's off switch for the live bot: a stopped bot is then on purpose, not a fault.
    if [ "$c" = pythia-pumpfun-live ] && [ -f /etc/pythia/pumpfun-live.off ]; then
      add "$c" true "switched off by the owner since $(cut -c1-16 /etc/pythia/pumpfun-live.off)"
      continue
    fi
    if [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = "true" ]; then
      add "$c" true "running since $(docker inspect -f '{{.State.StartedAt}}' "$c" | cut -c1-16)"
    else
      add "$c" false "not running"
    fi
  done

  # The practice autopilot engine (127.0.0.1:8788): each autopilot's state and
  # result. A stop by a rule is not a failure; an engine that does not answer is.
  local ap
  ap=$(curl -s -m 10 127.0.0.1:8788/api/state | python3 -c "
import json, sys
a = json.load(sys.stdin).get('autopilots') or []
if not a:
    print('true|no autopilot started'); sys.exit()
print('true|' + '; '.join('%s %s, %+.2f %% since %s' % (x['config']['name'], x['state'], x['pnlPct'], x['config']['mode']) for x in a[:3]))
" 2>/dev/null)
  case "$ap" in
    true\|*) add "autopilot" true "${ap#true|}" ;;
    *) add "autopilot" false "no answer from the autopilot engine" ;;
  esac

  # The engine of the second paper account (127.0.0.1:8789), only where it runs.
  if docker inspect pythia-safe >/dev/null 2>&1; then
    local safe
    safe=$(curl -s -m 10 127.0.0.1:8789/api/state | python3 -c "
import json, sys
a = json.load(sys.stdin).get('autopilots') or []
if not a:
    print('true|no autopilot started'); sys.exit()
print('true|' + '; '.join('%s %s, %+.2f %%' % (x['config']['name'], x['state'], x['pnlPct']) for x in a[:3]))
" 2>/dev/null)
    case "$safe" in
      true\|*) add "safe account" true "${safe#true|}" ;;
      *) add "safe account" false "no answer from the safe account's engine" ;;
    esac
  fi

  # Recorder: every stream fresh, status written in the last five minutes
  local st="$data/_health/status.json"
  if [ -f "$st" ]; then
    local age=$(( now - $(stat -c %Y "$st") ))
    local ok
    ok=$(python3 -c "import json;s=json.load(open('$st'));print('true' if s['ok'] else 'false')" 2>/dev/null || echo false)
    if [ "$age" -lt 300 ] && [ "$ok" = "true" ]; then
      add "recorder streams" true "all streams fresh"
    else
      add "recorder streams" false "status $ok, written ${age}s ago"
    fi
  else
    add "recorder streams" false "no status file"
  fi

  # Every job of the table (research/ops/jobs.yaml): late, failing, blocked or
  # stuck goes red. Also the disk and each dataset's size, growth and limit.
  # jobs.py writes _health/jobs.json on the way, which the Lab page shows.
  local jobs_py=${PYTHIA_JOBS_PY:-/opt/pythia-ops/jobs.py}
  local have_jobs=false
  if [ -f "$jobs_py" ]; then
    local lines
    if lines=$(python3 "$jobs_py" checks 2>&1); then
      have_jobs=true
      while IFS=$'\t' read -r name ok detail; do
        [ -n "$name" ] && add "$name" "$ok" "$detail"
      done <<< "$lines"
    else
      add "job table" false "jobs.py checks failed: $(printf '%s' "$lines" | tail -1)"
    fi
  else
    add "job table" false "$jobs_py not installed"
  fi

  # Paper books: a row for today once their run time has passed (04:00 to 06:15 UTC + margin)
  local hour
  hour=$(date -u +%H)
  for b in tsmom tsmom_regime tsmom_top20 breakout_top10 tsmom_tranches m4_ls m4_perps m4_hl_small m4_hl_5x5 picks_ls picks_ls_v2; do
    local j="$data/paper/$b/journal.csv"
    local last
    last=$(tail -1 "$j" 2>/dev/null | cut -d, -f1)
    local due=4
    case $b in m4_hl_*) due=7 ;; picks_ls*|m4_ls|m4_perps) due=6 ;; tsmom_top20|breakout_top10|tsmom_tranches) due=5 ;; esac
    if [ "$last" = "$today" ] || { [ "$hour" -lt "$due" ] && [ "$last" = "$(date -u -d yesterday +%F)" ]; }; then
      add "paper $b" true "last row $last"
    else
      add "paper $b" false "last row ${last:-none}, expected $today"
    fi
  done

  # Pokemon cards (07:05 UTC; a slow API day with retries can take until about
  # 10:00): only once the job is installed, i.e. the lake exists
  if [ -d "$data/pokemon" ]; then
    local pj
    pj=$(tail -1 "$data/pokemon/paper/journal.csv" 2>/dev/null | cut -d, -f1)
    if [ "$pj" = "$today" ] || { [ "$hour" -lt 10 ] && [ "$pj" = "$(date -u -d yesterday +%F)" ]; }; then
      add "pokemon cards" true "last run $pj"
    else
      add "pokemon cards" false "last run ${pj:-none}, expected $today"
    fi
  fi

  # Trending watcher: a snapshot in the last 45 minutes (cron every 15)
  local tj="$data/reports/trending/latest.json"
  if [ -f "$tj" ] && [ $(( now - $(stat -c %Y "$tj") )) -lt 2700 ]; then
    add "trending watcher" true "last snapshot $(date -u -d @"$(stat -c %Y "$tj")" +%H:%M) UTC"
  else
    add "trending watcher" false "no snapshot in the last 45 minutes"
  fi

  # Shadow model service answers and is live
  local ml
  ml=$(curl -s -m 5 127.0.0.1:8787/api/ml/status | python3 -c "import json,sys;s=json.load(sys.stdin);print(s['state'], s['shadow']['scored'])" 2>/dev/null)
  case "$ml" in
    live*) add "volatility model" true "live, ${ml#live } coin-hours scored" ;;
    *) add "volatility model" false "state: ${ml:-no answer}" ;;
  esac

  # Engine market data: every crypto market's quotes and candles fresh, which
  # source each kind is on, and failovers in the last 24 h (dataHealth in /api/state)
  local md
  md=$(curl -s -m 10 127.0.0.1:8787/api/state | python3 -c "
import json, sys
h = json.load(sys.stdin).get('dataHealth') or {}
if not h.get('running'):
    print('false|feeds not running'); sys.exit()
parts = []
for k in h.get('kinds', []):
    if not k.get('sources'):
        continue
    parts.append('%s on %s, %ss old, %d of %d stale, %d failovers in 24h' % (
        k['kind'], k.get('active') or 'nothing', k.get('lastUpdateAgeSec'),
        len(k.get('stale', [])), k.get('markets', 0), k.get('failovers24h', 0)))
s = h.get('stream') or {}
if s.get('enabled'):
    parts.append('stream %s, %d reconnects' % ('up' if s.get('connected') else 'down', s.get('reconnects', 0)))
print('%s|%s' % ('true' if h.get('ok') else 'false', '; '.join(parts)))
" 2>/dev/null)
  case "$md" in
    true\|*) add "market data" true "${md#true|}" ;;
    false\|*) add "market data" false "${md#false|}" ;;
    *) add "market data" false "no answer from the engine" ;;
  esac

  # CS2 collector (hourly at :12): the last run within three hours and both Skinport calls ok
  local cs
  cs=$(python3 -c "
import json, sys, time
from datetime import datetime, timezone
s = json.load(open('$data/cs2/collector.json'))
age = (time.time() - datetime.strptime(s['at'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp()) / 3600
ok = s.get('ok') and age < 3
print('%s|last run %s UTC, %s items, Steam %s of %s%s' % ('true' if ok else 'false', s['at'][:16], s.get('skinport_items'),
      s.get('steam_ok'), s.get('steam_requested'), ', rate limited' if s.get('steam_rate_limited') else ''))
" 2>/dev/null)
  case "$cs" in
    true\|*) add "cs2 collector" true "${cs#true|}" ;;
    false\|*) add "cs2 collector" false "${cs#false|}" ;;
    *) add "cs2 collector" false "no collector.json" ;;
  esac

  if [ "$have_jobs" = false ]; then
    local free
    free=$(df -BG --output=avail "$data" | tail -1 | tr -dc 0-9)
    if [ "${free:-0}" -gt 20 ]; then add "disk" true "${free} GB free"; else add "disk" false "only ${free} GB free"; fi
  fi

  local all=true
  for c in "${checks[@]}"; do case $c in *'"ok":false'*) all=false ;; esac; done
  local IFS=,
  printf '{"at":"%s","ok":%s,"checks":[%s]}\n' "$(date -u +%FT%TZ)" "$all" "${checks[*]}" > "$out.tmp" && mv "$out.tmp" "$out"

  # Push: not ok for two runs in a row posts once to the operator's webhook,
  # and once more when it is green again (notify.py, standard library only).
  # The webhook lives in the env file, never in this script or its log.
  local notify=${PYTHIA_NOTIFY_PY:-/opt/pythia-ops/notify.py}
  local envfile=${PYTHIA_ALERT_ENV:-/etc/pythia/alerts.env}
  if [ -f "$notify" ] && [ -r "$envfile" ]; then
    # shellcheck source=/dev/null
    ( set -a; . "$envfile"; set +a; python3 "$notify" --health "$out" ) || true
  fi
}

main "$@"
