#!/usr/bin/env bash
set -euo pipefail

BASE_URL="http://127.0.0.1:20128"
COMBO="studio-auto"

read -rsp "OmniRoute API Key: " API_KEY
echo

MODELS=(
  "cxa/gpt-6-sol"
  "gemini/gemini-3.5-flash-lite"
  "openrouter/recursive/flint-v1.1:free"
  "openrouter/particle-ai/particle-1:free"
  "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free"
  "gemini/gemini-3.1-flash-lite-preview"
)

PASSED=()

echo "===== 모델 일괄 테스트 ====="

for MODEL in "${MODELS[@]}"; do
  echo "Testing: $MODEL"

  BODY=$(python3 -c '
import json, sys
print(json.dumps({
    "model": sys.argv[1],
    "messages": [
        {"role": "user", "content": "Reply only OK"}
    ],
    "stream": False
}))
' "$MODEL")

  if RESULT=$(curl -fsS --max-time 60 \
    "$BASE_URL/v1/chat/completions" \
    -H "Authorization: Bearer $API_KEY" \
    -H "Content-Type: application/json" \
    -H "X-OmniRoute-No-Cache: true" \
    -H "x-omniroute-no-memory: true" \
    -d "$BODY"); then

    if printf '%s' "$RESULT" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
    content = d["choices"][0]["message"]["content"]
    sys.exit(0 if isinstance(content, str)
             and content.strip() and not d.get("error") else 1)
except Exception:
    sys.exit(1)
'; then
      PASSED+=("$MODEL")
      echo "PASS: $MODEL"
    else
      echo "FAIL: Empty or invalid response"
    fi
  else
    echo "FAIL: API error or timeout"
  fi

  sleep 2
done

unset API_KEY

echo
echo "===== 정상 모델 목록 ====="
printf '%s\n' "${PASSED[@]}"

if [ "${#PASSED[@]}" -lt 2 ]; then
  echo "정상 모델 부족. Combo 생성을 중단합니다."
  exit 1
fi

MODEL_LIST=$(IFS=,; echo "${PASSED[*]}")

echo
echo "===== Priority Combo 생성 ====="

omniroute combo create "$COMBO" \
  --strategy priority \
  --models "$MODEL_LIST"

echo
echo "===== 설정 완료 ====="
echo "Combo: $COMBO"
echo "실행: omniroute run codex --model $COMBO"

