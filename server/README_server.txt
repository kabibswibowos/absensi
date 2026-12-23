PORTALBR — BACKEND APPWRITE

Backend aktif hanya Function Appwrite `api` pada folder functions/api.
Database: belgindo. Bucket Storage: berkas.

Deployment:
1. Deploy isi functions/api ke Function Appwrite bernama api.
2. Set APPWRITE_API_KEY sebagai environment variable Function.
3. Jalankan tambah_skema_appwrite.py dari komputer admin dengan apikey.txt.
4. Jangan deploy Firebase Functions/Firestore. Source Firebase lama sudah dikeluarkan dari proyek.

Penting:
- UID pengguna diambil dari header identitas Appwrite, bukan dari body request.
- Semua operasi data dilakukan melalui Function server atau HR Desktop dengan API key.
- Jangan masukkan API key ke APK.
- Skrip skema mempertahankan konfigurasi dok/office yang sudah ada.
