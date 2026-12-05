"""Ukur memori pribadi (commit) yang dipakai tiap komponen Emma."""

import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
        (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                       "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                                       "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]


ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]


def private_mb():
    c = PMC(cb=ctypes.sizeof(PMC))
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.PrivateUsage / 2**20


last = private_mb()


def step(label):
    global last
    now = private_mb()
    print(f"{label:38s} +{now - last:7.0f} MB  (total {now:6.0f} MB)", flush=True)
    last = now


import numpy  # noqa: E402
step("numpy (OpenBLAS 1 thread)")
from google import genai  # noqa: E402,F401
import sounddevice  # noqa: E402,F401
step("genai + sounddevice")
import onnxruntime as rt  # noqa: E402
from kokoro_onnx import Kokoro  # noqa: E402
rt.set_default_logger_severity(3)
opts = rt.SessionOptions()
opts.enable_cpu_mem_arena = False
opts.enable_mem_pattern = False
opts.intra_op_num_threads = 4
sess = rt.InferenceSession("models/kokoro-v1.0.fp16.onnx", sess_options=opts, providers=["CPUExecutionProvider"])
kok = Kokoro.from_session(sess, "models/voices-v1.0.bin")
from jarvis.tts import KokoroTTS, fix_speed_dtype  # noqa: E402
fix_speed_dtype(kok)
voice = KokoroTTS(kokoro=kok)
step("Kokoro hemat dimuat")
import time  # noqa: E402
t = time.time()
voice.synthesize("Good morning, sir! Emma is up and ready. What's the plan today?")
step(f"Kokoro bicara 1x ({time.time() - t:.2f} s)")
for _ in range(3):
    voice.synthesize("Here is a much longer sentence so that the speech model has to work on a bigger input than before.")
step("Kokoro setelah 3 kalimat panjang")
from vosk import Model, SetLogLevel  # noqa: E402
SetLogLevel(-1)
Model("models/vosk-model-small-en-us-0.15")
step("vosk Model kecil (sekali)")
