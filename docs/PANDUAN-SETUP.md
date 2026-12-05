# Emma — Asisten Suara Pribadi (proyek Jarvis)

Emma menunggu "Hey Emma" (atau Ctrl+Alt+K), merekam ucapanmu (boleh bahasa Indonesia atau Inggris), mengirimnya ke Gemini
(free tier) untuk dipahami, lalu membacakan jawabannya dengan suara Piper berlogat British, offline di CPU.
Biaya: Rp0, selama API key **tidak** dihubungkan ke billing.

Catatan: free tier tidak mendapat akses Gemini Live API maupun Google Search, jadi Jarvis memakai
`generate_content` biasa (jeda jawaban sekitar 2–3 detik) dan belum bisa mencari di internet.

## 1. Bahan

- Windows dengan Python 3.11 atau lebih baru (`python --version`) dan Git (`git --version`)
- Mikrofon dan speaker atau headset
- API key Gemini dari [Google AI Studio](https://aistudio.google.com) → **Get API key**.
  Jangan aktifkan billing di project tersebut. Tanpa billing, kalau kuota gratis habis Jarvis hanya berhenti sementara dan tidak pernah menagih.

## 2. Setup (PowerShell, di folder ini)

Jalankan perintah **satu per satu**, jangan ditempel sekaligus: `notepad` tidak menunggu sampai ditutup.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m piper.download_voices en_GB-alan-medium --data-dir models   # suara cadangan
# pendengar "Hey Emma" (Vosk, offline): unduh vosk-model-small-en-us-0.15.zip dari
# https://alphacephei.com/vosk/models lalu ekstrak ke folder models
# suara utama (Kokoro): unduh kokoro-v1.0.fp16.onnx dan voices-v1.0.bin dari
# https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1 ke folder models
Copy-Item .env.example .env
notepad .env        # isi GEMINI_API_KEY
```

## 3. Cek bahan satu per satu

```powershell
pytest -q                      # semua tes harus lulus
python scripts/cek_gemini.py   # cek API key dan model Live
python scripts/cek_mic.py      # rekam 3 detik lalu putar ulang
```

Jarvis menyesuaikan diri dengan tingkat hening kamarmu, jadi bicara pelan pun terdengar, dan rekaman
dikuatkan otomatis sebelum dikirim ke Gemini. `SPEECH_RMS` (bawaan 120) hanya batas bawah; turunkan
kalau bisikanmu masih tidak tertangkap.

Suara dan bahasa jawaban bisa diganti di `.env`: `TTS_VOICE` (nama suara Piper) dan `REPLY_LANGUAGE`
(`English` atau `Indonesian`).

## 4. Pilih suara

```powershell
python scripts/coba_suara.py   # putar contoh suara, lalu isi TTS_VOICE di .env
```

## 5. Hubungkan Spotify (agar lagu langsung terputar)

1. Buat app di developer.spotify.com/dashboard: Redirect URI `http://127.0.0.1:8888/callback`, centang Web API.
2. Isi `SPOTIFY_CLIENT_ID` di `.env`.
3. `python scripts/hubungkan_spotify.py`, lalu klik Agree di browser.

Tanpa langkah ini, Jarvis tetap membuka hasil pencarian di Spotify.

## 6. Nyalakan otomatis saat login

```powershell
python scripts/pasang_autostart.py          # pasang
python scripts/pasang_autostart.py --hapus  # lepas
```

Saat menyala, Jarvis menyapa sesuai jam (good morning, afternoon, evening, night).

## 7. Mode tidur dan orb

- **Ctrl+Alt+K**: langsung bicara tanpa bilang "Hey Emma" (juga membangunkan Jarvis yang tidur).
- **Ctrl+Alt+J**: tidurkan Jarvis (misalnya saat di room Discord). Saat tidur, Jarvis tidak menjawab apa pun;
  ia hanya bangun kalau kamu bilang "Hey Emma, wake up" / "Hey Emma, bangun", atau tekan Ctrl+Alt+J lagi.
- Bisa juga lewat suara: "Hey Emma, go to sleep" / "jangan ganggu dulu".
- Orb tidak ikut tertangkap saat share screen atau rekam layar, dan disembunyikan saat ada aplikasi layar penuh.

## 8. Menjalankan Jarvis

```powershell
python -m jarvis.main
```

Nama dan panggilan bisa diganti lewat `ASSISTANT_NAME` di `.env` (bawaan Emma; harus kata bahasa Inggris yang dikenal Vosk).

Ucapkan "Hey Emma", lalu misalnya "open Discord", "putar live atau video terbaru Windah Basudara",
"cari folder Capstone di Google Drive", "tambahkan rapat tim besok jam 3 sore ke kalender", "play Hindia on Spotify", "next song", "putar lo-fi di YouTube", atau "open Claude and write a prompt for my deep learning project". Akhiri dengan "makasih Emma", "cukup", atau diam 8 detik. Tekan Ctrl+C untuk keluar.

Catatan hasil uji (isi sendiri):

- RMS bicara di cek_mic: …
- Latensi wake → suara pertama (lihat `logs/latency.csv`): … ms

## Sidik suara (hanya menanggapi suaramu)

Unduh `vosk-model-spk-0.4.zip` dari https://alphacephei.com/vosk/models, ekstrak ke `models`, lalu jalankan
`python scripts/rekam_suara.py` dan bicaralah bebas ±35 detik. Sidik suara disimpan di
`models/sidik_suara.json` (tidak ikut git). Ucapan yang bukan suaramu diabaikan tanpa dikirim ke Gemini.

## Akses file & Windows

Emma mengindeks nama file di folder pengguna dan drive selain C: (di `logs/indeks_file.txt`, diperbarui tiap jam).
Contoh: "cari file laporan capstone", "buka folder Downloads", "buka drive D", "cari bluetooth di Windows",
"buka pengaturan wifi", "ketik: selamat pagi semua", "rangkum teks yang aku copy", "terjemahkan clipboard ke
Inggris lalu salin", "sisa disk berapa?", "kunci PC", "screenshot", "ingatkan aku 25 menit lagi buat istirahat".
