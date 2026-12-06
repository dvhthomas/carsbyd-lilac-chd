#!/usr/bin/env bash
set -euo pipefail

# CarsByD Lilac — One-Command CHD Lifecycle & Cost-Control Script
#
# Usage:
#   ./scripts/lilac_chd.sh start     # Start GCP VM, boot dual-screen CHD + Workbench, open local tunnel
#   ./scripts/lilac_chd.sh stop      # Gracefully stop CHD + Workbench, close tunnel, stop GCP VM ($0/hr compute)
#   ./scripts/lilac_chd.sh status    # Check GCP VM, Cuttlefish, Workbench, and local tunnel status
#   ./scripts/lilac_chd.sh tunnel    # Reconnect local browser tunnel (localhost:8443 + localhost:8090)
#   ./scripts/lilac_chd.sh deploy    # Sync local Kotlin edits -> Gradle build -> adb install -> relaunch -> Mobly
#   ./scripts/lilac_chd.sh destroy   # Delete GCP VM + 150GB disk for literal $0.00/mo (prompts for confirmation)

PROJECT="${LILAC_PROJECT:-carsbyd-lilac-chd}"
ZONE="${LILAC_ZONE:-us-central1-a}"
VM="${LILAC_VM:-lilac-chd-host}"
SSH_USER="${LILAC_SSH_USER:-$USER}"
SSH_KEY="${LILAC_SSH_KEY:-$HOME/.ssh/google_compute_engine}"
TUNNEL_PID_FILE="${TMPDIR:-/tmp}/lilac_chd_tunnel.pid"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

SSH_OPTS=(-o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=8 -i "$SSH_KEY")

vm_status() {
  gcloud compute instances describe "$VM" \
    --project="$PROJECT" --zone="$ZONE" \
    --format="value(status)" --quiet 2>/dev/null || echo "NOT_FOUND"
}

vm_ip() {
  gcloud compute instances describe "$VM" \
    --project="$PROJECT" --zone="$ZONE" \
    --format="value(networkInterfaces[0].accessConfigs[0].natIP)" --quiet 2>/dev/null || true
}

wait_for_ssh() {
  local ip="$1"
  echo ">>> Waiting for SSH on $SSH_USER@$ip ..."
  for _ in $(seq 1 30); do
    if ssh "${SSH_OPTS[@]}" "$SSH_USER@$ip" "echo ok" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  echo "ERROR: SSH did not become ready on $ip" >&2
  exit 1
}

stop_local_tunnel() {
  if [ -f "$TUNNEL_PID_FILE" ]; then
    local pid
    pid="$(cat "$TUNNEL_PID_FILE")"
    if kill -0 "$pid" 2>/dev/null; then
      echo ">>> Stopping local SSH tunnel (PID $pid)..."
      kill "$pid" 2>/dev/null || true
    fi
    rm -f "$TUNNEL_PID_FILE"
  fi
  # Clean up any orphaned port-forward SSH sessions for this VM
  pkill -f "8443:127.0.0.1:8443.*8090:127.0.0.1:8090" 2>/dev/null || true
}

start_local_tunnel() {
  local ip="$1"
  stop_local_tunnel
  echo ">>> Opening local SSH tunnel (8443, 1443, 8090 -> $ip)..."
  ssh "${SSH_OPTS[@]}" \
    -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
    -f -N \
    -L 8443:127.0.0.1:8443 \
    -L 1443:127.0.0.1:1443 \
    -L 8090:127.0.0.1:8090 \
    "$SSH_USER@$ip"
  pgrep -f "8443:127.0.0.1:8443.*8090:127.0.0.1:8090" | head -n 1 > "$TUNNEL_PID_FILE" || true
}

