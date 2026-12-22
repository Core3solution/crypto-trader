#!/bin/sh
# Uso: TFM_PESOS=/pasta/com/model.safetensors ./rodar_tudo.sh [opções do rodar_timesfm.py]
set -e
cd "$(dirname "$0")"
: "${TFM_PESOS:?defina TFM_PESOS com a pasta que contém model.safetensors}"
.venv/bin/python rodar_baselines.py > /dev/null
.venv/bin/python rodar_timesfm.py "$@"
.venv/bin/python comparar.py
