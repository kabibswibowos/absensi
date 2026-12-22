Portal BR / Portal HR — backend Appwrite
========================================
Endpoint : https://sgp.cloud.appwrite.io/v1
Project  : 6b28d1ee00115d5b8027
Database : belgindo
Bucket   : berkas
Function : api  (kode di functions/api/main.py)

1) Buat/lengkapi skema (sekali, butuh apikey.txt di folder ini):
   py tambah_skema_appwrite.py

2) Deploy Function:
   - Console Appwrite > Functions > api
   - Unggah isi functions/api/ (main.py + requirements.txt)
   - Environment: APPWRITE_API_KEY = API key (Database + Storage + Functions)
   - Tunggu status ready

3) Auth Google: Auth > Social providers > Google
   - Client ID = WEB_CLIENT_ID di Config.kt
   - Redirect URI dari Appwrite disalin ke Google Cloud OAuth Web client

Firebase / Supabase tidak dipakai lagi.
