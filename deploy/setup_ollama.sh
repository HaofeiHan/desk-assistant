#!/usr/bin/env bash
# Run ON THE PI, at home with internet:  bash ~/desk-assistant/deploy/setup_ollama.sh
# Installs Ollama, downloads two small Qwen2.5 models, measures their speed on this Pi,
# and switches Desk Assistant to the local model. No account and no API key involved.
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
MODELS=(qwen2.5:0.5b qwen2.5:1.5b)
USE_MODEL="${1:-qwen2.5:1.5b}"

if ! command -v ollama >/dev/null; then
  echo "== Installing Ollama (official installer from ollama.com) =="
  curl -fsSL https://ollama.com/install.sh | sh
fi

echo "== Ollama settings: local only, one model at a time, keep it in memory =="
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo tee /etc/systemd/system/ollama.service.d/desk-assistant.conf >/dev/null <<'CONF'
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_KEEP_ALIVE=-1"
Environment="OLLAMA_MAX_LOADED_MODELS=1"
Environment="OLLAMA_NUM_PARALLEL=1"
CONF
sudo systemctl daemon-reload
sudo systemctl enable --now ollama
sudo systemctl restart ollama
for _ in $(seq 1 30); do curl -fs http://127.0.0.1:11434/api/tags >/dev/null && break; sleep 1; done

for m in "${MODELS[@]}"; do
  echo "== Downloading $m =="
  ollama pull "$m"
done

echo "== Speed test on this Pi (one short answer per model) =="
for m in "${MODELS[@]}"; do
  curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"Break 'write the README' into 3 short steps.\",\"stream\":false,\"options\":{\"num_predict\":60}}" \
    | python3 -c "import json,sys; d=json.load(sys.stdin); ev=d.get('eval_count',0); dur=d.get('eval_duration',1)/1e9; tot=d.get('total_duration',0)/1e9; print(f'$m: {ev/dur:.1f} tokens/s, whole answer {tot:.1f} s')"
done

echo "== Switching Desk Assistant to $USE_MODEL =="
ENV="$DIR/.env"; [ -f "$ENV" ] || cp "$DIR/.env.example" "$ENV"
setkey() { if grep -q "^$1=" "$ENV"; then sed -i "s|^$1=.*|$1=$2|" "$ENV"; else echo "$1=$2" >> "$ENV"; fi; }
setkey LLM_PROVIDER ollama
setkey LLM_MODEL "$USE_MODEL"
setkey LLM_BASE_URL ""
sudo systemctl restart desk-assistant

echo
echo "Power check (must be 0x0): $(vcgencmd get_throttled 2>/dev/null || echo 'n/a')"
echo "Done. Use the smaller model instead:  bash $DIR/deploy/setup_ollama.sh qwen2.5:0.5b"
echo "Back to rules only: set LLM_PROVIDER=mock in $ENV, then  sudo systemctl restart desk-assistant"