cmd_start() {
  local st
  st="$(vm_status)"
  if [ "$st" = "NOT_FOUND" ]; then
    echo "ERROR: VM '$VM' not found in project '$PROJECT' ($ZONE)." >&2
    echo "See docs/LAB_NOTES.md to provision it first." >&2
    exit 1
  fi

  if [ "$st" != "RUNNING" ]; then
    echo ">>> Starting GCP VM '$VM' (was $st)..."
    gcloud compute instances start "$VM" --project="$PROJECT" --zone="$ZONE" --quiet
  else
    echo ">>> GCP VM '$VM' is already RUNNING."
  fi

  local ip
  ip="$(vm_ip)"
  wait_for_ssh "$ip"

  echo ">>> Ensuring Cuttlefish CHD, Host Workbench, and Kotlin Lilac apps are running..."
  ssh "${SSH_OPTS[@]}" "$SSH_USER@$ip" 'set -e
    # 1. Start Cuttlefish if not already running
    if ! pgrep -f "run_cvd" >/dev/null 2>&1; then
      echo ">>> Booting dual-screen Cuttlefish CHD..."
      sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0 >/dev/null 2>&1 || true
      cd "$HOME/cf_lilac"
      HOME="$HOME/cf_lilac" ./bin/launch_cvd --daemon \
        --cpus=4 --memory_mb=6144 \
        --display=width=1920,height=720,dpi=160 \
        --display=width=1920,height=1080,dpi=160 \
        --report_anonymous_usage_stats=n
    else
      echo ">>> Cuttlefish CHD already running."
    fi

    # 2. Wire ADB + reverse tunnel to Host Workbench
    adb connect 127.0.0.1:6520 >/dev/null
    adb -s 127.0.0.1:6520 wait-for-device
    adb -s 127.0.0.1:6520 reverse tcp:8090 tcp:8090

    # 3. Start Host SDV Workbench (:8090) if not running
    if ! curl -fsS http://127.0.0.1:8090/api/state >/dev/null 2>&1; then
      nohup env ADB_BIN=adb LILAC_PORT=8090 LILAC_ROOT="$HOME/carsbyd-lilac" \
        "$HOME/carsbyd-lilac/venv/bin/python" "$HOME/carsbyd-lilac/host/lilac_fake_vehicle.py" \
        > "$HOME/carsbyd-lilac/fake_vehicle.log" 2>&1 </dev/null &
      echo $! > "$HOME/carsbyd-lilac/fake_vehicle.pid"
      sleep 2
    fi

    # 4. Launch Kotlin Cluster (Display 3) + Car App Library Cockpit (Display 4)
    adb -s 127.0.0.1:6520 shell cmd uimode night yes >/dev/null || true
    adb -s 127.0.0.1:6520 shell am start --display 3 -n com.carsbyd.lilac.cluster/.ClusterActivity >/dev/null
    adb -s 127.0.0.1:6520 shell am start --display 4 -n com.carsbyd.lilac.cockpit/androidx.car.app.activity.CarAppActivity >/dev/null
  '

  start_local_tunnel "$ip"

  echo ""
  echo "=================================================================="
  echo "  CarsByD Lilac CHD is LIVE!"
  echo "  • Cuttlefish Dual-Screen WebRTC : https://localhost:8443"
  echo "  • SDV Workbench & Mobly Runner  : http://localhost:8090"
  echo "  • Stop & pause billing anytime  : ./scripts/lilac_chd.sh stop"
  echo "=================================================================="
}

cmd_stop() {
  stop_local_tunnel

  local st ip
  st="$(vm_status)"
  if [ "$st" = "RUNNING" ]; then
    ip="$(vm_ip)"
    if [ -n "$ip" ]; then
      echo ">>> Gracefully shutting down Cuttlefish CHD and Host Workbench on $ip..."
      ssh "${SSH_OPTS[@]}" "$SSH_USER@$ip" '
        if [ -f "$HOME/carsbyd-lilac/fake_vehicle.pid" ]; then
          kill "$(cat "$HOME/carsbyd-lilac/fake_vehicle.pid")" 2>/dev/null || true
          rm -f "$HOME/carsbyd-lilac/fake_vehicle.pid"
        fi
        if [ -x "$HOME/cf_lilac/bin/stop_cvd" ]; then
          HOME="$HOME/cf_lilac" "$HOME/cf_lilac/bin/stop_cvd" 2>/dev/null || true
        fi
        cvd reset -y 2>/dev/null || true
        sync
      ' || true
    fi
    echo ">>> Stopping GCP VM '$VM' (compute billing drops to \$0.00/hr)..."
    gcloud compute instances stop "$VM" --project="$PROJECT" --zone="$ZONE" --quiet
  else
    echo ">>> GCP VM '$VM' is already $st."
  fi

  echo ""
  echo "=================================================================="
  echo "  CarsByD Lilac CHD stopped cleanly."
  echo "  • Compute cost (CPU/RAM) : \$0.00/hr"
  echo "  • Disk retention note    : 150GB pd-balanced disk persists for fast"
  echo "                             restart (~$0.50/day). Run 'destroy' for \$0.00 total."
  echo "=================================================================="
}

