#!/bin/bash
# Samples, every 10 s, the RSS (kB) of every process whose command line mentions the pilot scratch or a FreeSurfer/FSL/ANTs
# tool, plus the total, until the driver's pid file process exits or 7200 s pass (bounded).
OUT=/data1/test/readyneuro/ext1_pilot/build/mem_samples.tsv
PIDFILE=/data1/test/readyneuro/ext1_pilot/build/driver.pid
echo -e "time\tpid\trss_kb\tcmd" > "$OUT"
for i in $(seq 1 720); do
  [ -f "$PIDFILE" ] && ! kill -0 "$(cat "$PIDFILE")" 2>/dev/null && break
  ts=$(date +%s)
  ps -u test -o pid=,rss=,args= | grep -E "ext1_pilot|mri_synth|mcflirt|N4Bias|mri_convert|mri_mask|lta_convert|preprocess/openneuro.py" \
    | grep -v -E "grep|mem_sampler" | awk -v t="$ts" '{pid=$1; rss=$2; $1=""; $2=""; print t"\t"pid"\t"rss"\t"substr($0,1,200)}' >> "$OUT"
  sleep 10
done
