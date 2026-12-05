# Daftar Perintah Emma

Panggil dulu dengan **"Hey Emma"** (atau tekan **Ctrl+Alt+K**), lalu ucapkan perintahnya. Boleh pakai bahasa
Indonesia, Inggris, atau campur. Contoh di bawah tidak harus diucapkan persis; Emma menangkap maksudnya.

Emma menganggap kamu selesai bicara setelah diam sekitar **1,5 detik**. Kalau kamu masih mikir ("emm... apa ya"),
Emma cukup bilang "Take your time" lalu menunggu.

Ucapkan **"Hey Emma"** lengkap, jangan hanya "Emma": supaya suara YouTube atau teman di call tidak dianggap memanggil.
Selama Emma mendengarkan, suara aplikasi lain yang sedang bunyi (YouTube, Spotify, game) otomatis dikecilkan jadi 25%
lalu dikembalikan begitu Emma mulai berpikir.

## Tombol pintas

| Tombol | Fungsi |
|---|---|
| Ctrl+Alt+K | Langsung bicara tanpa "Hey Emma" (juga membangunkan dari mode tidur) |
| Ctrl+Alt+J | Mode tidur nyala / mati |
| Ctrl+Alt+G | Mode game nyala / mati |

## Mode

| Mode | Ucapkan | Yang terjadi |
|---|---|---|
| **Mode game** | "mode game", "aku mau main game", "lagi mabar" | Orb disembunyikan, jawaban Emma sangat singkat. "Hey Emma" tetap bisa dipakai. |
| **Mode tidur** | "mode tidur", "jangan ganggu dulu", "aku lagi di Discord", "diam dulu", "go to sleep" | Emma diam. Kalau ada yang menyebut "Hey Emma" di call, Emma tidak menjawab. |
| **Mode normal / aktif** | "mode normal", "mode aktif", "udah selesai main", "Hey Emma, bangun", "wake up" | Kembali seperti biasa: orb tampil, jawaban normal. |
| Akhiri obrolan | "makasih Emma", "udah", "cukup", "that's all" | Emma kembali siaga menunggu "Hey Emma". |

## Volume

| Ucapkan | Hasil |
|---|---|
| "kecilin volume", "pelanin dikit", "suaranya kekencengan" | Volume PC turun 10% (dikit = 5%) |
| "gedein volume", "volume naik banyak" | Volume PC naik 10% (banyak = 20–30%) |
| "volume 30 persen" | Volume PC jadi 30% |
| "kecilin suara Spotify", "Spotify 40 persen" | Hanya volume Spotify (di PC, atau di HP lewat Spotify Connect) |
| "pelanin YouTube", "suara browser kegedean" | Hanya volume browser (YouTube, dll.) |
| "mute Discord", "unmute Discord" | Bisukan / nyalakan suara aplikasi tertentu |
| "mute", "unmute" | Bisukan / nyalakan suara seluruh PC |

## Musik & video

- "putar Rumah ke Rumah Hindia di Spotify", "play some lo-fi playlist"
- "putar live atau video terbaru Windah Basudara", "video terbaru Windah"
- "putar lofi hip hop di YouTube", "buka YouTube"
- "pause", "lanjut", "next song", "lagu sebelumnya"

## Browser & aplikasi

| Ucapkan | Hasil |
|---|---|
| "tutup tab ini", "close this tab" | Menutup tab yang aktif |
| "tutup dua tab" | Menutup 2 tab |
| "tutup tab YouTube" | Mencari tab berjudul YouTube lalu menutupnya |
| "tutup semua tab Instagram" | Menutup semua tab yang judulnya memuat Instagram |
| "buka Discord", "open Steam" | Membuka aplikasi dari Start Menu |
| "tutup Spotify", "matiin Steam" | Menutup aplikasi (seperti menekan X) |
| "cari di Google harga RTX 5060" | Membuka pencarian Google |

## File, folder & Windows

