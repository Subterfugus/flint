#!/bin/bash
# runjob.sh JOB [TIMEOUT]: on the host, hand a job to the VM's test agent and print its output.
T=${T:-$HOME/flint-unplugd/unplugd-test}; J=$(dirname "$0")/jobs
rm -f $T/results/job.out; cp $J/$1 $T/queue/next.sh
for i in $(seq ${2:-90}); do [ -f $T/results/job.out ] && { cat $T/results/job.out; exit 0; }; sleep 1; done
echo "TIMEOUT waiting for job $1"; exit 1
