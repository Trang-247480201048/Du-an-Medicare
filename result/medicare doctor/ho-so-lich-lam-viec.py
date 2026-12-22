import os
from datetime import date, timedelta
from functools import wraps
import pyodbc
from dotenv import load_dotenv
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

load_dotenv()
app = Flask(__name__)
app.secret_key = os.environ.get('MEDICARE_DOCTOR_SECRET_KEY')
if not app.secret_key:
    raise RuntimeError('Cần đặt MEDICARE_DOCTOR_SECRET_KEY trong file .env')
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_NAME='medicare_doctor_session')

SQL_SERVER = os.getenv('SQL_SERVER', r'LAPTOP-6A5KNTQH\SQLEXPRESS')
SQL_DATABASE = os.getenv('SQL_DATABASE', 'MediCare')
SQL_DRIVER = os.getenv('SQL_DRIVER', 'ODBC Driver 18 for SQL Server')

def get_db_connection():
    return pyodbc.connect(
        f'DRIVER={{{SQL_DRIVER}}};SERVER={SQL_SERVER};DATABASE={SQL_DATABASE};'
        'Trusted_Connection=yes;TrustServerCertificate=yes;'
    )

def doctor_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get('doctor_id'):
            if request.path.startswith('/api/'):
                return jsonify({'success': False, 'message': 'Phiên đăng nhập bác sĩ đã hết hạn. Vui lòng đăng nhập lại.'}), 401
            return redirect(url_for('doctor_login'))
        return fn(*args, **kwargs)
    return wrapped

@app.route('/')
def home():
    return redirect(url_for('doctor_dashboard' if session.get('doctor_id') else 'doctor_login'))

