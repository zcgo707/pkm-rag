#!/bin/bash
source ~/miniconda3/etc/profile.d/conda.sh
conda activate cloudy
cd /mnt/d/pkm-rag
python web_server.py
