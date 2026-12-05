"""Bandingkan kecepatan & memori Kokoro untuk beberapa pengaturan ONNX."""

import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import onnxruntime as rt  # noqa: E402
from kokoro_onnx import Kokoro  # noqa: E402

from jarvis.tts import KokoroTTS, fix_speed_dtype  # noqa: E402

rt.set_default_logger_severity(3)
TEXT = "Good morning, sir! Emma is up and ready. What's the plan today?"
mode = sys.argv[1]
opts = rt.SessionOptions()
if mode == "hemat-arena":
    opts.add_session_config_entry("session.use_device_allocator_for_initializers", "1")
    opts.enable_mem_pattern = False
    opts.enable_mem_reuse = True
elif mode == "pola-off":
    opts.enable_mem_pattern = False
elif mode != "bawaan":
    opts.enable_cpu_mem_arena = False
    opts.enable_mem_pattern = False
    opts.intra_op_num_threads = int(mode)
sess = rt.InferenceSession("models/kokoro-v1.0.fp16.onnx", sess_options=opts, providers=["CPUExecutionProvider"])
kok = Kokoro.from_session(sess, "models/voices-v1.0.bin")
fix_speed_dtype(kok)
voice = KokoroTTS(kokoro=kok)
voice.synthesize("Warm up.")
times = []
for _ in range(3):
    t = time.time()
    voice.synthesize(TEXT)
    times.append(time.time() - t)
import ctypes  # noqa: E402
from ctypes import wintypes  # noqa: E402

class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
        (n, ctypes.c_size_t) for n in ("a", "b", "c", "d", "e", "f", "g", "h", "PrivateUsage")]

ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
c = PMC(cb=ctypes.sizeof(PMC))
ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb)
print(f"{mode:7s}: {min(times):.2f} s per kalimat, memori {c.PrivateUsage / 2**20:.0f} MB")
