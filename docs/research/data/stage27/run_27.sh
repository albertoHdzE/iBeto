#!/bin/zsh
# §27 V3 runs, strictly sequential: one LM Studio job at a time. On fired items the a4 answer is verdict_reply
# (no model call); the other items run the model as a3 does.
set -e
R=/Users/alberto/Documents/projects/iBeto; D=$R/docs/research/data/stage27; P=~/ibeto-data/packs
G=(--models ibm/granite-4-h-micro --system app --n 3 --temperature 0.3 --quiet --pack $P/de.pack.v2f2aux4.sqlite)
cd $R
for s in dev_de_s4 dev_de_s3; do
  uv run python scripts/bench_correctness.py $G[@] --set $s --out $D/a4_$s.json
done
for s in dev_de_s4 dev_de_s3; do
  uv run python scripts/bench_correctness.py --regrade $D/a4_$s.json --judge llama-3.3-70b-instruct \
    --rubric task-v2 --quiet --out $D/a4_$s.task-v2.json
done
echo ALL DONE
