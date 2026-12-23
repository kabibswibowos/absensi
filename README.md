# PortalBR — Android Karyawan, Desktop HR, dan Backend Appwrite

## Arsitektur aktif
- Android: `android/` (Kotlin + Jetpack Compose), package `com.portalbr`.
- Desktop HR: `desktop/` (Python).
- Backend utama: Appwrite Function `api` pada `server/functions/api/main.py`.
- Database utama: Appwrite TablesDB database `belgindo`.
- File/foto: Appwrite Storage bucket `berkas`.
- Login: Google OAuth melalui Appwrite Account.
- FCM hanya boleh digunakan sebagai layanan pengiriman notifikasi jika kelak diaktifkan; bukan database atau backend function.

Firebase Functions, Firestore, dan Supabase bukan lagi backend aktif proyek ini.

## Deploy backend Appwrite
1. Pastikan Function Appwrite bernama `api` menggunakan runtime Python yang sesuai dengan `server/functions/api/requirements.txt`.
2. Salin seluruh isi folder `server/functions/api/` sebagai source Function.
3. Atur environment variable `APPWRITE_API_KEY` dengan API key server yang memiliki akses TablesDB dan Storage. Jangan masukkan key ke APK atau GitHub.
4. Pastikan project/database/bucket sesuai konstanta di `main.py`: project `6b28d1ee00115d5b8027`, database `belgindo`, bucket `berkas`.
5. Deploy Function `api` setelah mengganti source.
6. Jalankan `server/tambah_skema_appwrite.py` hanya dari komputer admin yang menyimpan `apikey.txt` di folder `server`. Skrip mempertahankan baris `dok/office` yang sudah ada dan mengunci permission tabel agar klien tidak menulis langsung.

## Build Android
- Buka folder `android/android` di Android Studio.
- Package/application ID tetap `com.portalbr`.
- Java/Kotlin target 17.
- Alternatif: GitHub Actions workflow `android/.github/workflows/2-apk.yml`.
- Keystore disimpan sebagai GitHub Secret; jangan commit file keystore atau API key.

## Urutan pengujian setelah deploy
1. Login Google; pastikan sesi Appwrite terbentuk.
2. Muat profil karyawan (`profile`) dan konfigurasi kantor (`office_config`).
3. Uji pendaftaran KTP dan persetujuan.
4. Uji konfirmasi wawancara, pendaftaran wajah, dan pemuatan ulang embedding.
5. Uji absensi masuk/pulang di area uji; server memvalidasi perangkat, umur lokasi, radius, akurasi, skor wajah, dan liveness.
6. Uji pengajuan izin, izin terlambat, lembur, riwayat, kalender, dan notifikasi.
7. Pastikan Desktop HR membaca pengajuan dan keputusan yang sama.

## Catatan penting
- Radius kantor dan akurasi GPS berasal dari `dok/office`; skrip skema tidak boleh menimpa pengaturan HR.
- Default radius 100 meter dan akurasi maksimum 50 meter hanya nilai awal, bukan nilai yang dipaksakan pada data kantor.
- Notifikasi belum menggunakan FCM aktif; tab notifikasi membaca tabel Appwrite `pemberitahuan`.
- Jangan membagikan `apikey.txt`, kredensial Appwrite, atau keystore.
