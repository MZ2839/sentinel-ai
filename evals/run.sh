#!/usr/bin/env bash
# Runs the evaluation and writes evals/results/. Needs Docker and Ollama. For example:
#   evals/run.sh                 every development case once
#   evals/run.sh --repeats 3     three times each, to see how much the answers vary
#   evals/run.sh --only rules    without the model
set -euo pipefail
cd "$(dirname "$0")/.."

# Your own user, so that the results do not belong to the container's.
exec docker compose run --rm --user "$(id -u):$(id -g)" \
    --env EVALS_COMMIT="$(git describe --always --dirty --abbrev=12)" evals "$@"
