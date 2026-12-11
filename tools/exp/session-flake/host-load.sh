#!/bin/bash
# Keep the host busy while boot-loop.py runs: N CPU spinners (default 12 of
# the 22 threads) at normal priority. Stops when the file STOP
# (default ~/w18loop/STOP) exists or after HOURS (default 12).
N=${1:-12}; HOURS=${2:-12}; STOP=${STOP:-$HOME/w18loop/STOP}
rm -f "$STOP"
pids=()
for _ in $(seq "$N"); do
    ( end=$((SECONDS + HOURS * 3600)); while [ ! -e "$STOP" ] && [ $SECONDS -lt $end ]; do
          for _ in $(seq 200000); do :; done; done ) &
    pids+=($!)
done
echo "host load: $N spinners (pids ${pids[*]}); touch $STOP to stop"
wait
