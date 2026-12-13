#!/bin/zsh
# Set S4 model runs (§26.3), strictly sequential: one LM Studio job at a time.
set -e
R=/Users/alberto/Documents/projects/iBeto; D=$R/docs/research/data/stageS4; P=~/ibeto-data/packs
G=(--models ibm/granite-4-h-micro --set dev_de_s4 --system app --n 3 --temperature 0.3 --quiet)
cd $R
uv run python scripts/bench_correctness.py $G[@] --pack $P/de.pack.v2f2.sqlite --out $D/f2_dev_de_s4.json
uv run python scripts/bench_correctness.py $G[@] --pack $P/de.pack.v2f2aux3.sqlite --out $D/a3_dev_de_s4.json
cd /tmp/ibeto-s4-a2
uv run python scripts/bench_correctness.py $G[@] --pack $P/de.pack.v2f2aux2.sqlite --out $D/a2_dev_de_s4.json
cd $R
for c in f2 a3 a2; do
  uv run python scripts/bench_correctness.py --regrade $D/${c}_dev_de_s4.json --judge llama-3.3-70b-instruct \
    --rubric task-v2 --quiet --out $D/${c}_dev_de_s4.task-v2.json
done
echo ALL DONE
