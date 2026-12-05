"""Mikrofon dan speaker lewat sounddevice (PortAudio)."""

from __future__ import annotations

import asyncio
import queue
import sys
import threading
import time
from collections.abc import Awaitable, Callable

MIC_LOST = b""  # ditaruh di antrean mic saat stream mic berhenti mendadak


class MicUnavailable(Exception):
    """Mikrofon tidak ada atau tidak bisa dibuka."""


class MicStream:
    """Membaca mic 16 kHz mono int16 dan menaruh potongan bytes ke antrean asyncio."""

    def __init__(
        self,
        queue: asyncio.Queue[bytes],
        loop: asyncio.AbstractEventLoop,
        samplerate: int = 16000,
        blocksize: int = 1280,
        on_chunk: Callable[[bytes], None] | None = None,
    ) -> None:
        self._queue = queue
        self._on_chunk = on_chunk
        self._loop = loop
        self._samplerate = samplerate
        self._blocksize = blocksize
        self._stream = None
        self._stopping = False

    def _callback(self, indata, frames, time_info, status) -> None:
        data = bytes(indata)
        if self._on_chunk is not None:
            self._on_chunk(data)
        self._loop.call_soon_threadsafe(self._queue.put_nowait, data)

    def _on_finished(self) -> None:
        if not self._stopping:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, MIC_LOST)

    def start(self) -> None:
        try:
            import sounddevice as sd

            self._stream = sd.RawInputStream(
                samplerate=self._samplerate,
                blocksize=self._blocksize,
                channels=1,
                dtype="int16",
                callback=self._callback,
                finished_callback=self._on_finished,
            )
            self._stream.start()
        except Exception as e:  # PortAudioError, OSError, perangkat tidak ada
            self._stream = None
            raise MicUnavailable("Mikrofon tidak ditemukan") from e

    def stop(self) -> None:
        self._stopping = True
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None


class Speaker:
    """Memutar PCM int16 mono tanpa memblokir event loop."""

    def __init__(
        self,
        samplerate: int = 24000,
        stream: object | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._samplerate = samplerate
        self._clock = clock
        if stream is None:
            import sounddevice as sd

            stream = sd.RawOutputStream(samplerate=samplerate, channels=1, dtype="int16")
        self._stream = stream
        self._stream.start()
        self._queue: queue.Queue[bytes | None] = queue.Queue()
        self._play_until = 0.0
        self._lock = threading.Lock()
        self.failed = False  # True bila perangkat output hilang (headset dicabut)
        self._thread = threading.Thread(target=self._writer, daemon=True)
        self._thread.start()

    def _writer(self) -> None:
        while True:
            pcm = self._queue.get()
            if pcm is None:
                return
            if self.failed:
                continue  # buang audio sampai speaker dibuka ulang
            try:
                self._stream.write(pcm)
            except Exception:  # PortAudioError saat perangkat hilang
                self.failed = True
                with self._lock:
                    self._play_until = 0.0

    def play(self, pcm: bytes) -> None:
        duration = len(pcm) / (2 * self._samplerate)
        with self._lock:
            self._play_until = max(self._play_until, self._clock()) + duration
        self._queue.put(pcm)

    def is_playing(self) -> bool:
        with self._lock:
            return self._clock() < self._play_until

    def flush(self) -> None:
        with self._lock:
            self._play_until = 0.0
        try:
            while True:
                if self._queue.get_nowait() is None:  # jangan buang sinyal berhenti
                    self._queue.put(None)
                    break
        except queue.Empty:
            pass

    def close(self) -> None:
        self._queue.put(None)
        self._thread.join(timeout=5)
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:  # perangkat sudah hilang
            pass


def reinit_portaudio() -> None:
    """Muat ulang daftar perangkat audio agar mic/headset yang baru dicolok terdeteksi.

    Hanya aman dipanggil saat tidak ada stream yang terbuka.
    """
    try:
        import sounddevice as sd

        sd._terminate()
        sd._initialize()
    except Exception:
        pass


def beep() -> None:
    """Nada pendek sebagai tanda error (hanya di Windows)."""
    if sys.platform == "win32":
        import winsound

        winsound.Beep(880, 200)


async def open_mic_with_retry(
    make_mic: Callable[[], MicStream],
    on_error: Callable[[str], None],
    retry_s: float = 5.0,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    before_retry: Callable[[], None] | None = None,
) -> MicStream:
    while True:
        mic = make_mic()
        try:
            mic.start()
            return mic
        except MicUnavailable:
            on_error(f"Mikrofon tidak ditemukan, mencoba lagi dalam {retry_s:g} detik")
            await sleep(retry_s)
            if before_retry is not None:
                before_retry()
