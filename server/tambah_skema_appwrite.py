"""
Tahap 1 — perluasan skema Appwrite (database belgindo).
Jalankan sekali dari folder yang berisi apikey.txt:
  py tambah_skema_tahap1.py

Membuat/melengkapi:
  - kolom tambahan di tabel karyawan
  - kolom tambahan di tabel absensi
  - tabel jadwal_harian, lembur, holidays, audit_log, dok
  - indeks yang dibutuhkan Function api
  - baris konfigurasi kantor default di tabel dok

Aman dijalankan berulang (409 = sudah ada = OK).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import requests

BASE = "https://sgp.cloud.appwrite.io/v1"
PROJECT = "6b28d1ee00115d5b8027"
DB = "belgindo"


def load_key() -> str:
    p = Path(__file__).resolve().parent / "apikey.txt"
    if not p.exists():
        p = Path.cwd() / "apikey.txt"
    if not p.exists():
        sys.exit("apikey.txt tidak ditemukan. Letakkan di folder yang sama dengan skrip ini.")
    return p.read_text(encoding="utf-8-sig").strip()


H = {
    "X-Appwrite-Project": PROJECT,
    "Content-Type": "application/json",
    "X-Appwrite-Key": load_key(),
}


def call(method: str, path: str, **kw):
    r = requests.request(method, BASE + path, headers=H, timeout=60, **kw)
    code = r.status_code
    body = r.text
    try:
        data = r.json()
    except Exception:
        data = {"raw": body}
    return code, data


def ok(code: int) -> bool:
    return code in (200, 201, 202, 204, 409)


def ensure_table(table_id: str, name: str):
    code, data = call(
        "POST",
        f"/tablesdb/{DB}/tables",
        json={"tableId": table_id, "name": name, "permissions": []},
    )
    print(f"tabel {table_id:16} {code}" + ("" if ok(code) else f"  {data}"))
    if code == 409:
        restrict_table_permissions(table_id, name)
    return ok(code)


def restrict_table_permissions(table_id: str, name: str):
    # Semua akses data aplikasi lewat Function Appwrite / HR Desktop dengan API key.
    # Klien Android tidak mendapat akses langsung ke tabel sensitif.
    code, data = call("PUT", f"/tablesdb/{DB}/tables/{table_id}", json={"name": name, "permissions": []})
    print(f"  izin tabel {table_id:16} {code}" + ("" if ok(code) else f"  {data.get('message', data)}"))
    return ok(code)


def ensure_col(table: str, col_id: str, key: str, typ: str, size: int | None = None, required: bool = False, default=None, array: bool = False):
    payload = {
        "key": key,
        "type": typ,
        "required": required,
        "array": array,
    }
    if size is not None and typ == "string":
        payload["size"] = size
    if default is not None:
        payload["default"] = default
    # Appwrite TablesDB column create endpoint
    code, data = call("POST", f"/tablesdb/{DB}/tables/{table}/columns/{typ}", json={**payload, "key": key})
    # Some SDKs use /attributes; TablesDB uses /columns
    if code == 404:
        code, data = call("POST", f"/tablesdb/{DB}/tables/{table}/attributes/{typ}", json=payload)
    print(f"  kolom {table}.{key:22} {code}" + ("" if ok(code) else f"  {data.get('message', data)}"))
    return ok(code)


def ensure_index(table: str, key: str, attrs: list[str], unique: bool = False):
    payload = {
        "key": key,
        "type": "unique" if unique else "key",
        "attributes": attrs,
    }
    code, data = call("POST", f"/tablesdb/{DB}/tables/{table}/indexes", json=payload)
    print(f"  indeks {table}.{key:22} {code}" + ("" if ok(code) else f"  {data.get('message', data)}"))
    return ok(code)


def ensure_dok_row(doc_id: str, data: dict):
    code, existing = call("GET", f"/tablesdb/{DB}/tables/dok/rows/{doc_id}")
    if code == 200:
        # Jangan pernah menimpa konfigurasi kantor yang sudah diatur HR.
        print(f"dok/{doc_id} sudah ada; konfigurasi dipertahankan")
        return
    code, resp = call(
        "POST",
        f"/tablesdb/{DB}/tables/dok/rows",
        json={"rowId": doc_id, "data": data, "permissions": []},
    )
    print(f"dok/{doc_id} {code}" + ("" if ok(code) else f"  {resp}"))


def main():
    print("=== Tahap 1: perluasan skema ===")
    print("Project:", PROJECT, "DB:", DB)
    print("\n[keamanan izin tabel]")
    for table_id, table_name in [
        ("karyawan", "Karyawan"), ("absensi", "Absensi"), ("lembur", "Lembur"),
        ("jadwal_harian", "Jadwal Harian"), ("holidays", "Hari Libur"),
        ("audit_log", "Audit Log"), ("dok", "Dokumen/Config"),
        ("pemberitahuan", "Pemberitahuan"),
    ]:
        restrict_table_permissions(table_id, table_name)

    # --- karyawan (sudah ada) ---
    print("\n[karyawan]")
    for key, typ, size in [
        ("division", "string", 64),
        ("position", "string", 64),
        ("workArea", "string", 64),
        ("workStart", "string", 8),
        ("workEnd", "string", 8),
        ("jadwal", "string", 16),          # normal | shift1 | shift2 (default)
        ("isCoordinator", "boolean", None),
        ("teamGroupKey", "string", 64),
        ("employeeId", "string", 32),
        ("deviceId", "string", 128),
        ("faceEmbedding", "string", 8000),  # JSON array float, disimpan string
        ("masterPhoto", "string", 64),
        ("interviewAt", "string", 40),
        ("interviewResponse", "string", 24),
        ("interviewNote", "string", 256),
        ("faceEnrollmentUntil", "string", 40),
        ("registrationConsentAt", "string", 40),
        ("faceConsentVersion", "string", 32),
        ("faceConsentAt", "string", 40),
        ("nik", "string", 20),
        ("name", "string", 128),
        ("email", "string", 128),
        ("phone", "string", 32),
        ("address", "string", 256),
        ("birthDate", "string", 16),
        ("birthPlace", "string", 64),
        ("gender", "string", 16),
        ("religion", "string", 32),
        ("education", "string", 512),
        ("workHistory", "string", 2000),
        ("ktpPhoto", "string", 64),
        ("status", "string", 24),
        ("nikConfirmedMismatch", "boolean", None),
        ("ekstra", "string", 4000),
    ]:
        if typ == "boolean":
            ensure_col("karyawan", key, key, "boolean", required=False, default=False if key in ("isCoordinator", "nikConfirmedMismatch") else None)
        else:
            ensure_col("karyawan", key, key, typ, size=size, required=False)
    ensure_index("karyawan", "nik_unique", ["nik"], unique=True)
    ensure_index("karyawan", "status_idx", ["status"])
    ensure_index("karyawan", "division_idx", ["division"])
    ensure_index("karyawan", "coordinator_idx", ["isCoordinator"])

    # --- absensi (sudah ada) ---
    print("\n[absensi]")
    for key, typ, size in [
        ("uid", "string", 40),
        ("name", "string", 128),
        ("tanggal", "string", 12),       # YYYY-MM-DD (tanggal sesi masuk)
        ("jenis", "string", 16),         # masuk | pulang
        ("waktu", "string", 40),         # ISO server
        ("foto", "string", 64),
        ("lat", "float", None),
        ("lng", "float", None),
        ("accuracy", "float", None),
        ("distanceM", "float", None),
        ("statusKeterlambatan", "string", 32),  # normal | light | heavy | menunggu_hr
        ("mockLocation", "boolean", None),
        ("outsideRadius", "boolean", None),
        ("sessionId", "string", 40),
        ("overtimeId", "string", 40),
        ("jadwalLabel", "string", 16),
        ("jamMulai", "string", 8),
        ("jamPulang", "string", 8),
        ("clientTime", "integer", None),
        ("note", "string", 256),
    ]:
        if typ == "boolean":
            ensure_col("absensi", key, key, "boolean", required=False, default=False)
        elif typ == "float":
            ensure_col("absensi", key, key, "float", required=False)
        elif typ == "integer":
            ensure_col("absensi", key, key, "integer", required=False)
        else:
            ensure_col("absensi", key, key, typ, size=size, required=False)
    ensure_index("absensi", "uid_tanggal", ["uid", "tanggal"])
    ensure_index("absensi", "tanggal_idx", ["tanggal"])
    ensure_index("absensi", "session_idx", ["sessionId"])

    # --- jadwal_harian (override oleh koordinator / HR) ---
    print("\n[jadwal_harian]")
    ensure_table("jadwal_harian", "Jadwal Harian")
    for key, typ, size in [
        ("uid", "string", 40),
        ("tanggal", "string", 12),
        ("jenis", "string", 16),         # normal | shift1 | shift2
        ("division", "string", 64),
        ("setBy", "string", 40),
        ("setAt", "string", 40),
        ("fromJenis", "string", 16),
        ("note", "string", 256),
    ]:
        ensure_col("jadwal_harian", key, key, typ, size=size, required=False)
    ensure_index("jadwal_harian", "uid_tanggal_uq", ["uid", "tanggal"], unique=True)
    ensure_index("jadwal_harian", "tanggal_idx", ["tanggal"])

    # --- lembur ---
    print("\n[lembur]")
    ensure_table("lembur", "Lembur")
    for key, typ, size in [
        ("uid", "string", 40),
        ("name", "string", 128),
        ("tanggal", "string", 12),
        ("start", "string", 8),          # HH:MM
        ("end", "string", 8),
        ("status", "string", 24),        # draft | pending_coord | confirmed | submitted_hr | rejected | early_leave
        ("note", "string", 512),
        ("approvedBy", "string", 40),
        ("approvedAt", "string", 40),
        ("submittedAt", "string", 40),
        ("earlyLeaveAt", "string", 40),
        ("earlyLeaveReason", "string", 256),
        ("isMandiri", "boolean", None),
        ("division", "string", 64),
    ]:
        if typ == "boolean":
            ensure_col("lembur", key, key, "boolean", required=False, default=False)
        else:
            ensure_col("lembur", key, key, typ, size=size, required=False)
    ensure_index("lembur", "uid_tanggal", ["uid", "tanggal"])
    ensure_index("lembur", "status_idx", ["status"])
    ensure_index("lembur", "division_idx", ["division"])

    # --- holidays ---
    print("\n[holidays]")
    ensure_table("holidays", "Hari Libur")
    for key, typ, size in [
        ("tanggal", "string", 12),
        ("name", "string", 128),
        ("jenis", "string", 24),         # nasional | cuti_bersama | perusahaan
    ]:
        ensure_col("holidays", key, key, typ, size=size, required=False)
    ensure_index("holidays", "tanggal_uq", ["tanggal"], unique=True)

    # --- pemberitahuan (dipakai HR Desktop dan dibaca APK melalui Function api) ---
    print("\n[pemberitahuan]")
    ensure_table("pemberitahuan", "Pemberitahuan")
    for key, typ, size in [
        ("judul", "string", 120),
        ("isi", "string", 2000),
        ("waktu", "string", 40),
    ]:
        ensure_col("pemberitahuan", key, key, typ, size=size, required=False)
    ensure_index("pemberitahuan", "waktu_idx", ["waktu"])

    # --- audit_log ---
    print("\n[audit_log]")
    ensure_table("audit_log", "Audit Log")
    for key, typ, size in [
        ("actor", "string", 40),
        ("actorName", "string", 128),
        ("action", "string", 64),
        ("targetUid", "string", 40),
        ("fromValue", "string", 256),
        ("toValue", "string", 256),
        ("at", "string", 40),
        ("meta", "string", 1000),
    ]:
        ensure_col("audit_log", key, key, typ, size=size, required=False)
    ensure_index("audit_log", "target_idx", ["targetUid"])
    ensure_index("audit_log", "at_idx", ["at"])

    # --- dok (konfigurasi umum) ---
    print("\n[dok]")
    ensure_table("dok", "Dokumen/Config")
    for key, typ, size in [
        ("payload", "string", 8000),
        ("updatedAt", "string", 40),
    ]:
        ensure_col("dok", key, key, typ, size=size, required=False)

    office = {
        "payload": json.dumps({
            "lat": -7.050674,
            "lng": 110.632633,
            "radiusM": 100.0,
            "maxAccuracyM": 50.0,
            "faceThreshold": 0.65,
            "spoofThreshold": 0.20,
            "hrContact": "kabib.belgindo@gmail.com",
            "timezone": "Asia/Jakarta",
        }, ensure_ascii=False),
        "updatedAt": "2026-12-22T00:00:00+00:00",
    }
    ensure_dok_row("office", office)

    print("\nSelesai. Cek di Console > Databases > belgindo.")
    print("Lanjut: timpa function/main.py lalu pasang ulang Function api.")


if __name__ == "__main__":
    main()
