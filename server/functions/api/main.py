import base64, hashlib, json, os, re
from datetime import datetime, timedelta, timezone
from appwrite.client import Client
from appwrite.exception import AppwriteException
from appwrite.input_file import InputFile
from appwrite.query import Query
from appwrite.services.tables_db import TablesDB
from appwrite.services.storage import Storage
from appwrite.services.users import Users

WAJIB = {'name':120,'phone':30,'address':500,'birthDate':20,'nik':16,'birthPlace':80,'gender':20,'religion':30}

def fid(path):
    return 'f' + hashlib.sha1(path.encode()).hexdigest()[:31]

def lj(v, kosong):
    try: return json.loads(v) if v else kosong
    except ValueError: return kosong

def profil(r):
    p = {k: v for k, v in r.items() if not k.startswith('$')}
    p['education'] = lj(p.get('education'), {})
    for k in ('workHistory', 'faceEmbedding', 'workDays'):
        p[k] = lj(p.get(k), [])
    return p

import math

KANTOR = {'lat': -7.050674, 'lng': 110.632633, 'radius': 100.0, 'akurasi': 50.0, 'wajah': 0.65, 'spoof': 1.0}
UUID_RE = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}', re.I)

def kantor(db):
    """Lokasi dan radius yang disimpan HR (tabel dok, baris 'office'); bawaan bila belum ada."""
    k = dict(KANTOR)
    try:
        x = db.get_row('belgindo', 'dok', 'office').to_dict()
    except AppwriteException as e:
        if e.code != 404: raise
        return k
    o = lj(x.get('data', x).get('payload'), {})
    for asal, tujuan in (('lat', 'lat'), ('lng', 'lng'), ('radiusM', 'radius'), ('maxAccuracyM', 'akurasi')):
        v = o.get(asal)
        if fin(v) and (v > 0 or asal in ('lat', 'lng')):
            k[tujuan] = float(v)
    return k