cmd_tunnel() {
  local st ip
  st="$(vm_status)"
  if [ "$st" != "RUNNING" ]; then
    echo "ERROR: VM '$VM' is $st. Run './scripts/lilac_chd.sh start' first." >&2
    exit 1
  fi
  ip="$(vm_ip)"
  start_local_tunnel "$ip"
  echo "Tunnel ready: https://localhost:8443  |  http://localhost:8090"
}

cmd_deploy() {
  local st ip
  st="$(vm_status)"
  if [ "$st" != "RUNNING" ]; then
    echo "ERROR: VM '$VM' is $st. Run './scripts/lilac_chd.sh start' first." >&2
    exit 1
  fi
  ip="$(vm_ip)"
  echo ">>> Syncing repo to $SSH_USER@$ip:~/carsbyd-lilac/ ..."
  rsync -az --exclude='.git' --exclude='apps/.gradle' --exclude='apps/*/build' \
    -e "ssh ${SSH_OPTS[*]}" "$REPO_ROOT/" "$SSH_USER@$ip:~/carsbyd-lilac/"

  echo ">>> Validating Treble/Kotlin rules, building APKs via Gradle, deploying & running Mobly..."
  ssh "${SSH_OPTS[@]}" "$SSH_USER@$ip" 'set -e
    python3 "$HOME/carsbyd-lilac/.agents/skills/sdv-feature-integration/scripts/validate_treble.py"
    bash "$HOME/carsbyd-lilac/scripts/build_apks.sh"
    adb connect 127.0.0.1:6520 >/dev/null
    adb -s 127.0.0.1:6520 install -r -g "$HOME/carsbyd-lilac/out/LilacClusterApp.apk"
    adb -s 127.0.0.1:6520 install -r -g "$HOME/carsbyd-lilac/out/LilacCockpitApp.apk"
    adb -s 127.0.0.1:6520 shell am force-stop com.carsbyd.lilac.cockpit
    adb -s 127.0.0.1:6520 shell am start --display 3 -n com.carsbyd.lilac.cluster/.ClusterActivity
    adb -s 127.0.0.1:6520 shell am start --display 4 -n com.carsbyd.lilac.cockpit/androidx.car.app.activity.CarAppActivity
    sleep 3
    python3 "$HOME/carsbyd-lilac/.agents/skills/sdv-feature-integration/scripts/run_mobly.py" all
  '
}

cmd_status() {
  local st ip
  st="$(vm_status)"
  ip="$(vm_ip)"
  echo "GCP VM ($VM / $PROJECT / $ZONE): $st ${ip:+($ip)}"
  if [ -f "$TUNNEL_PID_FILE" ] && kill -0 "$(cat "$TUNNEL_PID_FILE")" 2>/dev/null; then
    echo "Local SSH tunnel: RUNNING (PID $(cat "$TUNNEL_PID_FILE")) -> https://localhost:8443 | http://localhost:8090"
  else
    echo "Local SSH tunnel: STOPPED"
  fi
  if [ "$st" = "RUNNING" ] && [ -n "$ip" ]; then
    ssh "${SSH_OPTS[@]}" "$SSH_USER@$ip" '
      echo "Cuttlefish run_cvd : $(pgrep -f run_cvd >/dev/null && echo RUNNING || echo STOPPED)"
      echo "SDV Workbench :8090: $(curl -fsS http://127.0.0.1:8090/api/state >/dev/null 2>&1 && echo RUNNING || echo STOPPED)"
    ' || true
  fi
}

cmd_destroy() {
  echo "WARNING: This permanently deletes GCP VM '$VM' AND its 150GB boot disk in '$PROJECT' ($ZONE)."
  echo "All source code is safe in GitHub; only the VM's downloaded Cuttlefish images & Gradle cache will be deleted."
  read -r -p "Type YES to permanently delete '$VM' for \$0.00/month total cost: " confirm
  if [ "$confirm" != "YES" ]; then
    echo "Aborted."
    exit 0
  fi
  cmd_stop
  gcloud compute instances delete "$VM" --project="$PROJECT" --zone="$ZONE" --delete-disks=all --quiet
  echo "Deleted '$VM' and all attached disks. Ongoing GCP cost is now \$0.00."
}

case "${1:-}" in
  start)   cmd_start ;;
  stop)    cmd_stop ;;
  tunnel)  cmd_tunnel ;;
  deploy)  cmd_deploy ;;
  status)  cmd_status ;;
  destroy) cmd_destroy ;;
  *)
    echo "Usage: $0 {start|stop|status|tunnel|deploy|destroy}" >&2
    exit 1
    ;;
esac
