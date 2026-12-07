#!/usr/bin/env bash
# Nova Sl kurulumu (Linux). Kullanım: ./kur.sh            → çekirdek
#                                       ./kur.sh yerel      → + gömülü lokal model desteği
set -e
cd "$(dirname "$0")"
python3 -m venv ~/.superzeka/venv
~/.superzeka/venv/bin/pip install -q --upgrade pip
if [ "$1" = "yerel" ]; then ~/.superzeka/venv/bin/pip install -q ".[yerel]"; else ~/.superzeka/venv/bin/pip install -q .; fi
mkdir -p ~/.local/bin && ln -sf ~/.superzeka/venv/bin/superzeka ~/.local/bin/superzeka
echo "Kuruldu. Deneme: superzeka dugumler"
echo "Model: bash modeli_indir.sh   ·   Şef ata: superzeka odacik ata sef --url ... --model-id ... --anahtar-env ..."
