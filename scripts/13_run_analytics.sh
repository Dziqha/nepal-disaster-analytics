#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

mkdir -p "${PROJECT_ROOT}/output/logs"

podman exec nepal-spark spark-submit --master 'local[4]' /workspace/jobs/run_analytics.py \
  2>&1 | tee "${PROJECT_ROOT}/output/logs/run_analytics.log"
