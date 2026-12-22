import secrets
from flask import request, session, jsonify, current_app

# Dùng giờ SQL Server. Chờ duyệt không thay đổi TrangThai của LichHen.
ELIGIBLE = """(lh.TrangThai IS NULL OR lh.TrangThai IN (N'Chờ xác nhận',N'Đã xác nhận'))
AND (lh.NgayKham > CAST(GETDATE() AS date) OR
(lh.NgayKham = CAST(GETDATE() AS date) AND TRY_CONVERT(time,lh.GioKham) > CAST(GETDATE() AS time)))
AND NOT EXISTS (SELECT 1 FROM dbo.TiepNhanLichHen t WHERE t.LichHenId=lh.Id)"""

def lock_booking(cur, appointment_id):
    cur.execute("SELECT lh.TaiKhoanDatLichId, CASE WHEN " + ELIGIBLE + " THEN 1 ELSE 0 END FROM dbo.LichHen lh WITH (UPDLOCK,HOLDLOCK) WHERE lh.Id=?", (appointment_id,))
    return cur.fetchone()

def token(key):
    if not session.get(key):
        session[key] = secrets.token_urlsafe(32)
    return session[key]

def valid_token(key, provided):
    expected = session.get(key, '')
    return bool(expected and provided and secrets.compare_digest(expected, provided))

def fail(message, status=409):
    return jsonify(success=False,message=message),status
