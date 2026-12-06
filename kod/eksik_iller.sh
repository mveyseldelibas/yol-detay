#!/bin/bash
# Zincirin islemedigi illeri bu klasorde uretir: ozellik -> detay -> nokta (Overpass). Bos RAM >= 1 GB beklenir.
cd "$(dirname "$0")"
export YD_ATLAS="${YD_ATLAS:-$(cd ../.. && pwd)/turkiye-3b-atlas}" PYTHONIOENCODING=utf-8
for n in "$@"; do
  while r=$(powershell -NoProfile -c "[int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB*10)"); [ "$r" -lt 10 ]; do echo "$n RAM $r/10 GB, bekleniyor"; sleep 120; done
  [ -f ../veri/ozellik_$n.parquet ] || python -W ignore -u ozellik.py $n || { echo "$n ozellik HATA"; continue; }
  [ -f ../veri/yol_detay_$n.parquet ] || python -W ignore -u detay.py $n || { echo "$n detay HATA"; continue; }
  [ -f ../veri/nokta_$n.parquet ] || python -W ignore -u nokta_cek.py $n || echo "$n nokta HATA"
done
echo bitti3
