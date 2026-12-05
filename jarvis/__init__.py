"""Asisten suara pribadi (Emma)."""

import os

# OpenBLAS (dipakai numpy) memesan ratusan MB untuk banyak thread padahal asisten hampir
# tidak menghitung matriks. Satu thread cukup dan menghemat ~350 MB RAM. Harus sebelum numpy dimuat.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
