"""Membuat tabel absensi. Aman diulang. Butuh apikey.txt di folder ini."""
import os, time, requests
D = os.path.dirname(os.path.abspath(__file__))
H = {'X-Appwrite-Project': '6b28d1ee00115d5b8027', 'Content-Type': 'application/json',
     'X-Appwrite-Key': open(os.path.join(D, 'apikey.txt'), encoding='utf-8-sig').read().strip()}
B = 'https://sgp.cloud.appwrite.io/v1/tablesdb/belgindo/tables'
def ok(r): return r.status_code if r.status_code in (201, 202, 409) else r.text
print('tabel', ok(requests.post(B, headers=H, json={'tableId': 'absensi', 'name': 'absensi', 'permissions': [], 'rowSecurity': False})))
for key, size in [('uid', 36), ('name', 120), ('tanggal', 10), ('jenis', 10), ('waktu', 40), ('foto', 40)]:
    print(key, ok(requests.post(B + '/absensi/columns/string', headers=H, json={'key': key, 'size': size, 'required': True})))
print('info', requests.post(B + '/absensi/columns/text', headers=H, json={'key': 'info', 'required': False}).status_code)
for _ in range(30):
    cols = requests.get(B + '/absensi/columns', headers=H).json().get('columns', [])
    if cols and all(c.get('status') == 'available' for c in cols): break
    time.sleep(2)
print('indeks', ok(requests.post(B + '/absensi/indexes', headers=H, json={'key': 'uid_idx', 'type': 'key', 'columns': ['uid']})))
