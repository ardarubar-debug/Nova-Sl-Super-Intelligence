#!/usr/bin/env bash
# Eski komut: artık `superzeka model` kullan.  ./modeli_indir.sh [mini|kucuk|orta|buyuk]
exec superzeka model indir "${1:-orta}"