- "cari file laporan capstone" lalu "buka yang pertama"
- "buka folder Downloads", "buka drive D", "buka folder MBKM"
- "cari foto wisuda di File Explorer"
- "cari bluetooth di Windows"
- "buka pengaturan wifi / bluetooth / suara / layar / update / penyimpanan"
- "sisa disk berapa?", "RAM kepakai berapa?"
- "kunci PC", "screenshot", "tampilkan desktop"

## Scan & bersih-bersih PC

| Ucapkan | Hasil |
|---|---|
| "scan PC", "cek file sampah", "kenapa disk aku penuh", "cari file nggak berguna" | Scan semua drive sekitar 2 menit di latar belakang. Setelah selesai, Emma mengabari dan membuka laporan di Notepad. |
| "hasil scan gimana?", "file besar apa aja?" | Emma menjelaskan hasil scan terakhir |
| "buka laporan scan" | Membuka laporan terakhir |
| "bersihin file temp" | Menghapus file temp yang lebih tua dari sehari dan crash dump. **Emma tanya dulu**, jawab "iya". |
| "bersihin cache browser" | Menghapus cache Brave/Chrome/Edge. **Emma tanya dulu.** |
| "kosongin recycle bin" | Mengosongkan Recycle Bin (permanen). **Emma tanya dulu.** |

Isi laporan scan: file sampah (temp, cache browser, crash dump, sisa Windows Update), isi Recycle Bin, file di atas
1 GB (di luar folder game), file duplikat (isinya dicek sama persis), installer/arsip lama di folder Download, dan
aplikasi yang ikut menyala saat startup. File besar dan duplikat **tidak** dihapus Emma: cek lalu hapus sendiri.
Laporan disimpan di `Documents\Emma\Laporan`.

## Daftar (list)

| Ucapkan | Hasil |
|---|---|
| "buatin list belanja: telur, susu, roti" | Membuat daftar "Belanja" lalu membukanya di Notepad |
| "catat to-do: revisi bab 2, kirim email dosen" | Membuat daftar "To-Do" |
| "tambahin kopi ke list belanja" | Menambah item |
| "susu udah dibeli", "coret susu dari list belanja" | Mencoret item (ditandai `[x]`) |
| "hapus roti dari list belanja" | Menghapus item |
| "isi list belanja apa aja?" | Emma membacakan isinya |
| "aku punya list apa aja?" | Emma menyebut semua daftar |
| "buka list tugas" | Membuka daftar di Notepad |
| "hapus list belanja" | Memindahkan daftar ke Recycle Bin |

Daftar disimpan di `Documents\Emma\Daftar` sebagai file .txt, jadi bisa juga diedit sendiri.

## Briefing & cuaca

| Ucapkan | Hasil |
|---|---|
| "briefing dong", "good morning Emma, hari ini gimana?" | Jam & tanggal, cuaca kota asalmu hari ini (`HOME_CITY` di `.env`), isi to-do, dan jadwal timer PC kalau ada |
| "cuaca hari ini", "bakal hujan nggak?", "cuaca di Bandung" | Cuaca hari ini (data Open-Meteo, gratis); kalau peluang hujan ≥ 50%, Emma mengingatkan bawa payung |

## Mode fokus (Pomodoro)

| Ucapkan | Hasil |
|---|---|
| "mulai fokus", "pomodoro", "aku mau belajar" | Fokus 25 menit: Discord di-mute, lo-fi diputar di Spotify, Emma diam |
| "fokus 50 menit, istirahat 10 menit, tanpa musik" | Atur sendiri durasinya |
| (otomatis) | Saat waktu habis: "sesi fokus ke-1 selesai, istirahat 5 menit", Discord nyala lagi; saat istirahat selesai Emma mengabari |
| "stop fokus", "udahan belajarnya" | Menghentikan sesi lebih awal |

## Jelaskan layar

| Ucapkan | Hasil |
|---|---|
| "ini error apa?", "jelasin yang di layar", "grafik ini maksudnya apa?", "cek kodingan aku" | Emma mengambil screenshot, mengirimnya ke Gemini bersama pertanyaanmu, lalu menjelaskan penyebab & solusinya |