@app.route('/doctor/login', methods=['GET', 'POST'])
def doctor_login():
    if session.get('doctor_id'):
        return redirect(url_for('doctor_dashboard'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        try:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                
                cursor.execute('''
                    SELECT tk.BacSiId, tk.MatKhauHash, bs.HoTen, ck.TenChuyenKhoa
                    FROM dbo.TaiKhoanBacSi AS tk
                    JOIN dbo.BacSi AS bs ON bs.Id = tk.BacSiId
                    JOIN dbo.HoSoBacSi AS hs ON hs.BacSiId = bs.Id
                    JOIN dbo.ChuyenKhoa AS ck ON ck.Id = bs.ChuyenKhoaId
                    WHERE LOWER(LTRIM(RTRIM(hs.Email))) = LOWER(?) AND tk.KichHoat = 1
                ''', username)
                row = cursor.fetchone()
            if row and check_password_hash(row.MatKhauHash, password):
                session.clear()
                session['doctor_id'] = int(row.BacSiId)
                session['doctor_name'] = row.HoTen
                session['doctor_specialty'] = row.TenChuyenKhoa
                return redirect(url_for('doctor_dashboard'))
            flash('Tên đăng nhập hoặc mật khẩu không đúng.', 'error')
        except pyodbc.Error:
            app.logger.exception('Không thể đăng nhập bác sĩ')
            flash('Không thể kết nối cơ sở dữ liệu. Kiểm tra SQL Server và bảng tài khoản.', 'error')
    return render_template('doctor-login.html')

@app.post('/doctor/logout')
@doctor_required
def doctor_logout():
    session.clear()
    return redirect(url_for('doctor_login'))

@app.get('/doctor/dashboard')
@doctor_required
def doctor_dashboard():
    # Đặt HTML Tổng quan bác sĩ hiện tại vào templates/doctor-dashboard.html.
    return render_template('doctor-dashboard.html',
                           doctor_name=session['doctor_name'],
                           doctor_specialty=session['doctor_specialty'],
                           doctor_id=session['doctor_id'])

@app.get('/api/doctor/me')
@doctor_required
def doctor_me():
    return jsonify({'id': session['doctor_id'], 'name': session['doctor_name'],
                    'specialty': session['doctor_specialty']})

@app.get('/api/doctor/appointments')
@doctor_required
def doctor_appointments():
    day = request.args.get('date', date.today().isoformat())
    try:
        day = date.fromisoformat(day)
    except ValueError:
        return jsonify({'success': False, 'message': 'Ngày không hợp lệ'}), 400
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT Id, BenhNhanId, HoTen, SoDienThoai, NgayKham, GioKham, LyDo, TrangThai
                FROM dbo.LichHen
                WHERE BacSiId = ? AND NgayKham = ?
                  AND TrangThai IN (N'Đã xác nhận', N'Đang khám', N'Hoàn tất')
                ORDER BY GioKham, Id
            ''', session['doctor_id'], day)
            status_map = {'Đã xác nhận': 'confirmed', 'Đang khám': 'in_progress', 'Hoàn tất': 'completed'}
            result = []
            for row in cursor.fetchall():
                time_text = str(row.GioKham)[:5] if row.GioKham else '00:00'
                result.append({
                    'id': row.Id,
                    'time': time_text,
                    'endTime': '',
                    'status': status_map.get(row.TrangThai, 'confirmed'),
                    'room': 'Chưa phân phòng',
                    'reason': row.LyDo or '',
                    'history': '',
                    'recordDone': True,
                    'patient': {
                        'id': row.BenhNhanId,
                        'code': f'BN-{row.BenhNhanId:06d}' if row.BenhNhanId else 'Chưa liên kết',
                        'name': row.HoTen or 'Chưa có tên',
                        'gender': '', 'age': ''
                    }
                })
        return jsonify(result)
    except pyodbc.Error:
        app.logger.exception('Lỗi lấy lịch bác sĩ')
        return jsonify({'success': False, 'message': 'Không đọc được lịch khám'}), 500

@app.get('/api/doctor/upcoming')
@doctor_required
def doctor_upcoming():
    # Ngày mai đến hết 7 ngày tiếp theo, chỉ lịch đã xác nhận của bác sĩ đăng nhập.
    start = date.today() + timedelta(days=1)
    end = date.today() + timedelta(days=7)
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT Id, HoTen, NgayKham, GioKham, LyDo, TrangThai
                FROM dbo.LichHen
                WHERE BacSiId = ? AND NgayKham >= ? AND NgayKham <= ?
                  AND TrangThai IN (N'Đã xác nhận', N'Đang khám')
                ORDER BY NgayKham, GioKham, Id
            ''', session['doctor_id'], start, end)
            appointments = [{
                'id': r.Id,
                'date': r.NgayKham.isoformat(),
                'time': str(r.GioKham)[:5] if r.GioKham else '',
                'patient': r.HoTen or 'Chưa có tên',
                'reason': r.LyDo or '',
                'status': r.TrangThai
            } for r in cursor.fetchall()]
        return jsonify(appointments)
    except pyodbc.Error:
        app.logger.exception('Lỗi lấy lịch khám sắp tới')
        return jsonify({'success': False, 'message': 'Không đọc được lịch khám sắp tới'}), 500

@app.get('/api/doctor/completed')
@doctor_required
def doctor_completed():
    # Lịch đã hoàn tất của bác sĩ ở mọi ngày, không bị giới hạn trong hôm nay.
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT Id, HoTen, NgayKham, GioKham, LyDo
                FROM dbo.LichHen
                WHERE BacSiId = ? AND TrangThai = N'Hoàn tất'
                ORDER BY NgayKham DESC, GioKham DESC, Id DESC
            ''', session['doctor_id'])
            rows = [{
                'id': r.Id, 'date': r.NgayKham.isoformat() if r.NgayKham else '',
                'time': str(r.GioKham)[:5] if r.GioKham else '',
                'patient': r.HoTen or 'Chưa có tên', 'reason': r.LyDo or ''
            } for r in cursor.fetchall()]
        return jsonify(rows)
    except pyodbc.Error:
        app.logger.exception('Lỗi lấy lịch đã khám')
        return jsonify({'success': False, 'message': 'Không đọc được lịch đã khám'}), 500

@app.get('/api/doctor/patients')
@doctor_required
def doctor_patients():
    """All assigned appointments, with real patient identity and medical notes."""
    try:
        with get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute('''
                SELECT lh.Id, lh.BenhNhanId, lh.HoTen, lh.SoDienThoai,
                       lh.NgayKham, lh.GioKham, lh.LyDo, lh.TrangThai,
                       tk.HoTen AS TenTaiKhoan, tk.NgaySinh,
                       hs.ChanDoan, hs.DonThuoc, hs.GhiChu, hs.NgayCapNhat
                FROM dbo.LichHen AS lh
                LEFT JOIN dbo.TaiKhoanNguoiDung AS tk ON tk.Id = lh.BenhNhanId
                LEFT JOIN dbo.HoSoKhamBenh AS hs ON hs.LichHenId = lh.Id
                WHERE lh.BacSiId = ?
                ORDER BY lh.NgayKham DESC, lh.GioKham DESC, lh.Id DESC
            ''', session['doctor_id'])
            items = []
            for r in cur.fetchall():
                items.append({
                    'id': r.Id, 'patientId': r.BenhNhanId,
                    'patientCode': f'BN-{r.BenhNhanId:06d}' if r.BenhNhanId else None,
                    'name': r.TenTaiKhoan or r.HoTen or 'Chưa có tên',
                    'phone': r.SoDienThoai or '',
                    'birthday': r.NgaySinh.isoformat() if r.NgaySinh else None,
                    'date': r.NgayKham.isoformat() if r.NgayKham else '',
                    'time': str(r.GioKham)[:5] if r.GioKham else '',
                    'reason': r.LyDo or '', 'status': r.TrangThai or '',
                    'diagnosis': r.ChanDoan or '',
                    'prescription': r.DonThuoc or '',
                    'note': r.GhiChu or '',
                    'updatedAt': r.NgayCapNhat.isoformat() if r.NgayCapNhat else None
                })
        return jsonify(items)
    except pyodbc.Error:
        app.logger.exception('Lỗi lấy danh sách bệnh nhân bác sĩ')
        return jsonify({'success': False, 'message': 'Không tải được danh sách bệnh nhân'}), 500

@app.get('/api/doctor/patients/<int:patient_id>/records')
@doctor_required
def doctor_patient_records(patient_id):
    # patient_id trong giao diện hiện tại chính là LichHen.Id, KHÔNG phải mã bệnh nhân.
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT lh.Id, lh.NgayKham, hs.ChanDoan, hs.DonThuoc,
                       hs.GhiChu, hs.NgayCapNhat
                FROM dbo.LichHen AS lh
                LEFT JOIN dbo.HoSoKhamBenh AS hs ON hs.LichHenId = lh.Id
                WHERE lh.Id = ? AND lh.BacSiId = ?
            ''', patient_id, session['doctor_id'])
            row = cursor.fetchone()
            if row is None:
                return jsonify({'success': False, 'message': 'Không tìm thấy lịch khám thuộc bác sĩ này'}), 404
            if row.NgayCapNhat is None:
                return jsonify([])
            return jsonify([{
                'appointmentId': int(row.Id),
                'date': row.NgayKham.strftime('%d/%m/%Y') if row.NgayKham else '',
                'diagnosis': row.ChanDoan or '',
                'prescription': row.DonThuoc or '',
                'note': row.GhiChu or '',
                'updatedAt': row.NgayCapNhat.isoformat() if row.NgayCapNhat else ''
            }])
    except pyodbc.Error:
        app.logger.exception('Lỗi đọc hồ sơ khám')
        return jsonify({'success': False, 'message': 'Không đọc được hồ sơ khám'}), 500


