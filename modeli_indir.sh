#!/usr/bin/env bash
# Gömülü kontrol modelini indirir.  Kullanım: ./modeli_indir.sh [kucuk|orta|buyuk]
set -e; mkdir -p modeller; cd modeller
case "${1:-orta}" in
  kucuk) curl -L -o kontrol.gguf https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q8_0.gguf ;;   # ~1.8 GB, 4 GB RAM
  orta)  curl -L -o kontrol.gguf https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf ;;     # ~2.5 GB, 6 GB RAM
  buyuk) echo "Qwen4-35B-A3B (~36 GB indirme, ~22 GB bellek): vLLM ya da 'llama serve -hf unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M' ile sunucu açın,"
         echo "sonra: python -m motor sor \"istek\" --uzak http://127.0.0.1:8080/v1 --model-adi qwen4-35b-a3b" ;;
esac
