#!/usr/bin/env bash
set -euo pipefail

NVIDIA_API_KEY="${NVIDIA_API_KEY:-}"
ASSISTANT_ID="176e8b4b-3194-4d36-8a30-22fb980f969a"
REVIEWER_ID="ede97ccd-bd12-477d-b1a3-c267a6654c57"
STATE_FILE="/var/lib/nim-model-rotator.idx"

CODING_POOL=(
  "nvidia/nemotron-3-ultra-550b-a55b"
  "nvidia/nemotron-3.5-super-vl-120b-a12b"
  "moonshotai/kimi-k3.1-pro"
  "mistralai/mistral-large-4-1t-a52b"
)

REVIEW_POOL=(
  "minimaxai/minimax-m3.1-flash"
  "z-ai/glm-5.3-flash"
  "nvidia/nemotron-3.5-lightning-30b-a3b"
  "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
)

probe_pool() {
  local -n pool=$1
  local -n out=$2
  for m in "${pool[@]}"; do
    resp=$(curl -s --max-time 10 https://integrate.api.nvidia.com/v1/chat/completions \
      -H "Authorization: Bearer $NVIDIA_API_KEY" \
      -H "Content-Type: application/json" \
      -d "{\"model\":\"$m\",\"messages\":[{\"role\":\"user\",\"content\":\"OK\"}],\"max_tokens\":20}" || true)
    if echo "$resp" | jq -e '.id != null' >/dev/null 2>&1; then
      out+=("$m")
    fi
  done
}

HEALTHY_CODING=()
HEALTHY_REVIEW=()
probe_pool CODING_POOL HEALTHY_CODING
probe_pool REVIEW_POOL HEALTHY_REVIEW

IDX=0
[ -f "$STATE_FILE" ] && IDX=$(cat "$STATE_FILE" 2>/dev/null || echo 0)
echo $((IDX + 1)) > "$STATE_FILE"

NC=${#HEALTHY_CODING[@]}
NR=${#HEALTHY_REVIEW[@]}

if [ "$NC" -gt 0 ]; then
  A_MODEL="nvidia/${HEALTHY_CODING[$((IDX % NC))]}"
  multica agent update "$ASSISTANT_ID" --model "$A_MODEL" >/dev/null
else
  A_MODEL="unchanged"
fi

if [ "$NR" -gt 0 ]; then
  R_MODEL="nvidia/${HEALTHY_REVIEW[$((IDX % NR))]}"
  multica agent update "$REVIEWER_ID" --model "$R_MODEL" >/dev/null
else
  R_MODEL="unchanged"
fi

echo "$(date -Is) CodingHealthy=$NC ($A_MODEL) | ReviewHealthy=$NR ($R_MODEL)"