def fin(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

def menit(t):
    m = re.fullmatch(r'([01]\d|2[0-3]):([0-5]\d)', t or '')
    return int(m[1]) * 60 + int(m[2]) if m else None

def jarak(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 12742000 * math.asin(math.sqrt(h))

def label_shift(v):
    v = re.sub(r'[ _-]', '', str(v or 'normal').strip().lower())
    return 'shift1' if v in ('shift1', '1', 'pagi') else 'shift2' if v in ('shift2', '2', 'siang', 'sore') else 'normal'

def jadwal(r, tgl):
    """Jadwal harian. Aturan jam absen sama untuk semua jadwal; hanya jam mulainya yang berbeda."""
    wd, label = tgl.isoweekday(), label_shift(r.get('shiftLabel'))
    mulai, selesai = r.get('workStart') or '08:00', r.get('workEnd') or '16:00'
    hari = [int(x) for x in lj(r.get('workDays'), []) if str(x).isdigit()]
    if wd == 7 or (hari and wd not in hari):
        return {'label': label, 'startTime': mulai, 'endTime': selesai, 'workDay': False}
    if label != 'normal':
        pasang = {('shift1', 0): ('06:00', '14:00'), ('shift2', 0): ('14:00', '22:00'),
                  ('shift1', 1): ('06:00', '11:30'), ('shift2', 1): ('11:30', '17:00')}[(label, int(wd == 6))]
        return {'label': label, 'startTime': pasang[0], 'endTime': pasang[1], 'workDay': True}
    return {'label': 'normal', 'startTime': mulai, 'workDay': True,
            'endTime': '16:30' if wd == 5 else '13:00' if wd == 6 else selesai}

def tingkat(mnt, mulai):
    """Bel masuk 5 menit sebelum jam mulai."""
    if mnt <= mulai - 5: return 'normal'
    if mnt <= mulai: return 'ringan'
    if mnt <= mulai + 5: return 'berat'
    return 'berat_menunggu_hr'

def baris(db, rid):
    try:
        x = db.get_row('belgindo', 'absensi', rid).to_dict()
        return x.get('data', x)
    except AppwriteException as e:
        if e.code != 404: raise
        return None

def hari_doc(rows):
    doc = {}
    for x in rows:
        info = lj(x.get('info'), {})
        e = {'ts': x['waktu'], 'scheduleStart': info.get('scheduleStart'), 'scheduleEnd': info.get('scheduleEnd'),
             'scheduleLabel': info.get('scheduleLabel'), 'lateLevel': info.get('lateLevel'), 'distanceM': info.get('distanceM')}
        doc.update(uid=x['uid'], date=x['tanggal'])
        doc['checkIn' if x['jenis'] == 'masuk' else 'checkOut'] = e
        if x['jenis'] == 'masuk':
            doc['schedule'] = {'label': e['scheduleLabel'], 'startTime': e['scheduleStart'], 'endTime': e['scheduleEnd'], 'workDay': True}
    return doc

def main(context):
    req, res = context.req, context.res
    uid = req.headers.get('x-appwrite-user-id')   # diisi server Appwrite
    if not uid:
        return res.json({'error': 'Harus login'}, 401)
    c = Client()
    c.set_endpoint(os.environ['APPWRITE_FUNCTION_API_ENDPOINT'])
    c.set_project(os.environ['APPWRITE_FUNCTION_PROJECT_ID'])
    c.set_key(req.headers['x-appwrite-key'])
    db = TablesDB(c)
    try:
        d = json.loads(req.body_text or '{}')
        try:
            row = db.get_row('belgindo', 'karyawan', uid).to_dict()
        except AppwriteException as e:
            if e.code != 404: raise
            row = None
        if d.get('aksi') == 'saya':
            k = kantor(db)
            return res.json({'profil': profil(row.get('data', row)) if row else None,
                             'kantor': {'lat': k['lat'], 'lng': k['lng'], 'radiusM': k['radius'], 'maxAccuracyM': k['akurasi']}})
        if d.get('aksi') in ('libur', 'pemberitahuan'):
            tabel = 'holidays' if d['aksi'] == 'libur' else 'pemberitahuan'
            if tabel == 'pemberitahuan' and (not row or row.get('data', row).get('status') != 'active'):
                return res.json({'rows': []})
            urut = Query.order_asc('tanggal') if tabel == 'holidays' else Query.order_desc('$createdAt')
            try:
                hasil = db.list_rows('belgindo', tabel, [urut, Query.limit(100 if tabel == 'holidays' else 30)]).to_dict()
            except AppwriteException as e:
                if e.code != 404: raise
                return res.json({'rows': []})
            kunci = ('tanggal', 'name', 'jenis') if tabel == 'holidays' else ('judul', 'isi', 'waktu')
            return res.json({'rows': [{k: x.get('data', x).get(k) or '' for k in kunci} for x in hasil.get('rows', [])]})
        if d.get('aksi') == 'konfirmasi':
            r = row.get('data', row) if row else {}
            jawab = d.get('jawaban')
            if r.get('status') != 'invited' or jawab not in ('attending', 'cannot_attend'):
                return res.json({'error': 'Tidak ada undangan interview yang bisa dijawab'}, 400)
            db.update_row('belgindo', 'karyawan', uid, {'interviewResponse': jawab})
            return res.json({'interviewResponse': jawab})
        if d.get('aksi') in ('unggah', 'wajah', 'bersihkan', 'fotoSaya'):
            if not row:
                return res.json({'error': 'Belum terdaftar'}, 403)
            r, aksi = row.get('data', row), d['aksi']
            if aksi == 'fotoSaya':
                if not r.get('masterPhoto'):
                    return res.json({'url': None})
                b = Storage(c).get_file_download('berkas', r['masterPhoto'])
                return res.json({'url': 'data:image/jpeg;base64,' + base64.b64encode(b).decode()})
            path = str(d.get('path', ''))
            if not path.startswith('master/' + uid + '_') or len(path) > 120:
                raise ValueError('Path tidak valid')
            f = fid(path)
            if aksi == 'bersihkan':
                if r.get('masterPhoto') != f:
                    try:
                        Storage(c).delete_file('berkas', f)
                    except AppwriteException as e:
                        if e.code != 404: raise
                return res.json({'ok': True})
            try:
                batas = datetime.fromisoformat(r.get('faceEnrollmentUntil') or '')
            except ValueError:
                batas = None
            if r.get('status') != 'invited' or not batas or batas <= datetime.now(timezone.utc):
                return res.json({'error': 'Pendaftaran wajah belum dibuka atau sudah berakhir'}, 403)
            if aksi == 'unggah':
                raw = base64.b64decode(d.get('fileBase64', ''), validate=True)
                if not raw.startswith(b'\xff\xd8') or len(raw) > 2 * 1024 * 1024:
                    raise ValueError('Foto harus JPEG maksimal 2 MB')
                try:
                    Storage(c).create_file('berkas', f, InputFile.from_bytes(raw, 'wajah.jpg'))
                except AppwriteException as e:
                    if e.code != 409: raise
                return res.json({'fileId': f})
            emb = d.get('embedding')
            if not isinstance(emb, list) or len(emb) != 576 or not all(isinstance(x, (int, float)) and abs(x) < 1e3 for x in emb):
                raise ValueError('Templat wajah tidak valid')
            Storage(c).get_file('berkas', f)
            nu = datetime.now(timezone.utc).isoformat(timespec='seconds')
            db.update_row('belgindo', 'karyawan', uid, {'status': 'face_ready', 'faceEmbedding': json.dumps(emb),
                'masterPhoto': f, 'faceConsentAt': nu, 'faceConsentVersion': str(d.get('consentVersion', ''))[:20],
                'faceRegisteredAt': nu, 'spoofScoreAtRegister': str(d.get('spoofScore', ''))[:20]})
            return res.json({'status': 'face_ready'})
        if d.get('aksi') in ('absen', 'hariIni', 'riwayat'):
            r = row.get('data', row) if row else None
            if d['aksi'] == 'hariIni':
                tgl = (datetime.now(timezone.utc) + timedelta(hours=7)).strftime('%Y-%m-%d')
                rs = db.list_rows('belgindo', 'absensi', [Query.equal('uid', [uid]), Query.equal('tanggal', [tgl]), Query.limit(4)]).to_dict()
                return res.json({'doc': hari_doc([x.get('data', x) for x in rs.get('rows', [])]) or None})
            if d['aksi'] == 'riwayat':
                rs = db.list_rows('belgindo', 'absensi', [Query.equal('uid', [uid]), Query.order_desc('$createdAt'), Query.limit(100)]).to_dict()
                per = {}
                for x in rs.get('rows', []):
                    x = x.get('data', x); per.setdefault(x['tanggal'], []).append(x)
                return res.json({'riwayat': [hari_doc(per[k]) for k in sorted(per, reverse=True)[:31]]})
            if not r or r.get('status') != 'active' or not r.get('position'):
                return res.json({'error': 'Akun karyawan belum aktif.'}, 403)
            tipe = d.get('type')
            if tipe not in ('checkIn', 'checkOut'):
                raise ValueError('Jenis absensi tidak valid.')
            jenis = 'masuk' if tipe == 'checkIn' else 'pulang'
            dev = d.get('deviceId')
            if not isinstance(dev, str) or not dev or len(dev) > 256 or (r.get('deviceId') and dev != r['deviceId']):
                return res.json({'error': 'Perangkat tidak sesuai dengan perangkat yang terdaftar. Hubungi HR.'}, 403)
            ang = [d.get(k) for k in ('lat', 'lng', 'accuracy', 'faceScore', 'spoofScore', 'startSimilarity', 'locationAgeMs', 'locationTimeMillis')]
            if not all(fin(x) for x in ang):
                raise ValueError('Data lokasi atau verifikasi wajah tidak valid.')
            lat, lng, akurasi, wajah, spoof, mulai_sim, umur, lokasi_ms = ang
            if not (-90 <= lat <= 90 and -180 <= lng <= 180 and akurasi > 0 and -1 <= wajah <= 1 and spoof >= 0 and -1 <= mulai_sim <= 1):
                raise ValueError('Koordinat, akurasi GPS, atau skor wajah tidak valid.')
            now = datetime.now(timezone.utc)
            if umur < 0 or umur > 120000 or abs(now.timestamp() * 1000 - lokasi_ms) > 180000:
                raise ValueError('Data lokasi sudah kedaluwarsa. Ambil lokasi kembali.')
            k = kantor(db)
            if akurasi > k['akurasi']:
                raise ValueError('Akurasi GPS rendah (%d m). Coba lagi di area terbuka.' % round(akurasi))
            jrk = jarak(lat, lng, k['lat'], k['lng'])
            if tipe == 'checkIn' and jrk > k['radius']:
                return res.json({'error': 'Lokasi berada %d m dari kantor, di luar radius %d m.' % (round(jrk), k['radius'])}, 403)
            if mulai_sim < 0.5:
                return res.json({'error': 'Verifikasi wajah tidak konsisten. Silakan ulangi.'}, 403)
            if spoof > KANTOR['spoof']:
                return res.json({'error': 'Gambar wajah terdeteksi tidak asli. Gunakan wajah langsung.'}, 403)
            if wajah < KANTOR['wajah']:
                return res.json({'error': 'Wajah tidak cocok dengan data terdaftar.'}, 403)
            if not isinstance(d.get('requestId'), str) or not UUID_RE.fullmatch(d['requestId']):
                raise ValueError('Identitas permintaan absensi tidak valid.')
            lokal = now + timedelta(hours=7)
            tgl, mnt = lokal.strftime('%Y-%m-%d'), lokal.hour * 60 + lokal.minute
            rid = lambda j: hashlib.sha1(f'{uid}|{tgl}|{j}'.encode()).hexdigest()[:32]
            jd = jadwal(r, lokal.date())
            masuk_row, ada = baris(db, rid('masuk')), baris(db, rid(jenis))
            if tipe == 'checkOut' and not masuk_row:
                return res.json({'error': 'Anda belum absen masuk hari ini.'}, 409)
            if ada:
                if lj(ada.get('info'), {}).get('requestId') == d['requestId']:
                    return res.json({'ok': True, 'replay': True, 'lateLevel': lj(ada.get('info'), {}).get('lateLevel', 'normal'),
                                     'timestampMillis': int(datetime.fromisoformat(ada['waktu']).timestamp() * 1000)})
                return res.json({'error': 'Anda sudah absen %s hari ini.' % jenis}, 409)
            if tipe == 'checkOut':
                m = lj(masuk_row.get('info'), {})
                if m.get('scheduleStart') and m.get('scheduleEnd'):
                    jd = {'label': m.get('scheduleLabel'), 'startTime': m['scheduleStart'], 'endTime': m['scheduleEnd'], 'workDay': True}
                akhir = menit(jd['endTime'])
                if akhir is None:
                    raise ValueError('Jadwal pulang karyawan belum valid. Hubungi HR.')
                if mnt < akhir:
                    return res.json({'error': 'Absen pulang sebelum pukul %s memerlukan persetujuan Izin Pulang Lebih Cepat.' % jd['endTime']}, 403)
                try:
                    lb = db.get_row('belgindo', 'lembur', f'{uid}_{tgl}'.replace('-', '')[:36]).to_dict()
                    lb = lb.get('data', lb)
                    sl = menit(lb.get('endTime'))
                    if lb.get('status') in ('approved', 'hr_pending', 'hr_confirmed') and sl is not None and mnt < sl - 5:
                        return res.json({'error': 'Absen pulang lembur baru aktif 5 menit sebelum pukul %s.' % lb['endTime']}, 403)
                except AppwriteException as e:
                    if e.code != 404: raise
            lvl = 'normal'
            if tipe == 'checkIn':
                if not jd['workDay']:
                    raise ValueError('Hari ini merupakan hari libur. Absensi masuk tidak tersedia.')
                ms = menit(jd['startTime'])
                if ms is None:
                    raise ValueError('Jadwal masuk karyawan belum valid. Hubungi HR.')
                lvl = tingkat(mnt, ms)
            foto = base64.b64decode(d.get('photoBase64', ''), validate=True)
            if not foto.startswith(b'\xff\xd8\xff') or len(foto) > 2 * 1024 * 1024:
                raise ValueError('Foto absensi harus JPEG maksimal 2 MB.')
            fid_ = 'f' + rid(jenis)[:31]
            st, baru = Storage(c), True
            try:
                st.create_file('berkas', fid_, InputFile.from_bytes(foto, 'absen.jpg'))
            except AppwriteException as e:
                if e.code != 409: raise
                baru = False
            info = {'requestId': d['requestId'], 'lat': lat, 'lng': lng, 'accuracy': akurasi, 'distanceM': round(jrk, 2),
                    'faceScore': wajah, 'spoofScore': spoof, 'startSimilarity': mulai_sim, 'deviceId': dev,
                    'scheduleStart': jd['startTime'], 'scheduleEnd': jd['endTime'], 'scheduleLabel': jd['label'], 'lateLevel': lvl}
            try:
                db.create_row('belgindo', 'absensi', rid(jenis), {'uid': uid, 'name': r.get('name', ''), 'tanggal': tgl,
                              'jenis': jenis, 'waktu': now.isoformat(timespec='milliseconds'), 'foto': fid_, 'info': json.dumps(info)})
            except AppwriteException as e:
                if baru: st.delete_file('berkas', fid_)
                if e.code != 409: raise
                return res.json({'error': 'Anda sudah absen %s hari ini.' % jenis}, 409)
            if not r.get('deviceId'):
                db.update_row('belgindo', 'karyawan', uid, {'deviceId': dev})
            return res.json({'ok': True, 'timestampMillis': int(now.timestamp() * 1000), 'distanceM': round(jrk, 2), 'lateLevel': lvl})
        if d.get('aksi') != 'daftar':
            return res.json({'error': 'Aksi tidak dikenal'}, 400)
        if row:
            return res.json({'error': 'Akun sudah terdaftar'}, 409)
        data = {}
        for k, maks in WAJIB.items():
            v = str(d.get(k, '')).strip()
            if not v or len(v) > maks:
                raise ValueError('Isian tidak valid: ' + k)
            data[k] = v
        if not re.fullmatch(r'[0-9]{16}', data['nik']):
            raise ValueError('NIK harus 16 digit')
        if d.get('registrationConsent') is not True:
            raise ValueError('Persetujuan data wajib')
        edu, kerja = d.get('education'), d.get('workHistory', [])
        if not isinstance(edu, dict) or not isinstance(kerja, list) or len(kerja) > 3:
            raise ValueError('Pendidikan/riwayat kerja tidak valid')
        ktp = base64.b64decode(d.get('ktpBase64', ''), validate=True)
        if not ktp.startswith(b'\xff\xd8') or len(ktp) > 2*1024*1024:
            raise ValueError('Foto KTP harus JPEG maksimal 2 MB')
        data.update(email=Users(c).get(uid).email, education=json.dumps(edu),
                    workHistory=json.dumps(kerja), status='pending', position='', deviceId=str(d.get('deviceId', ''))[:80],
                    nikConfirmedMismatch=bool(d.get('nikConfirmedMismatch')),
                    registrationConsentAt=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                    ktpPhoto='ktp_' + uid[:32])
        st = Storage(c)
        baru = True
        try:
            st.create_file('berkas', data['ktpPhoto'], InputFile.from_bytes(ktp, 'ktp.jpg'))
        except AppwriteException as e:
            if e.code != 409: raise
            baru = False
        try:
            db.create_row('belgindo', 'karyawan', uid, data)
        except AppwriteException as e:
            if e.code != 409: raise
            if baru: st.delete_file('berkas', data['ktpPhoto'])
            return res.json({'error': 'Akun atau NIK sudah terdaftar'}, 409)
        return res.json({'status': 'pending'})
    except ValueError as e:
        return res.json({'error': str(e)}, 400)
    except Exception as e:
        context.error(str(e))
        return res.json({'error': 'Kesalahan server: ' + str(e)[:200]}, 500)
