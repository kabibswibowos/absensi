# Belgindo Attend — Android Karyawan

Repositori ini berisi proyek Android karyawan dan sumber backend Appwrite yang dipakai aplikasi. Proyek desktop HR dan backend Firebase lama tidak disertakan agar isi repositori tidak bercampur.

## Struktur

- `.github/workflows/1-keystore.yml` — membuat keystore sekali saja.
- `.github/workflows/2-apk.yml` — membangun APK release melalui GitHub Actions.
- `app/` — source Android Kotlin/Jetpack Compose, resource, ikon, dan model ML.
- `server/functions/api/` — source Appwrite Function `api`.
- `server/tambah_skema_appwrite.py` dan `server/tambah_absensi.py` — skrip administrasi skema Appwrite. Jalankan hanya jika memang perlu menyiapkan atau melengkapi tabel.

## Build lokal

Buka folder repositori ini (folder yang berisi `settings.gradle.kts`) melalui Android Studio, lalu jalankan Gradle Sync dan build `app`.

## Build APK melalui GitHub Actions

1. Buat repository GitHub dan unggah seluruh isi folder ini, termasuk folder tersembunyi `.github`.
2. Tambahkan repository secret `KEYSTORE_PASSWORD`.
3. Jalankan workflow **1 - Buat keystore (sekali saja)**. Simpan artifact `keystore-rahasia` dengan aman.
4. Buat repository secret `KEYSTORE_BASE64` dari isi file `keystore.b64.txt` pada artifact tersebut.
5. Jalankan workflow **Build APK Karyawan**. Unduh artifact `belgindo-absen-release-apk`.
6. Jangan membuat keystore baru untuk pembaruan berikutnya. Gunakan keystore dan password yang sama agar APK tetap dapat memperbarui instalasi sebelumnya.

Jika secret keystore belum tersedia, workflow build tetap menghasilkan APK yang tidak ditandatangani secara khusus. Untuk APK pembaruan yang akan dipasang di atas versi produksi, gunakan keystore yang sama.

## Backend Appwrite

Source Function ada di `server/functions/api/main.py`; dependensi runtime ada di `server/functions/api/requirements.txt`. Deploy Function `api` dari konsol/Appwrite CLI sesuai konfigurasi project, dan sediakan environment variable server yang diperlukan oleh function, termasuk `APPWRITE_API_KEY`.

Skrip administrasi skema membaca `apikey.txt`. Buat file tersebut secara lokal di folder `server/` dan jangan unggah ke GitHub atau membagikannya. File rahasia itu memang tidak disertakan dalam ZIP.

## Catatan konfigurasi

- Endpoint dan Project ID Appwrite aplikasi berada di `app/src/main/java/com/portalbr/Api.kt`.
- Konfigurasi login dan penyimpanan foto berada di `app/src/main/java/com/portalbr/Config.kt` dan `SupabaseStorage.kt`. Jangan memasukkan secret/service-role key ke aplikasi Android.
- Model `.tflite` di `app/src/main/assets/` wajib dipertahankan karena dipakai untuk verifikasi wajah.

## Isi yang sengaja tidak disertakan

- Proyek desktop HR, karena permintaan revisi ini khusus versi Android.
- Firebase Cloud Functions, Firebase config, dan Firestore Rules lama yang merupakan backend terdahulu; aplikasi saat ini memakai Appwrite Function melalui `Api.kt`.
- File build/cache lokal, hasil APK, file rahasia, dan file sementara.

File source Android dan backend Appwrite yang diperlukan tetap dipertahankan.
