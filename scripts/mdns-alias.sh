#!/usr/bin/env bash
# Publish an mDNS name (default llm.local) for this PC's current LAN IPv4 address,
# so phones on the same Wi-Fi can open http://llm.local:8080 without knowing the IP.
# Re-publishes automatically if the IP changes.
set -uo pipefail
NAME=${1:-llm.local}
current_ip() { ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<NF;i++) if($i=="src"){print $(i+1); exit}}'; }
pid=""
trap '[[ -n $pid ]] && kill $pid 2>/dev/null; exit 0' INT TERM
last=""
while true; do
  ip=$(current_ip)
  if [[ -n $ip && $ip != "$last" ]] || { [[ -n $pid ]] && ! kill -0 "$pid" 2>/dev/null; }; then
    [[ -n $pid ]] && kill "$pid" 2>/dev/null && wait "$pid" 2>/dev/null
    if [[ -n $ip ]]; then
      echo "publishing $NAME -> $ip"
      avahi-publish -a -R "$NAME" "$ip" & pid=$!
    fi
    last=$ip
  fi
  sleep 30
done
