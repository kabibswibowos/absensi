"""DEPRECATED: jangan gunakan skrip skema absensi lama ini.

Gunakan tambah_skema_appwrite.py yang idempotent dan mempertahankan konfigurasi
kantor. Skrip lama hanya membuat sebagian kolom sehingga dapat menyebabkan
ketidaksinkronan dengan Function api.
"""
import sys

if __name__ == "__main__":
    sys.exit("Skrip ini sudah deprecated. Jalankan tambah_skema_appwrite.py.")