@app.post('/api/doctor/appointments/<int:appointment_id>/start')
@app.post('/api/doctor/appointments/<int:appointment_id>/complete')
@doctor_required
def doctor_change_status(appointment_id):
    complete = request.path.endswith('/complete')
    old_status = 'Đang khám' if complete else 'Đã xác nhận'
    new_status = 'Hoàn tất' if complete else 'Đang khám'
    payload = request.get_json(silent=True) or {}
    if complete:
        diagnosis = str(payload.get('diagnosis') or '').strip()
        prescription = str(payload.get('prescription') or '').strip()
        note = str(payload.get('note') or '').strip()
        if not diagnosis:
            return jsonify({'success': False, 'message': 'Vui lòng nhập chẩn đoán trước khi hoàn thành'}), 400

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE dbo.LichHen SET TrangThai = ?
            WHERE Id = ? AND BacSiId = ? AND TrangThai = ?
        ''', new_status, appointment_id, session['doctor_id'], old_status)
        if cursor.rowcount <= 0:
            conn.rollback()
            return jsonify({'success': False, 'message': 'Lịch không thuộc bác sĩ hoặc trạng thái không phù hợp'}), 409

        if complete:
            # Một lịch hẹn chỉ có một hồ sơ. UPDATE trước, INSERT nếu chưa tồn tại.
            cursor.execute('''
                UPDATE dbo.HoSoKhamBenh
                SET ChanDoan = ?, DonThuoc = ?, GhiChu = ?, NgayCapNhat = SYSDATETIME()
                WHERE LichHenId = ?
            ''', diagnosis, prescription, note, appointment_id)
            if cursor.rowcount == 0:
                cursor.execute('''
                    INSERT INTO dbo.HoSoKhamBenh
                        (LichHenId, ChanDoan, DonThuoc, GhiChu)
                    VALUES (?, ?, ?, ?)
                ''', appointment_id, diagnosis, prescription, note)

        # Cập nhật trạng thái và hồ sơ trong CÙNG một giao dịch.
        conn.commit()
        return jsonify({'success': True, 'status': new_status})
    except pyodbc.Error:
        if conn:
            conn.rollback()
        app.logger.exception('Lỗi lưu kết quả khám / cập nhật trạng thái')
        return jsonify({'success': False, 'message': 'Không lưu được kết quả khám; trạng thái lịch hẹn chưa thay đổi'}), 500
    finally:
        if conn:
            conn.close()


# ==== Khung giờ làm việc do Admin cấp, bác sĩ chỉ khóa từng ô 30 phút ====
from datetime import datetime, time

def _slot_minutes(value):
    return value.hour * 60 + value.minute

@app.get('/api/doctor/schedule')
@doctor_required
def doctor_schedule():
    raw = request.args.get('date', '')
    try:
        day = date.fromisoformat(raw)
    except ValueError:
        return jsonify({'message':'Ngày không hợp lệ'}), 400
    doctor = session['doctor_id']
    try:
        with get_db_connection() as conn:
            c = conn.cursor()
            c.execute('''SELECT GioBatDau,GioKetThuc FROM dbo.LichLamViec
                         WHERE BacSiId=? AND NgayLamViec=? AND TrangThai=1
                         ORDER BY GioBatDau''', doctor, day)
            shifts=c.fetchall()
            c.execute('''SELECT GioBatDau FROM dbo.BacSiKhungGioBan
                         WHERE BacSiId=? AND NgayKham=?''', doctor, day)
            blocked={str(r[0])[:5] for r in c.fetchall()}
            c.execute('''SELECT GioKham FROM dbo.LichHen WHERE BacSiId=? AND NgayKham=?
                         AND (TrangThai IS NULL OR TrangThai <> N'Đã hủy')''',doctor,day)
            booked={str(r[0])[:5] for r in c.fetchall()}
        slots={}
        for start,end in shifts:
            for minute in range(_slot_minutes(start),_slot_minutes(end)-29,30):
                s=f'{minute//60:02d}:{minute%60:02d}'
                e=minute+30
                slots[s]={'start':s,'end':f'{e//60:02d}:{e%60:02d}',
                         'blocked':s in blocked,'booked':s in booked,
                         'past':datetime.combine(day,time(minute//60,minute%60)) <= datetime.now()}
        return jsonify(list(slots.values()))
    except pyodbc.Error:
        app.logger.exception('Không tải được lịch làm việc')
        return jsonify({'message':'Không tải được lịch làm việc; kiểm tra bảng BacSiKhungGioBan'}),500

@app.post('/api/doctor/schedule/block')
@doctor_required
def doctor_schedule_block():
    obj=request.get_json(silent=True) or {}
    try:
        day=date.fromisoformat(str(obj.get('date','')))
        tm=time.fromisoformat(str(obj.get('time','')))
    except ValueError:
        return jsonify({'message':'Ngày hoặc giờ không hợp lệ'}),400
    if tm.second or tm.minute not in (0,30):
        return jsonify({'message':'Chỉ hỗ trợ khung giờ 30 phút'}),400
    if type(obj.get('blocked')) is not bool:
        return jsonify({'message':'blocked phải là true hoặc false'}),400
    if datetime.combine(day,tm) <= datetime.now():
        return jsonify({'message':'Không thay đổi được khung giờ đã qua'}),409
    doctor=session['doctor_id']
    start=tm.strftime('%H:%M')
    conn=None
    try:
        conn=get_db_connection()
        c=conn.cursor()
        c.execute('SET TRANSACTION ISOLATION LEVEL SERIALIZABLE')
        c.execute('''SELECT COUNT(*) FROM dbo.LichLamViec WITH (UPDLOCK,HOLDLOCK)
            WHERE BacSiId=? AND NgayLamViec=? AND TrangThai=1
            AND CAST(GioBatDau AS time)<=CAST(? AS time)
            AND CAST(GioKetThuc AS time)>=DATEADD(MINUTE,30,CAST(? AS time))''',doctor,day,start,start)
        if not c.fetchone()[0]:
            conn.rollback()
            return jsonify({'message':'Khung giờ không thuộc ca hoạt động do Admin thiết lập'}),409
        c.execute('''SELECT COUNT(*) FROM dbo.LichHen WITH (UPDLOCK,HOLDLOCK)
            WHERE BacSiId=? AND NgayKham=? AND CAST(GioKham AS time)=CAST(? AS time)
              AND (TrangThai IS NULL OR TrangThai<>N'Đã hủy')''',doctor,day,start)
        if c.fetchone()[0]:
            conn.rollback()
            return jsonify({'message':'Khung giờ đã có bệnh nhân đặt. Vui lòng xử lý lịch hẹn trước.'}),409
        if obj['blocked']:
            c.execute('''IF NOT EXISTS (SELECT 1 FROM dbo.BacSiKhungGioBan WITH (UPDLOCK,HOLDLOCK)
                            WHERE BacSiId=? AND NgayKham=? AND GioBatDau=CAST(? AS time))
                INSERT dbo.BacSiKhungGioBan (BacSiId,NgayKham,GioBatDau)
                VALUES (?, ?, CAST(? AS time))''',doctor,day,start,doctor,day,start)
        else:
            c.execute('''DELETE dbo.BacSiKhungGioBan
                         WHERE BacSiId=? AND NgayKham=? AND GioBatDau=CAST(? AS time)''',doctor,day,start)
        conn.commit()
        return jsonify({'success':True,'blocked':obj['blocked']})
    except pyodbc.Error:
        if conn: conn.rollback()
        app.logger.exception('Không thể khóa khung giờ')
        return jsonify({'message':'Không lưu được trạng thái khung giờ'}),500
    finally:
        if conn: conn.close()

if __name__ == '__main__':
    app.run(port=5002, debug=True)
