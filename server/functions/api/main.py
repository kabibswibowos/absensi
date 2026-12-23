"""
Function Appwrite `api` — Tahap 1
Endpoint: POST /
Body JSON: { "action": "...", ... }

Aksi yang didukung:
  register, profile, respond_interview
  absen_masuk, absen_pulang, riwayat_absen
  ajukan_lembur, konfirmasi_lembur, submit_lembur_hr, pulang_cepat_lembur
  set_jadwal_harian, list_jadwal, office_config

Auth: JWT user Appwrite (Google OAuth). Server memakai APPWRITE_API_KEY (env).
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import math
import os
import traceback
import uuid
from zoneinfo import ZoneInfo

# Appwrite SDK (runtime function)
from appwrite.client import Client
from appwrite.services.tables_db import TablesDB
from appwrite.services.storage import Storage
from appwrite.services.account import Account
from appwrite.input_file import InputFile
from appwrite.id import ID
from appwrite.query import Query
from appwrite.exception import AppwriteException

WIB = ZoneInfo("Asia/Jakarta")
DB = "belgindo"
BUCKET = "berkas"
PROJECT = os.environ.get("APPWRITE_FUNCTION_PROJECT_ID", "6b28d1ee00115d5b8027")
ENDPOINT = os.environ.get("APPWRITE_FUNCTION_API_ENDPOINT", "https://sgp.cloud.appwrite.io/v1")
API_KEY = os.environ.get("APPWRITE_API_KEY") or os.environ.get("APPWRITE_FUNCTION_API_KEY", "")

# ---------- util waktu & jadwal ----------

def now_wib() -> dt.datetime:
    return dt.datetime.now(WIB)


def iso(ts: dt.datetime | None = None) -> str:
    t = ts or dt.datetime.now(dt.timezone.utc)
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.isoformat()


def parse_hhmm(s: str) -> int:
    h, m = map(int, s.split(":"))
    return h * 60 + m


def minutes_of(t: dt.datetime) -> int:
    tw = t.astimezone(WIB)
    return tw.hour * 60 + tw.minute


def date_str(t: dt.datetime | None = None) -> str:
    return (t or now_wib()).astimezone(WIB).strftime("%Y-%m-%d")


def normalize_jadwal(raw) -> str:
    v = str(raw or "normal").strip().lower().replace(" ", "").replace("_", "").replace("-", "")
    if v in ("shift1", "1", "pagi"):
        return "shift1"
    if v in ("shift2", "2", "siang", "sore"):
        return "shift2"
    return "normal"


def resolve_daily(date: dt.date, label: str = "normal", normal_start: str = "08:00", normal_end: str = "16:00"):
    """Kembalikan (label, start HH:MM, end HH:MM, work_day)."""
    label = normalize_jadwal(label)
    wd = date.weekday()  # 0=Sen ... 6=Min
    if wd == 6:
        return label, normal_start, normal_end, False
    if label == "shift1":
        if wd == 5:  # Sabtu
            return "shift1", "06:00", "11:30", True
        return "shift1", "06:00", "14:00", True
    if label == "shift2":
        if wd == 5:
            return "shift2", "11:30", "17:00", True  # sesuai aturan user (bukan 16:00)
        return "shift2", "14:00", "22:00", True
    # normal
    end = {"4": "16:30", "5": "13:00"}.get(str(wd), normal_end)  # Jumat=4, Sabtu=5
    if wd == 4:
        end = "16:30"
    elif wd == 5:
        end = "13:00"
    else:
        end = normal_end or "16:00"
    return "normal", normal_start or "08:00", end, True


def lateness_status(minute_now: int, start_min: int) -> str:
    """
    Bel masuk = start - 5.
    normal       : <= start-5
    light        : start-4 .. start
    heavy        : start+1 .. start+5
    menunggu_hr  : > start+5
    """
    bel = start_min - 5
    if minute_now <= bel:
        return "normal"
    if minute_now <= start_min:
        return "light"
    if minute_now <= start_min + 5:
        return "heavy"
    return "menunggu_hr"


def haversine_m(lat1, lng1, lat2, lng2) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# ---------- client Appwrite ----------

def admin_client() -> Client:
    c = Client()
    c.set_endpoint(ENDPOINT).set_project(PROJECT).set_key(API_KEY)
    return c


def user_client(jwt: str) -> Client:
    c = Client()
    c.set_endpoint(ENDPOINT).set_project(PROJECT).set_jwt(jwt)
    return c


def db_admin() -> TablesDB:
    return TablesDB(admin_client())


def storage_admin() -> Storage:
    return Storage(admin_client())


# ---------- helpers baris ----------

def row_data(row: dict) -> dict:
    if not row:
        return {}
    d = {k: v for k, v in row.items() if not str(k).startswith("$")}
    d["$id"] = row.get("$id")
    return d


def get_karyawan(uid: str) -> dict | None:
    try:
        r = db_admin().get_row(DB, "karyawan", uid)
        return row_data(r)
    except AppwriteException:
        return None


def list_rows(table: str, queries: list | None = None, limit: int = 100) -> list[dict]:
    q = list(queries or [])
    q.append(Query.limit(limit))
    res = db_admin().list_rows(DB, table, queries=q)
    rows = res.get("rows") or res.get("documents") or []
    return [row_data(r) for r in rows]


def create_row(table: str, data: dict, row_id: str | None = None) -> dict:
    rid = row_id or ID.unique()
    r = db_admin().create_row(DB, table, rid, data)
    return row_data(r)


def update_row(table: str, row_id: str, data: dict) -> dict:
    r = db_admin().update_row(DB, table, row_id, data)
    return row_data(r)


def delete_row(table: str, row_id: str):
    db_admin().delete_row(DB, table, row_id)


def get_office() -> dict:
    default = {
        "lat": -7.050674,
        "lng": 110.632633,
        "radiusM": 100.0,
        "maxAccuracyM": 50.0,
        "faceThreshold": 0.65,
        "spoofThreshold": 0.20,
        "hrContact": "kabib.belgindo@gmail.com",
        "timezone": "Asia/Jakarta",
    }
    try:
        r = db_admin().get_row(DB, "dok", "office")
        payload = row_data(r).get("payload") or "{}"
        data = json.loads(payload) if isinstance(payload, str) else (payload or {})
        return {**default, **data}
    except Exception:
        return default


def is_holiday(tanggal: str) -> bool:
    rows = list_rows("holidays", [Query.equal("tanggal", tanggal)], limit=5)
    return len(rows) > 0


def get_jadwal_override(uid: str, tanggal: str) -> dict | None:
    rows = list_rows(
        "jadwal_harian",
        [Query.equal("uid", uid), Query.equal("tanggal", tanggal)],
        limit=1,
    )
    return rows[0] if rows else None


def resolve_employee_schedule(emp: dict, when: dt.datetime) -> dict:
    """Hitung jadwal efektif karyawan pada waktu `when` (WIB)."""
    d = when.astimezone(WIB).date()
    tanggal = d.strftime("%Y-%m-%d")
    ov = get_jadwal_override(emp.get("$id") or emp.get("uid", ""), tanggal)
    label = normalize_jadwal((ov or {}).get("jenis") or emp.get("jadwal") or "normal")
    ns = emp.get("workStart") or "08:00"
    ne = emp.get("workEnd") or "16:00"
    lab, start, end, work_day = resolve_daily(d, label, ns, ne)
    if is_holiday(tanggal):
        work_day = False
    return {
        "tanggal": tanggal,
        "label": lab,
        "start": start,
        "end": end,
        "workDay": work_day,
        "startMin": parse_hhmm(start),
        "endMin": parse_hhmm(end),
        "override": ov,
    }


def audit(actor: str, action: str, target: str, frm, to, meta: dict | None = None, actor_name: str = ""):
    try:
        create_row(
            "audit_log",
            {
                "actor": actor,
                "actorName": actor_name or "",
                "action": action,
                "targetUid": target,
                "fromValue": json.dumps(frm, ensure_ascii=False) if not isinstance(frm, str) else frm,
                "toValue": json.dumps(to, ensure_ascii=False) if not isinstance(to, str) else to,
                "at": iso(),
                "meta": json.dumps(meta or {}, ensure_ascii=False),
            },
        )
    except Exception:
        pass  # audit tidak boleh menggagalkan aksi utama


def save_photo(b64: str, prefix: str) -> str:
    """Simpan foto base64 ke bucket, kembalikan fileId. Kompresi diharapkan di klien (~25-50KB)."""
    raw = b64
    if "," in raw:
        raw = raw.split(",", 1)[1]
    data = base64.b64decode(raw, validate=True)
    if not data or len(data) > 5 * 1024 * 1024:
        raise ValueError("Ukuran foto tidak valid atau melebihi 5 MB")
    if not data.startswith(b"\xff\xd8\xff"):
        raise ValueError("File foto harus berupa JPEG")
    fid = ID.unique()
    name = f"{prefix}_{fid}.jpg"
    storage_admin().create_file(
        BUCKET,
        fid,
        InputFile.from_bytes(data, name, "image/jpeg"),
    )
    return fid


def open_session_masuk(uid: str) -> dict | None:
    """Sesi masuk yang belum ada pulangnya (dukung lintas tengah malam)."""
    rows = list_rows(
        "absensi",
        [Query.equal("uid", uid), Query.equal("jenis", "masuk"), Query.order_desc("waktu"), Query.limit(5)],
        limit=5,
    )
    for r in rows:
        sid = r.get("sessionId")
        if not sid:
            continue
        pulang = list_rows(
            "absensi",
            [Query.equal("uid", uid), Query.equal("jenis", "pulang"), Query.equal("sessionId", sid)],
            limit=1,
        )
        if not pulang:
            return r
    return None


def active_overtime(uid: str, tanggal: str) -> dict | None:
    rows = list_rows(
        "lembur",
        [
            Query.equal("uid", uid),
            Query.equal("tanggal", tanggal),
            Query.equal("status", ["confirmed", "submitted_hr"]),
        ],
        limit=5,
    )
    # status array query may not work on all versions — fallback filter
    for r in rows:
        if r.get("status") in ("confirmed", "submitted_hr"):
            return r
    # fallback tanpa filter status di query
    rows = list_rows("lembur", [Query.equal("uid", uid), Query.equal("tanggal", tanggal)], limit=10)
    for r in rows:
        if r.get("status") in ("confirmed", "submitted_hr"):
            return r
    return None


def has_coordinator(division: str) -> bool:
    if not division:
        return False
    rows = list_rows(
        "karyawan",
        [Query.equal("division", division), Query.equal("isCoordinator", True), Query.equal("status", "active")],
        limit=5,
    )
    return len(rows) > 0


# ---------- aksi ----------

def action_register(uid: str, body: dict) -> dict:
    existing = get_karyawan(uid)
    if existing:
        return {"error": "Akun sudah terdaftar", "code": 409}
    nik = str(body.get("nik") or "").strip()
    if len(nik) != 16 or not nik.isdigit():
        return {"error": "NIK harus 16 angka", "code": 400}
    # cek NIK ganda
    same = list_rows("karyawan", [Query.equal("nik", nik)], limit=1)
    if same:
        return {"error": "NIK sudah terdaftar", "code": 409}
    if not bool(body.get("registrationConsent")):
        return {"error": "Persetujuan pendaftaran wajib disetujui", "code": 400}
    foto_id = ""
    ktp_photo = body.get("ktpPhoto") or body.get("ktpBase64") or ""
    if ktp_photo:
        foto_id = save_photo(ktp_photo, f"ktp_{uid}")
    else:
        return {"error": "Foto KTP wajib dikirim", "code": 400}
    data = {
        "name": str(body.get("name") or "").strip(),
        "email": str(body.get("email") or "").strip(),
        "phone": str(body.get("phone") or "").strip(),
        "address": str(body.get("address") or "").strip(),
        "birthDate": str(body.get("birthDate") or "").strip(),
        "birthPlace": str(body.get("birthPlace") or "").strip(),
        "gender": str(body.get("gender") or "").strip(),
        "religion": str(body.get("religion") or "").strip(),
        "education": json.dumps(body.get("education") or {}, ensure_ascii=False),
        "workHistory": json.dumps(body.get("workHistory") or [], ensure_ascii=False),
        "nik": nik,
        "ktpPhoto": foto_id,
        "status": "pending",
        "registrationConsentAt": iso(),
        "position": "",
        "workStart": None,
        "workEnd": None,
        "jadwal": "normal",
        "isCoordinator": False,
        "nikConfirmedMismatch": False,
    }
    # rowId = uid user Appwrite
    create_row("karyawan", data, row_id=uid)
    return {"status": "pending"}


def action_profile(uid: str) -> dict:
    emp = get_karyawan(uid)
    return {"profil": emp}


def action_respond_interview(uid: str, body: dict) -> dict:
    emp = get_karyawan(uid)
    if not emp:
        return {"error": "Belum terdaftar", "code": 404}
    if emp.get("status") != "invited":
        return {"error": "Status bukan invited", "code": 400}
    resp = str(body.get("response") or "").strip()
    if resp not in ("attending", "cannot_attend"):
        return {"error": "response harus attending atau cannot_attend", "code": 400}
    update_row("karyawan", uid, {"interviewResponse": resp})
    return {"interviewResponse": resp}


def action_absen_masuk(uid: str, body: dict) -> dict:
    emp = get_karyawan(uid)
    if not emp:
        return {"error": "Belum terdaftar", "code": 404}
    if emp.get("status") != "active":
        return {"error": "Akun belum aktif", "code": 403}

    # Validasi ulang di server: perangkat, umur lokasi, skor wajah dan liveness.
    device_id = str(body.get("deviceId") or "").strip()
    if not device_id:
        return {"error": "Identitas perangkat wajib dikirim", "code": 400}
    bound_device = str(emp.get("deviceId") or "").strip()
    if bound_device and bound_device != device_id:
        return {"error": "Perangkat tidak sesuai dengan perangkat yang terdaftar. Hubungi HR.", "code": 403}
    try:
        loc_age = int(body.get("locationAgeMs") or 999999)
        face_score = float(body.get("faceScore") or 0)
        spoof_score = float(body.get("spoofScore", 999))
        start_similarity = float(body.get("startSimilarity") or 0)
    except (TypeError, ValueError):
        return {"error": "Data verifikasi absensi tidak valid", "code": 400}
    office_check = get_office()
    if not all(math.isfinite(v) for v in (face_score, spoof_score, start_similarity)) or not (-1.0 <= face_score <= 1.0) or not (0.0 <= spoof_score <= 1.0) or not (-1.0 <= start_similarity <= 1.0):
        return {"error": "Nilai verifikasi wajah/liveness tidak valid", "code": 400}
    if loc_age < 0 or loc_age > 120000:
        return {"error": "Lokasi GPS sudah kedaluwarsa. Ambil lokasi kembali.", "code": 400}
    if bool(body.get("mockLocation") or body.get("isMock")):
        return {"error": "Lokasi tiruan tidak diizinkan", "code": 403}
    if face_score < float(office_check.get("faceThreshold") or 0.65):
        return {"error": "Kemiripan wajah tidak memenuhi batas server", "code": 403}
    if spoof_score > float(office_check.get("spoofThreshold") or 0.20) or start_similarity < 0.5:
        return {"error": "Pemeriksaan liveness tidak memenuhi batas server", "code": 403}
    client_time = int(body.get("locationTimeMillis") or 0)
    now_ms = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    if client_time and abs(now_ms - client_time) > 180000:
        return {"error": "Waktu pengambilan lokasi tidak valid atau terlalu lama", "code": 400}

    # cegah absen ganda / sesi masih terbuka
    open_sess = open_session_masuk(uid)
    if open_sess:
        return {"error": "Sudah absen masuk (sesi masih terbuka)", "code": 409, "sessionId": open_sess.get("sessionId")}

    server_now = now_wib()
    sched = resolve_employee_schedule(emp, server_now)
    if not sched["workDay"]:
        return {"error": "Hari ini libur / bukan hari kerja", "code": 400, "schedule": sched}

    office = get_office()
    lat = body.get("lat")
    lng = body.get("lng")
    accuracy = float(body.get("accuracy") or 9999)
    mock = bool(body.get("mockLocation") or body.get("isMock") or False)
    max_acc = float(office.get("maxAccuracyM") or 50)
    radius = float(office.get("radiusM") or 100)

    if lat is None or lng is None:
        return {"error": "Lokasi GPS wajib untuk absen masuk", "code": 400}
    lat, lng = float(lat), float(lng)
    if not all(math.isfinite(v) for v in (lat, lng, accuracy)) or not (-90 <= lat <= 90) or not (-180 <= lng <= 180) or accuracy < 0:
        return {"error": "Koordinat atau akurasi GPS tidak valid", "code": 400}
    if accuracy > max_acc:
        return {"error": f"Akurasi GPS buruk ({accuracy:.0f}m > {max_acc:.0f}m). Coba di luar ruangan.", "code": 400}

    dist = haversine_m(lat, lng, float(office["lat"]), float(office["lng"]))
    outside = dist > radius
    if outside:
        return {
            "error": f"Di luar radius kantor ({dist:.0f}m > {radius:.0f}m)",
            "code": 403,
            "distanceM": round(dist, 1),
        }

    status_late = lateness_status(minutes_of(server_now), sched["startMin"])
    foto = body.get("foto") or body.get("selfie") or body.get("photoBase64") or ""
    if not foto:
        return {"error": "Selfie wajib", "code": 400}
    foto_id = save_photo(foto, f"masuk_{uid}")
    session_id = ID.unique()
    tanggal = sched["tanggal"]

    row = create_row(
        "absensi",
        {
            "uid": uid,
            "name": emp.get("name") or "",
            "tanggal": tanggal,
            "jenis": "masuk",
            "waktu": iso(server_now.astimezone(dt.timezone.utc)),
            "foto": foto_id,
            "lat": lat,
            "lng": lng,
            "accuracy": accuracy,
            "distanceM": round(dist, 1),
            "statusKeterlambatan": status_late,
            "mockLocation": mock,
            "outsideRadius": False,
            "sessionId": session_id,
            "jadwalLabel": sched["label"],
            "jamMulai": sched["start"],
            "jamPulang": sched["end"],
            "clientTime": int(body.get("clientTime") or 0) or None,
            "note": "",
        },
    )
    if not bound_device:
        update_row("karyawan", uid, {"deviceId": device_id})
    return {
        "ok": True,
        "jenis": "masuk",
        "tanggal": tanggal,
        "waktu": row.get("waktu"),
        "statusKeterlambatan": status_late,
        "sessionId": session_id,
        "distanceM": round(dist, 1),
        "schedule": {k: sched[k] for k in ("label", "start", "end", "workDay")},
        "mockLocation": mock,
    }


def action_absen_pulang(uid: str, body: dict) -> dict:
    emp = get_karyawan(uid)
    if not emp:
        return {"error": "Belum terdaftar", "code": 404}
    if emp.get("status") != "active":
        return {"error": "Akun belum aktif", "code": 403}
    device_id = str(body.get("deviceId") or "").strip()
    if not device_id or (emp.get("deviceId") and emp.get("deviceId") != device_id):
        return {"error": "Perangkat tidak sesuai atau belum terdaftar. Hubungi HR.", "code": 403}
    try:
        if int(body.get("locationAgeMs") or 999999) > 120000:
            return {"error": "Lokasi GPS sudah kedaluwarsa. Ambil lokasi kembali.", "code": 400}
        face_score = float(body.get("faceScore") or 0)
        spoof_score = float(body.get("spoofScore", 999))
        start_similarity = float(body.get("startSimilarity") or 0)
        if not all(math.isfinite(v) for v in (face_score, spoof_score, start_similarity)) or not (-1 <= face_score <= 1) or not (0 <= spoof_score <= 1) or not (-1 <= start_similarity <= 1):
            return {"error": "Nilai verifikasi wajah/liveness tidak valid", "code": 400}
        if face_score < float(get_office().get("faceThreshold") or 0.65):
            return {"error": "Kemiripan wajah tidak memenuhi batas server", "code": 403}
        if spoof_score > float(get_office().get("spoofThreshold", 0.20)) or start_similarity < 0.5:
            return {"error": "Pemeriksaan liveness tidak memenuhi batas server", "code": 403}
    except (TypeError, ValueError):
        return {"error": "Data verifikasi absensi tidak valid", "code": 400}
    if bool(body.get("mockLocation") or body.get("isMock")):
        return {"error": "Lokasi tiruan tidak diizinkan", "code": 403}

    open_sess = open_session_masuk(uid)
    if not open_sess:
        return {"error": "Belum ada absen masuk yang terbuka", "code": 400}

    server_now = now_wib()
    # tanggal rekap mengikuti tanggal masuk sesi
    tanggal = open_sess.get("tanggal") or date_str(server_now)
    session_id = open_sess.get("sessionId")
    sched = resolve_employee_schedule(emp, server_now)

    # Lembur aktif mengunci absen pulang sampai 5 menit sebelum selesai
    ot = active_overtime(uid, tanggal)
    if ot and ot.get("status") in ("confirmed", "submitted_hr") and not body.get("earlyLeave"):
        end_min = parse_hhmm(ot.get("end") or "00:00")
        now_min = minutes_of(server_now)
        # dukung lembur lewat tengah malam: jika end < start, anggap end di hari berikutnya
        ot_start = parse_hhmm(ot.get("start") or "00:00")
        if end_min < ot_start:
            # bandingkan dengan menit dari tengah malam sesi
            if now_min > end_min and now_min < ot_start:
                pass  # sudah lewat end di pagi hari
            elif now_min < end_min - 5 or (now_min >= ot_start):
                if now_min < end_min - 5 or now_min >= ot_start:
                    if not (now_min >= end_min - 5 and (end_min >= ot_start or now_min <= end_min)):
                        # sederhanakan: kunci jika masih dalam jendela lembur
                        if now_min < end_min - 5 or now_min >= ot_start:
                            return {
                                "error": "Sedang lembur. Absen pulang terkunci sampai 5 menit sebelum selesai lembur. Ajukan pulang cepat jika darurat.",
                                "code": 403,
                                "overtime": {"start": ot.get("start"), "end": ot.get("end"), "id": ot.get("$id")},
                            }
        else:
            if ot_start <= now_min < end_min - 5:
                return {
                    "error": "Sedang lembur. Absen pulang terkunci sampai 5 menit sebelum selesai lembur. Ajukan pulang cepat jika darurat.",
                    "code": 403,
                    "overtime": {"start": ot.get("start"), "end": ot.get("end"), "id": ot.get("$id")},
                }

    office = get_office()
    lat = body.get("lat")
    lng = body.get("lng")
    accuracy = float(body.get("accuracy") or 9999)
    mock = bool(body.get("mockLocation") or body.get("isMock") or False)
    outside = False
    dist = None
    if lat is None or lng is None:
        return {"error": "Lokasi GPS wajib untuk absen pulang", "code": 400}
    lat, lng = float(lat), float(lng)
    if not all(math.isfinite(v) for v in (lat, lng, accuracy)) or not (-90 <= lat <= 90) or not (-180 <= lng <= 180) or accuracy < 0:
        return {"error": "Koordinat atau akurasi GPS tidak valid", "code": 400}
    if accuracy > float(office.get("maxAccuracyM") or 50):
        return {"error": "Akurasi GPS terlalu buruk untuk mencatat absen pulang", "code": 400}
    dist = haversine_m(lat, lng, float(office["lat"]), float(office["lng"]))
    outside = dist > float(office.get("radiusM") or 100)
    # Pulang tetap boleh dicatat di luar radius; status outsideRadius disimpan untuk HR.

    foto = body.get("foto") or body.get("selfie") or body.get("photoBase64") or ""
    if not foto:
        return {"error": "Selfie wajib", "code": 400}
    foto_id = save_photo(foto, f"pulang_{uid}")

    row = create_row(
        "absensi",
        {
            "uid": uid,
            "name": emp.get("name") or "",
            "tanggal": tanggal,
            "jenis": "pulang",
            "waktu": iso(server_now.astimezone(dt.timezone.utc)),
            "foto": foto_id,
            "lat": float(lat) if lat is not None else None,
            "lng": float(lng) if lng is not None else None,
            "accuracy": accuracy if lat is not None else None,
            "distanceM": round(dist, 1) if dist is not None else None,
            "statusKeterlambatan": "",
            "mockLocation": mock,
            "outsideRadius": outside,
            "sessionId": session_id,
            "overtimeId": (ot or {}).get("$id") or "",
            "jadwalLabel": sched["label"],
            "jamMulai": open_sess.get("jamMulai") or sched["start"],
            "jamPulang": open_sess.get("jamPulang") or sched["end"],
            "clientTime": int(body.get("clientTime") or 0) or None,
            "note": str(body.get("note") or ""),
        },
    )
    return {
        "ok": True,
        "jenis": "pulang",
        "tanggal": tanggal,
        "waktu": row.get("waktu"),
        "sessionId": session_id,
        "outsideRadius": outside,
        "distanceM": round(dist, 1) if dist is not None else None,
        "mockLocation": mock,
    }


def action_riwayat_absen(uid: str, body: dict) -> dict:
    limit = min(int(body.get("limit") or 30), 100)
    rows = list_rows(
        "absensi",
        [Query.equal("uid", uid), Query.order_desc("waktu"), Query.limit(limit)],
        limit=limit,
    )
    return {"riwayat": rows}


def action_ajukan_lembur(uid: str, body: dict) -> dict:
    emp = get_karyawan(uid)
    if not emp or emp.get("status") != "active":
        return {"error": "Akun belum aktif", "code": 403}
    server_now = now_wib()
    sched = resolve_employee_schedule(emp, server_now)
    now_min = minutes_of(server_now)
    # tombol lembur hanya setelah jam pulang
    if now_min < sched["endMin"]:
        return {"error": f"Form lembur baru tersedia setelah jam pulang ({sched['end']})", "code": 400}

    start = str(body.get("start") or "").strip()
    end = str(body.get("end") or "").strip()
    note = str(body.get("note") or "").strip()
    try:
        parse_hhmm(start)
        parse_hhmm(end)
    except Exception:
        return {"error": "Format jam harus HH:MM", "code": 400}

    division = emp.get("division") or ""
    mandiri = not has_coordinator(division)
    status = "submitted_hr" if mandiri else "pending_coord"
    row = create_row(
        "lembur",
        {
            "uid": uid,
            "name": emp.get("name") or "",
            "tanggal": sched["tanggal"],
            "start": start,
            "end": end,
            "status": status,
            "note": note,
            "approvedBy": "",
            "approvedAt": "",
            "submittedAt": iso() if mandiri else "",
            "earlyLeaveAt": "",
            "earlyLeaveReason": "",
            "isMandiri": mandiri,
            "division": division,
        },
    )
    return {"ok": True, "lembur": row, "isMandiri": mandiri}


def action_konfirmasi_lembur(uid: str, body: dict) -> dict:
    """Koordinator menyetujui/menolak pengajuan anak buah."""
    emp = get_karyawan(uid)
    if not emp or not emp.get("isCoordinator"):
        return {"error": "Hanya koordinator", "code": 403}
    lembur_id = str(body.get("lemburId") or "")
    keputusan = str(body.get("keputusan") or "").strip()  # confirm | reject
    if keputusan not in ("confirm", "reject"):
        return {"error": "keputusan harus confirm atau reject", "code": 400}
    try:
        row = row_data(db_admin().get_row(DB, "lembur", lembur_id))
    except AppwriteException:
        return {"error": "Pengajuan tidak ditemukan", "code": 404}
    if row.get("division") != emp.get("division"):
        return {"error": "Bukan divisi Anda", "code": 403}
    if row.get("status") != "pending_coord":
        return {"error": "Status pengajuan bukan pending_coord", "code": 400}
    new_status = "confirmed" if keputusan == "confirm" else "rejected"
    updated = update_row(
        "lembur",
        lembur_id,
        {"status": new_status, "approvedBy": uid, "approvedAt": iso()},
    )
    audit(uid, f"lembur_{keputusan}", row.get("uid", ""), row.get("status"), new_status, {"lemburId": lembur_id}, emp.get("name") or "")
    return {"ok": True, "lembur": updated}


def action_submit_lembur_hr(uid: str, body: dict) -> dict:
    """Koordinator mengirim daftar lembur yang sudah confirmed ke HR."""
    emp = get_karyawan(uid)
    if not emp or not emp.get("isCoordinator"):
        return {"error": "Hanya koordinator", "code": 403}
    ids = body.get("lemburIds") or []
    if not isinstance(ids, list) or not ids:
        return {"error": "lemburIds wajib (array)", "code": 400}
    hasil = []
    for lid in ids:
        try:
            row = row_data(db_admin().get_row(DB, "lembur", lid))
        except AppwriteException:
            hasil.append({"id": lid, "error": "tidak ditemukan"})
            continue
        if row.get("division") != emp.get("division"):
            hasil.append({"id": lid, "error": "bukan divisi Anda"})
            continue
        if row.get("status") != "confirmed":
            hasil.append({"id": lid, "error": f"status={row.get('status')}"})
            continue
        update_row("lembur", lid, {"status": "submitted_hr", "submittedAt": iso()})
        hasil.append({"id": lid, "ok": True})
    return {"ok": True, "hasil": hasil}


def action_pulang_cepat_lembur(uid: str, body: dict) -> dict:
    """Pengajuan pulang lebih cepat saat lembur (darurat)."""
    emp = get_karyawan(uid)
    if not emp or emp.get("status") != "active":
        return {"error": "Akun belum aktif", "code": 403}
    tanggal = str(body.get("tanggal") or date_str())
    reason = str(body.get("reason") or "").strip()
    ot = active_overtime(uid, tanggal)
    if not ot:
        return {"error": "Tidak ada lembur aktif", "code": 400}
    division = emp.get("division") or ""
    mandiri = not has_coordinator(division)
    if mandiri:
        # karyawan mandiri: cukup lapor ke HR, buka absen
        update_row(
            "lembur",
            ot["$id"],
            {"status": "early_leave", "earlyLeaveAt": iso(), "earlyLeaveReason": reason},
        )
        return {"ok": True, "earlyLeave": True, "isMandiri": True, "message": "Dilaporkan ke HR. Absen pulang terbuka."}
    # dengan koordinator: butuh persetujuan (status pending early — sederhanakan: update note, status tetap sampai koordinator konfirmasi via konfirmasi_lembur dengan meta)
    # Untuk tahap 1: tandai early_leave_request di note; koordinator pakai konfirmasi
    update_row(
        "lembur",
        ot["$id"],
        {
            "earlyLeaveReason": reason,
            "note": (ot.get("note") or "") + f" | EARLY_LEAVE_REQUEST: {reason}",
        },
    )
    return {
        "ok": True,
        "earlyLeave": False,
        "pendingCoordinator": True,
        "message": "Menunggu persetujuan koordinator untuk pulang cepat.",
        "lemburId": ot["$id"],
    }


def action_set_jadwal_harian(uid: str, body: dict) -> dict:
    """
    Koordinator mengatur shift anak buah per tanggal/rentang.
    Body: { targets: [{uid, tanggal, jenis}], note? }
    Atau: { targetUid, from, to, jenis, note? }
    """
    emp = get_karyawan(uid)
    if not emp:
        return {"error": "Tidak ditemukan", "code": 404}
    # Hak HR tidak boleh ditentukan dari flag body yang dapat dimanipulasi klien.
    is_hr = False
    if not emp.get("isCoordinator"):
        return {"error": "Hanya koordinator yang dapat mengubah jadwal melalui endpoint ini", "code": 403}

    targets = body.get("targets")
    if not targets:
        # rentang
        target_uid = str(body.get("targetUid") or "")
        frm = str(body.get("from") or "")
        to = str(body.get("to") or frm)
        jenis = normalize_jadwal(body.get("jenis"))
        if not target_uid or not frm:
            return {"error": "targetUid dan from wajib", "code": 400}
        try:
            d0 = dt.date.fromisoformat(frm)
            d1 = dt.date.fromisoformat(to)
        except ValueError:
            return {"error": "Format tanggal YYYY-MM-DD", "code": 400}
        targets = []
        d = d0
        while d <= d1:
            targets.append({"uid": target_uid, "tanggal": d.isoformat(), "jenis": jenis})
            d += dt.timedelta(days=1)

    hasil = []
    today = now_wib().date()
    for t in targets:
        tuid = str(t.get("uid") or "")
        tanggal = str(t.get("tanggal") or "")
        jenis = normalize_jadwal(t.get("jenis"))
        if not tuid or not tanggal:
            hasil.append({"error": "uid/tanggal kosong"})
            continue
        if tuid == uid and not is_hr:
            hasil.append({"uid": tuid, "tanggal": tanggal, "error": "Koordinator tidak boleh mengatur jadwal sendiri"})
            continue
        try:
            d = dt.date.fromisoformat(tanggal)
        except ValueError:
            hasil.append({"uid": tuid, "error": "tanggal invalid"})
            continue
        # larang perubahan mundur
        if d < today:
            hasil.append({"uid": tuid, "tanggal": tanggal, "error": "Tidak boleh ubah jadwal masa lalu"})
            continue
        # kunci jika sudah absen masuk hari itu
        absen = list_rows(
            "absensi",
            [Query.equal("uid", tuid), Query.equal("tanggal", tanggal), Query.equal("jenis", "masuk")],
            limit=1,
        )
        if absen:
            hasil.append({"uid": tuid, "tanggal": tanggal, "error": "Sudah absen masuk — jadwal terkunci"})
            continue
        target_emp = get_karyawan(tuid)
        if not target_emp:
            hasil.append({"uid": tuid, "error": "Karyawan tidak ditemukan"})
            continue
        if not is_hr and (target_emp.get("division") or "") != (emp.get("division") or ""):
            hasil.append({"uid": tuid, "error": "Bukan divisi Anda"})
            continue
        # pastikan jam mulai jadwal baru belum terlewati hari ini
        if d == today:
            _, start, _, _ = resolve_daily(d, jenis, target_emp.get("workStart") or "08:00", target_emp.get("workEnd") or "16:00")
            if minutes_of(now_wib()) >= parse_hhmm(start):
                hasil.append({"uid": tuid, "tanggal": tanggal, "error": "Jam mulai jadwal baru sudah lewat"})
                continue

        existing = get_jadwal_override(tuid, tanggal)
        from_jenis = (existing or {}).get("jenis") or target_emp.get("jadwal") or "normal"
        payload = {
            "uid": tuid,
            "tanggal": tanggal,
            "jenis": jenis,
            "division": target_emp.get("division") or emp.get("division") or "",
            "setBy": uid,
            "setAt": iso(),
            "fromJenis": from_jenis,
            "note": str(body.get("note") or t.get("note") or ""),
        }
        if existing:
            update_row("jadwal_harian", existing["$id"], payload)
            rid = existing["$id"]
        else:
            rid = create_row("jadwal_harian", payload)["$id"]
        audit(uid, "set_jadwal", tuid, from_jenis, jenis, {"tanggal": tanggal, "row": rid}, emp.get("name") or "")
        hasil.append({"uid": tuid, "tanggal": tanggal, "jenis": jenis, "ok": True})
    return {"ok": True, "hasil": hasil}


def action_list_jadwal(uid: str, body: dict) -> dict:
    frm = str(body.get("from") or date_str())
    to = str(body.get("to") or frm)
    target = str(body.get("uid") or uid)
    if target != uid:
        caller = get_karyawan(uid) or {}
        target_emp = get_karyawan(target) or {}
        if not caller.get("isCoordinator") or not target_emp or (caller.get("division") or "") != (target_emp.get("division") or ""):
            return {"error": "Tidak berhak melihat jadwal karyawan ini", "code": 403}
    rows = list_rows(
        "jadwal_harian",
        [
            Query.equal("uid", target),
            Query.greater_than_equal("tanggal", frm),
            Query.less_than_equal("tanggal", to),
            Query.limit(62),
        ],
        limit=62,
    )
    return {"jadwal": rows}


def action_office_config(_uid: str, _body: dict) -> dict:
    return {"office": get_office()}


# ---------- entrypoint ----------


def action_register_face(uid: str, body: dict) -> dict:
    emp = get_karyawan(uid)
    if not emp:
        return {"error": "Belum terdaftar", "code": 404}
    until = emp.get("faceEnrollmentUntil")
    if emp.get("status") != "invited" or emp.get("interviewResponse") != "attending":
        return {"error": "Pendaftaran wajah hanya tersedia setelah undangan wawancara dikonfirmasi hadir", "code": 403}
    consent_version = str(body.get("consentVersion") or "").strip()
    if consent_version != "1.0-2026-12":
        return {"error": "Persetujuan penggunaan data belum dikonfirmasi atau versinya sudah berubah", "code": 403}
    try:
        expiry = dt.datetime.fromisoformat(str(until).replace("Z", "+00:00")) if until else None
    except ValueError:
        expiry = None
    if not expiry or expiry <= dt.datetime.now(dt.timezone.utc):
        return {"error": "Masa pendaftaran wajah sudah berakhir atau belum dibuka HR", "code": 403}
    embedding = body.get("embedding") or []
    if not isinstance(embedding, list) or len(embedding) != 576:
        return {"error": "Embedding wajah harus berisi tepat 576 nilai (3 template x 192)", "code": 400}
    try:
        spoof = float(body.get("spoofScore", 999))
    except (TypeError, ValueError):
        spoof = 999
    threshold = float(get_office().get("spoofThreshold") or 0.20)
    if spoof > threshold:
        return {"error": "Pemeriksaan liveness tidak memenuhi batas server", "code": 403}
    foto = body.get("masterPhoto") or body.get("photoBase64") or ""
    if not foto:
        return {"error": "Foto master wajib dikirim dalam Base64 JPEG", "code": 400}
    foto_id = save_photo(foto, f"face_{uid}")
    update_row("karyawan", uid, {
        "status": "face_ready",
        "faceEmbedding": json.dumps(embedding),
        "masterPhoto": foto_id,
        "faceConsentVersion": consent_version,
        "faceConsentAt": iso(),
    })
    return {"status": "face_ready", "masterPhoto": foto_id}


def action_list_holidays(uid: str, body: dict) -> dict:
    year = str(body.get("year") or now_wib().year)
    rows = list_rows("holidays", [Query.limit(400)], limit=400)
    filtered = [r for r in rows if str(r.get("tanggal") or "").startswith(year)]
    return {"holidays": filtered}


def action_notifications(uid: str, body: dict) -> dict:
    # Pemberitahuan yang dibuat HR Desktop disimpan pada tabel Appwrite `pemberitahuan`.
    # Gunakan service key di server; jangan membuka tabel ini langsung dari APK.
    rows = list_rows("pemberitahuan", [Query.limit(200)], limit=200)
    rows.sort(key=lambda r: str(r.get("waktu") or ""), reverse=True)
    return {"rows": rows}


def action_lembur_aktif(uid: str, body: dict) -> dict:
    tanggal = str(body.get("tanggal") or date_str())
    ot = active_overtime(uid, tanggal)
    return {"lembur": ot}


def action_list_lembur_koordinator(uid: str, body: dict) -> dict:
    emp = get_karyawan(uid)
    if not emp or not emp.get("isCoordinator"):
        return {"error": "Hanya koordinator", "code": 403}
    division = emp.get("division") or ""
    rows = list_rows("lembur", [Query.equal("division", division), Query.limit(100)], limit=100)
    rows = [r for r in rows if r.get("status") in ("pending_coord", "confirmed")]
    return {"rows": rows}


def action_riwayat_lembur(uid: str, body: dict) -> dict:
    limit = min(int(body.get("limit") or 50), 100)
    rows = list_rows("lembur", [Query.equal("uid", uid), Query.limit(limit)], limit=limit)
    return {"rows": rows}


def action_ajukan_izin(uid: str, body: dict) -> dict:
    """Stub izin: simpan di audit_log + ekstra karyawan (tabel izin penuh di tahap berikutnya)."""
    emp = get_karyawan(uid)
    if not emp or emp.get("status") != "active":
        return {"error": "Akun belum aktif", "code": 403}
    audit(
        uid,
        "ajukan_izin",
        uid,
        "",
        {
            "startDate": body.get("startDate"),
            "endDate": body.get("endDate"),
            "reason": body.get("reason"),
            "category": body.get("category"),
            "attachment": body.get("attachment") or "",
        },
        actor_name=emp.get("name") or "",
    )
    return {"ok": True, "status": "pending"}


def action_ajukan_terlambat(uid: str, body: dict) -> dict:
    emp = get_karyawan(uid)
    if not emp or emp.get("status") != "active":
        return {"error": "Akun belum aktif", "code": 403}
    audit(
        uid,
        "ajukan_terlambat",
        uid,
        "",
        {
            "date": body.get("date"),
            "reason": body.get("reason"),
            "requestedTime": body.get("requestedTime"),
            "attachment": body.get("attachment") or "",
        },
        actor_name=emp.get("name") or "",
    )
    return {"ok": True, "status": "pending"}


def _dok_payload(doc_id: str) -> dict:
    try:
        row = row_data(db_admin().get_row(DB, "dok", doc_id))
        raw = row.get("payload") or "{}"
        return json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        return {}


def action_cek_izin_terlambat(uid: str, body: dict) -> dict:
    target_date = str(body.get("date") or date_str())
    reviews = _dok_payload("late_permission_reviews")
    logs = list_rows("audit_log", [Query.equal("actor", uid), Query.equal("action", "ajukan_terlambat"), Query.order_desc("at")], limit=100)
    for row in logs:
        try: meta = json.loads(row.get("toValue") or row.get("meta") or "{}")
        except Exception: meta = {}
        if str(meta.get("date") or "") == target_date:
            status = (reviews.get(row.get("$id")) or {}).get("status", "pending")
            return {"approved": status == "approved", "status": status, "requestId": row.get("$id")}
    return {"approved": False, "status": "not_submitted"}


def action_register_fcm_token(uid: str, body: dict) -> dict:
    token = str(body.get("token") or "")
    if token:
        update_row("karyawan", uid, {"ekstra": json.dumps({**(json.loads((get_karyawan(uid) or {}).get("ekstra") or "{}")), "fcmToken": token})})
    return {"ok": True}


def action_today(uid: str, body: dict) -> dict:
    tanggal = str(body.get("tanggal") or date_str())
    rows = list_rows("absensi", [Query.equal("uid", uid), Query.equal("tanggal", tanggal), Query.order_asc("waktu")], limit=20)
    masuk = next((r for r in rows if r.get("jenis") == "masuk"), None)
    pulang = next((r for r in reversed(rows) if r.get("jenis") == "pulang"), None)
    doc = {"date": tanggal}
    if masuk:
        doc["checkIn"] = {"ts": masuk.get("waktu"), "sessionId": masuk.get("sessionId"), "status": masuk.get("statusKeterlambatan")}
    if pulang:
        doc["checkOut"] = {"ts": pulang.get("waktu"), "sessionId": pulang.get("sessionId")}
    return {"doc": doc if masuk or pulang else None}


def action_riwayat_izin(uid: str, body: dict) -> dict:
    logs = list_rows("audit_log", [Query.equal("actor", uid), Query.order_desc("at")], limit=100)
    out = []
    reviews = _dok_payload("late_permission_reviews")
    absence_reviews = _dok_payload("absence_reviews")
    for r in logs:
        if r.get("action") not in ("ajukan_izin", "ajukan_terlambat"):
            continue
        try:
            meta = json.loads(r.get("toValue") or r.get("meta") or "{}")
        except Exception:
            meta = {}
        out.append({
            "$id": r.get("$id"),
            "startDate": meta.get("startDate") or meta.get("date") or "",
            "endDate": meta.get("endDate") or meta.get("startDate") or meta.get("date") or "",
            "category": meta.get("category") or ("Izin Terlambat" if r.get("action") == "ajukan_terlambat" else "Tidak Masuk"),
            "reason": meta.get("reason") or "",
            "requestedTime": meta.get("requestedTime") or "",
            "status": ((absence_reviews.get(r.get("$id")) or {}).get("status") if r.get("action") == "ajukan_izin" else (reviews.get(r.get("$id")) or {}).get("status")) or "pending",
            "at": r.get("at") or "",
        })
    return {"rows": out}


def action_legacy_absen(uid: str, body: dict) -> dict:
    typ = str(body.get("type") or body.get("jenis") or "checkIn")
    payload = dict(body)
    payload["foto"] = payload.get("foto") or payload.get("photoBase64") or payload.get("photo") or ""
    return action_absen_pulang(uid, payload) if typ in ("checkOut", "pulang", "out") else action_absen_masuk(uid, payload)


def action_legacy_register(uid: str, body: dict) -> dict:
    payload = dict(body)
    payload["ktpPhoto"] = payload.get("ktpPhoto") or payload.get("ktpBase64") or ""
    return action_register(uid, payload)


def action_legacy_interview(uid: str, body: dict) -> dict:
    payload = dict(body)
    payload["response"] = payload.get("response") or payload.get("jawaban") or ""
    return action_respond_interview(uid, payload)


def action_legacy_face(uid: str, body: dict) -> dict:
    payload = dict(body)
    payload["masterPhoto"] = payload.get("masterPhoto") or payload.get("photoBase64") or ""
    return action_register_face(uid, payload)


def action_upload(uid: str, body: dict) -> dict:
    emp = get_karyawan(uid)
    if not emp:
        return {"error": "Akun belum terdaftar", "code": 403}
    encoded = str(body.get("fileBase64") or "")
    if not encoded:
        return {"error": "Lampiran kosong", "code": 400}
    try:
        raw = base64.b64decode(encoded.split(",", 1)[-1], validate=True)
    except Exception:
        return {"error": "Format lampiran Base64 tidak valid", "code": 400}
    if not raw or len(raw) > 2 * 1024 * 1024:
        return {"error": "Lampiran maksimal 2 MB", "code": 400}
    fid = save_photo(base64.b64encode(raw).decode("ascii"), f"attachment_{uid}")
    return {"ok": True, "fileId": fid}


def action_delete_upload(uid: str, body: dict) -> dict:
    fid = str(body.get("fileId") or body.get("path") or "").strip()
    if not fid:
        return {"ok": True}
    try:
        file_row = storage_admin().get_file(BUCKET, fid)
        if not str(file_row.get("name") or "").startswith(f"attachment_{uid}_"):
            return {"error": "Tidak berhak menghapus lampiran ini", "code": 403}
        storage_admin().delete_file(BUCKET, fid)
    except AppwriteException:
        pass
    return {"ok": True}


ACTIONS = {
    "register": action_register,
    "profile": action_profile,
    "respond_interview": action_respond_interview,
    "absen_masuk": action_absen_masuk,
    "absen_pulang": action_absen_pulang,
    "riwayat_absen": action_riwayat_absen,
    "ajukan_lembur": action_ajukan_lembur,
    "konfirmasi_lembur": action_konfirmasi_lembur,
    "submit_lembur_hr": action_submit_lembur_hr,
    "pulang_cepat_lembur": action_pulang_cepat_lembur,
    "set_jadwal_harian": action_set_jadwal_harian,
    "list_jadwal": action_list_jadwal,
    "office_config": action_office_config,
    "register_face": action_register_face,
    "list_holidays": action_list_holidays,
    "notifications": action_notifications,
    "lembur_aktif": action_lembur_aktif,
    "list_lembur_koordinator": action_list_lembur_koordinator,
    "riwayat_lembur": action_riwayat_lembur,
    "ajukan_izin": action_ajukan_izin,
    "ajukan_terlambat": action_ajukan_terlambat,
    "cek_izin_terlambat": action_cek_izin_terlambat,
    "register_fcm_token": action_register_fcm_token,
    "today": action_today,
    "riwayat_izin": action_riwayat_izin,
    "unggah": action_upload,
    "hapus_lampiran": action_delete_upload,
    # Alias kompatibilitas untuk APK yang dibangun dari source sebelum kontrak API diseragamkan.
    "saya": action_profile,
    "get_profile": action_profile,
    "office": action_office_config,
    "configKantor": action_office_config,
    "hariIni": action_today,
    "riwayat": action_riwayat_absen,
    "daftar": action_legacy_register,
    "konfirmasi": action_legacy_interview,
    "wajah": action_legacy_face,
    "absen": action_legacy_absen,
    "fotoSaya": lambda uid, body: {"fileId": (get_karyawan(uid) or {}).get("masterPhoto") or "", "url": ""},
    "bersihkan": action_delete_upload,
}


def main(context):
    """Appwrite function entry (context.req / context.res)."""
    try:
        req = context.req
        headers = {k.lower(): v for k, v in (req.headers or {}).items()}
        jwt = headers.get("x-appwrite-user-jwt") or headers.get("x-appwrite-jwt") or ""
        # body
        raw = req.body or req.body_text or "{}"
        if isinstance(raw, (bytes, bytearray)):
            raw = raw.decode("utf-8", errors="replace")
        if isinstance(raw, dict):
            body = raw
        else:
            try:
                body = json.loads(raw) if raw else {}
            except (json.JSONDecodeError, TypeError):
                body = {}
        if not isinstance(body, dict):
            return context.res.json({"error": "Body harus berupa objek JSON", "code": 400}, 400)
        action = str(body.get("action") or "").strip()

        # Identitas hanya boleh berasal dari konteks autentikasi Appwrite.
        # Jangan pernah mempercayai body.uid yang dapat dimanipulasi klien.
        uid = headers.get("x-appwrite-user-id") or ""
        if not uid and jwt:
            try:
                account = Account(user_client(jwt)).get()
                uid = account.get("$id") or account.get("id") or ""
            except Exception:
                uid = ""
        if not uid and action not in ("office_config",):
            return context.res.json({"error": "Unauthorized", "code": 401}, 401)

        if action not in ACTIONS:
            return context.res.json({"error": f"Aksi tidak dikenal: {action}", "code": 400, "known": list(ACTIONS)}, 400)

        if not API_KEY:
            return context.res.json({"error": "Server misconfigured: APPWRITE_API_KEY kosong", "code": 500}, 500)

        result = ACTIONS[action](uid, body)
        code = int(result.pop("code", 200)) if isinstance(result, dict) and "code" in result else 200
        if "error" in result and code == 200:
            code = 400
        return context.res.json(result, code)
    except Exception as e:
        # tampilkan penyebab di masa pengembangan
        return context.res.json(
            {
                "error": "kesalahan server",
                "detail": str(e),
                "trace": traceback.format_exc()[-1500:],
                "code": 500,
            },
            500,
        )


# Kompatibilitas runtime yang memanggil module-level handler
def handler(context):
    return main(context)