Screenshot hanya diambil saat kamu minta, dikirim ke Gemini (pakai API key-mu), dan tidak disimpan. Orb Emma tidak ikut
tertangkap.

## Catatan cepat

| Ucapkan | Hasil |
|---|---|
| "catat: pakai learning rate 1e-4 buat CNN" | Disimpan bertanggal di `Documents\Emma\Catatan.txt` |
| "catatan hari ini apa aja?", "catatan kemarin", "aku nyatat apa soal CNN?" | Emma membacakan catatan sesuai waktu / kata kunci |
| "buka catatan" | Membuka file catatan di Notepad |

## Timer PC

| Ucapkan | Hasil |
|---|---|
| "matikan PC satu jam lagi", "shutdown 30 menit lagi" | PC mati otomatis pada waktunya |
| "restart PC", "restart 5 menit lagi" | Restart (selalu ada jeda minimal 30 detik untuk membatalkan) |
| "tidurin PC 20 menit lagi" | PC masuk mode sleep |
| "batalin", "nggak jadi matiin" | Membatalkan jadwal |

## Rapikan folder

| Ucapkan | Hasil |
|---|---|
| "rapihin folder download" | Emma menyebut rencananya dulu (misalnya "28 file: 10 Dokumen, 5 Gambar, ..."), lalu kamu jawab "iya" |
| "rapihin folder D:\DOWNLOAD" | Folder lain juga bisa |
| "balikin lagi file downloadnya" | Mengembalikan semua file dari rapikan terakhir |

File hanya **dipindah** ke subfolder Gambar, Video, Audio, Dokumen, Installer, Arsip, Kode, dan Lainnya. Tidak ada yang
dihapus. File yang masih diunduh atau baru berubah 2 menit terakhir dilewati, dan subfolder yang sudah ada tidak diubah.

## Preset kerja

| Ucapkan | Hasil |
|---|---|
| "mode kuliah", "siapin buat ngerjain TA" | Membuka Claude, folder TA, Google Drive, dan lo-fi Spotify |
| "mode santai" | Discord, Steam, dan playlist chill |
| "preset gaming" | Steam dan Discord |
| "ubah preset" | Membuka `Documents\Emma\preset.json` untuk diedit |

Format preset: setiap langkah berupa `{"aplikasi": "Nama"}`, `{"folder": "path atau nama"}`, `{"url": "https://..."}`,
`{"spotify": "kata kunci playlist"}`, atau `{"youtube": "judul video"}`.

## Draf WhatsApp

| Ucapkan | Hasil |
|---|---|
| "WA ke Budi: aku telat 10 menit" | Chat Budi terbuka di WhatsApp dengan pesan terisi. **Tidak terkirim** sampai kamu tekan Enter |
| "chat Rina bilang makasih ya" | Emma menulis pesannya dengan wajar |
| "tambah kontak" | Membuka `Documents\Emma\kontak.json` |

Isi kontak seperti ini: `{"Budi": "081234567890", "Rina": "6285712345678"}`. Nomor berawalan 0 otomatis diubah ke 62.
Kalau nama belum ada di kontak, pesannya ditaruh di clipboard dan WhatsApp dibuka, jadi kamu tinggal pilih chat lalu
paste.

## Google

- "buka Google Drive", "cari folder Capstone di Google Drive"
- "buka kalender", "tambahkan rapat tim besok jam 3 sore ke kalender" (form terisi, kamu tinggal tekan Save)

## Teks & produktivitas

- "rangkum / terjemahkan / jelaskan teks yang aku copy"
- "terjemahkan ke Inggris lalu salin"
- "ketik: Selamat pagi Pak, izin bertanya..."
- "ingatkan aku 25 menit lagi buat istirahat"
- "buka Claude dan buatkan prompt untuk tugas besar deep learning saya"

## Bantuan

- "kamu bisa apa aja?" → Emma menjelaskan singkat
- "buka daftar perintah" → membuka file ini
