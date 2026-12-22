
import os
from urllib.parse import urlsplit
from datetime import date, timedelta
from functools import wraps
from decimal import Decimal, InvalidOperation

import pyodbc
from dotenv import load_dotenv
from flask import (
    Flask, flash, jsonify, redirect,
    render_template, request, session, url_for
)
from werkzeug.security import check_password_hash

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get('MEDICARE_DOCTOR_SECRET_KEY')

if not app.secret_key:
    raise RuntimeError(
        'Cần đặt MEDICARE_DOCTOR_SECRET_KEY trong file .env'
    )

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_NAME='medicare_doctor_session'
)
TRUSTED_ORIGINS = {
    "http://127.0.0.1:5002",
    "http://localhost:5002",
    "http://127.0.0.1:8080",
    "http://localhost:8080",
}


@app.before_request
def protect_csrf():
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return

    origin = request.headers.get("Origin")

    if not origin:
        try:
            parsed = urlsplit(request.headers.get("Referer", ""))
            origin = f"{parsed.scheme}://{parsed.netloc}"
        except ValueError:
            origin = ""

    if origin not in TRUSTED_ORIGINS:
        return jsonify({
            "success": False,
            "message": "Nguồn yêu cầu không hợp lệ (CSRF)."
        }), 403
SQL_SERVER = os.getenv(
    'SQL_SERVER',
    r'LAPTOP-6A5KNTQH\SQLEXPRESS'
)
SQL_DATABASE = os.getenv('SQL_DATABASE', 'MediCare')
SQL_DRIVER = os.getenv(
    'SQL_DRIVER',
    'ODBC Driver 18 for SQL Server'
)


def get_db_connection():
    return pyodbc.connect(
        f'DRIVER={{{SQL_DRIVER}}};'
        f'SERVER={SQL_SERVER};'
        f'DATABASE={SQL_DATABASE};'
        'Trusted_Connection=yes;'
        'TrustServerCertificate=yes;'
    )


def doctor_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get('doctor_id'):
            if request.path.startswith('/api/'):
                return jsonify({
                    'success': False,
                    'message': (
                        'Phiên đăng nhập bác sĩ đã hết hạn. '
                        'Vui lòng đăng nhập lại.'
                    )
                }), 401

            return redirect(url_for('doctor_login'))

        return fn(*args, **kwargs)

    return wrapped


@app.route('/')
def home():
    if session.get('doctor_id'):
        return redirect(url_for('doctor_dashboard'))
    return redirect(url_for('doctor_login'))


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
                    SELECT
                        tk.BacSiId,
                        tk.MatKhauHash,
                        bs.HoTen,
                        ck.TenChuyenKhoa
                    FROM dbo.TaiKhoanBacSi AS tk
                    JOIN dbo.BacSi AS bs
                        ON bs.Id = tk.BacSiId
                    JOIN dbo.HoSoBacSi AS hs
                        ON hs.BacSiId = bs.Id
                    JOIN dbo.ChuyenKhoa AS ck
                        ON ck.Id = bs.ChuyenKhoaId
                    WHERE
                        LOWER(LTRIM(RTRIM(hs.Email))) = LOWER(?)
                        AND tk.KichHoat = 1
                ''', username)

                row = cursor.fetchone()

            if row and check_password_hash(
                row.MatKhauHash, password
            ):
                session.clear()

                session['doctor_id'] = int(row.BacSiId)
                session['doctor_name'] = row.HoTen
                session['doctor_specialty'] = row.TenChuyenKhoa

                return redirect(url_for('doctor_dashboard'))

            flash(
                'Tên đăng nhập hoặc mật khẩu không đúng.',
                'error'
            )

        except pyodbc.Error:
            app.logger.exception(
                'Không thể đăng nhập bác sĩ'
            )
            flash(
                'Không thể kết nối cơ sở dữ liệu. '
                'Kiểm tra SQL Server và bảng tài khoản.',
                'error'
            )

    return render_template('doctor-login.html')


@app.post('/doctor/logout')
@doctor_required
def doctor_logout():
    session.clear()
    return redirect(url_for('doctor_login'))


@app.get('/doctor/dashboard')
@doctor_required
def doctor_dashboard():
    return render_template(
        'doctor-dashboard.html',
        doctor_name=session['doctor_name'],
        doctor_specialty=session['doctor_specialty'],
        doctor_id=session['doctor_id']
    )

@app.get('/doctor/records')
@doctor_required
def doctor_records_page():
    return render_template(
        'doctor-records.html',
        doctor_name=session['doctor_name'],
        doctor_specialty=session['doctor_specialty'],
        doctor_id=session['doctor_id']
    )


@app.get('/doctor/schedule')
@doctor_required
def doctor_schedule_page():
    return render_template(
        'doctor-schedule.html',
        doctor_name=session['doctor_name'],
        doctor_specialty=session['doctor_specialty'],
        doctor_id=session['doctor_id']
    )

@app.get('/api/doctor/me')
@doctor_required
def doctor_me():
    return jsonify({
        'id': session['doctor_id'],
        'name': session['doctor_name'],
        'specialty': session['doctor_specialty']
    })


# ==========================================================
# API 1: LỊCH KHÁM THEO NGÀY CỦA BÁC SĨ
# ==========================================================

@app.get('/api/doctor/appointments')
@doctor_required
def doctor_appointments():
    day = request.args.get(
        'date',
        date.today().isoformat()
    )

    try:
        day = date.fromisoformat(day)
    except ValueError:
        return jsonify({
            'success': False,
            'message': 'Ngày không hợp lệ'
        }), 400

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
    SELECT
        lh.Id,
        lh.BenhNhanId,
        lh.HoTen,
        lh.SoDienThoai,
        lh.NgayKham,
        lh.GioKham,
        lh.LyDo,
        lh.TrangThai,
        bs.PhongKham,
        CASE WHEN EXISTS (
        SELECT 1
        FROM dbo.TiepNhanLichHen AS tn
        WHERE tn.LichHenId = lh.Id
            AND tn.ThoiGianCheckIn IS NOT NULL
        ) THEN 1 ELSE 0 END AS DaCheckIn
    FROM dbo.LichHen AS lh
    LEFT JOIN dbo.BacSi AS bs
            ON bs.Id = lh.BacSiId
            WHERE
                lh.BacSiId = ?
                AND lh.NgayKham = ?
                AND lh.TrangThai IN (
                N'Đã xác nhận',
                N'Đang khám',
                N'Hoàn tất'
            )
                ORDER BY lh.GioKham, lh.Id
        ''', session['doctor_id'], day)

            status_map = {
                'Đã xác nhận': 'confirmed',
                'Đang khám': 'in_progress',
                'Hoàn tất': 'completed'
            }

            result = []

            for row in cursor.fetchall():
                time_text = (
                    str(row.GioKham)[:5]
                    if row.GioKham
                    else '00:00'
                )

                result.append({
                    'id': row.Id,
                    'time': time_text,
                    'endTime': '',
                    'status': (
                        'waiting'
                        if row.TrangThai == 'Đã xác nhận'
                        and bool(row.DaCheckIn)
                        else status_map.get(
                        row.TrangThai,
                        'confirmed'
                    )
                ),
                    'room': row.PhongKham or 'Chưa phân phòng',
                    'checkedIn': bool(row.DaCheckIn),
                    'reason': row.LyDo or '',
                    'history': '',
                    'recordDone': True,
                    'patient': {
                        'id': row.BenhNhanId,
                        'code': (
                            f'BN-{row.BenhNhanId:05d}'
                            if row.BenhNhanId
                            else 'Chưa liên kết'
                        ),
                        'name': row.HoTen or 'Chưa có tên',
                        'gender': '',
                        'age': ''
                    }
                })

        return jsonify(result)

    except pyodbc.Error:
        app.logger.exception(
            'Lỗi lấy lịch bác sĩ'
        )
        return jsonify({
            'success': False,
            'message': 'Không đọc được lịch khám'
        }), 500

# ==========================================================
# API: LỊCH LÀM VIỆC THEO TUẦN CỦA BÁC SĨ
# ==========================================================

@app.get('/api/doctor/schedule')
@doctor_required
def doctor_schedule():
    from datetime import timedelta

    day_text = request.args.get(
        'date',
        date.today().isoformat()
    )

    try:
        selected_day = date.fromisoformat(day_text)
    except ValueError:
        return jsonify({
            'success': False,
            'message': 'Ngày không hợp lệ'
        }), 400

    # Xác định thứ Hai và Chủ nhật của tuần
    week_start = selected_day - timedelta(
        days=selected_day.weekday()
    )

    week_end = week_start + timedelta(days=6)

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute('''
                SELECT
                    llv.Id,
                    llv.NgayLamViec,
                    llv.GioBatDau,
                    llv.GioKetThuc,
                    llv.SoLuongToiDa,
                    llv.GhiChu,
                    llv.TrangThai,

                    (
                        SELECT COUNT(*)
                        FROM dbo.LichHen lh
                        WHERE lh.BacSiId = llv.BacSiId
                            AND lh.NgayKham = llv.NgayLamViec
                            AND lh.GioKham >= llv.GioBatDau
                            AND lh.GioKham < llv.GioKetThuc
                            AND lh.TrangThai IN (
                                N'Chờ xác nhận',
                                N'Đã xác nhận',
                                N'Đang khám',
                                N'Hoàn tất'
                            )
                    ) AS SoLuotDaDat

                FROM dbo.LichLamViec llv

                WHERE llv.BacSiId = ?
                    AND llv.NgayLamViec BETWEEN ? AND ?

                ORDER BY
                    llv.NgayLamViec,
                    llv.GioBatDau

            ''', session['doctor_id'], week_start, week_end)

            result = []

            total_capacity = 0
            total_booked = 0
            total_available = 0
            active_shifts = 0

            for row in cursor.fetchall():

                capacity = int(row.SoLuongToiDa or 0)
                booked = int(row.SoLuotDaDat or 0)
                active = bool(row.TrangThai)

                available = (
                    max(0, capacity - booked)
                    if active
                    else 0
                )

                if active:
                    active_shifts += 1
                    total_capacity += capacity

                total_booked += booked
                total_available += available

                result.append({
                    'id': row.Id,

                    'date': row.NgayLamViec.isoformat(),

                    'startTime': str(row.GioBatDau)[:5],

                    'endTime': str(row.GioKetThuc)[:5],

                    'capacity': capacity,

                    'booked': booked,

                    'available': available,

                    'active': active,

                    'note': row.GhiChu or ''
                })

        return jsonify({
            'success': True,

            'weekStart': week_start.isoformat(),

            'weekEnd': week_end.isoformat(),

            'summary': {
                'totalShifts': len(result),
                'activeShifts': active_shifts,
                'totalCapacity': total_capacity,
                'totalBooked': total_booked,
                'totalAvailable': total_available
            },

            'shifts': result
        })

    except pyodbc.Error:
        app.logger.exception(
            'Lỗi lấy lịch làm việc bác sĩ'
        )

        return jsonify({
            'success': False,
            'message': 'Không đọc được lịch làm việc'
        }), 500


# ==========================================================
# API: BÁC SĨ CẬP NHẬT CA LÀM VIỆC
# ==========================================================

@app.patch('/api/doctor/schedule/<int:shift_id>')
@doctor_required
def doctor_update_shift(shift_id):

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify({
            'success': False,
            'message': 'Dữ liệu không hợp lệ'
        }), 400

    if not payload or set(payload) - {'active', 'capacity'}:
        return jsonify({
            'success': False,
            'message': 'Thao tác không hợp lệ'
        }), 400

    if 'active' in payload:
        if type(payload['active']) is not bool:
            return jsonify({
                'success': False,
                'message': 'Trạng thái ca không hợp lệ'
            }), 400

    if 'capacity' in payload:
        if (
            type(payload['capacity']) is not int
            or not 1 <= payload['capacity'] <= 8
        ):
            return jsonify({
                'success': False,
                'message': 'Sức chứa phải từ 1 đến 8'
            }), 400

    conn = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute('''
            SELECT
                Id,
                BacSiId,
                NgayLamViec,
                GioBatDau,
                GioKetThuc,
                SoLuongToiDa,
                TrangThai,
                CASE
                    WHEN NgayLamViec < CAST(GETDATE() AS DATE)
                    OR (
                        NgayLamViec = CAST(GETDATE() AS DATE)
                        AND GioBatDau <= CAST(GETDATE() AS TIME)
                    )
                    THEN 1 ELSE 0
                END AS DaBatDau
            FROM dbo.LichLamViec WITH (UPDLOCK, HOLDLOCK)
            WHERE Id = ?
                AND BacSiId = ?
        ''', shift_id, session['doctor_id'])

        shift = cursor.fetchone()

        if shift is None:
            conn.rollback()
            return jsonify({
                'success': False,
                'message': 'Không tìm thấy ca làm việc của bạn'
            }), 404

        if shift.DaBatDau:
            conn.rollback()
            return jsonify({
                'success': False,
                'message': 'Không thể sửa ca đã bắt đầu hoặc đã qua'
            }), 409

        # Đếm các lịch hẹn đang chiếm sức chứa
        cursor.execute('''
            SELECT COUNT(*)
            FROM dbo.LichHen WITH (UPDLOCK, HOLDLOCK)
            WHERE BacSiId = ?
                AND NgayKham = ?
                AND GioKham >= ?
                AND GioKham < ?
                AND TrangThai IN (
                    N'Chờ xác nhận',
                    N'Đã xác nhận',
                    N'Đang khám',
                    N'Hoàn tất'
                )
        ''',
            session['doctor_id'],
            shift.NgayLamViec,
            shift.GioBatDau,
            shift.GioKetThuc
        )

        booked = int(cursor.fetchone()[0])

        active = payload.get(
            'active',
            bool(shift.TrangThai)
        )

        capacity = payload.get(
            'capacity',
            int(shift.SoLuongToiDa)
        )

        if not active and booked > 0:
            conn.rollback()
            return jsonify({
                'success': False,
                'message': (
                    f'Ca đã có {booked} lượt đặt. '
                    'Không thể ngừng nhận lịch trực tiếp.'
                )
            }), 409

        if capacity < booked:
            conn.rollback()
            return jsonify({
                'success': False,
                'message': (
                    f'Sức chứa không được thấp hơn '
                    f'{booked} lượt đã đặt'
                )
            }), 409

        cursor.execute('''
            UPDATE dbo.LichLamViec
            SET
                TrangThai = ?,
                SoLuongToiDa = ?
            WHERE Id = ?
                AND BacSiId = ?
        ''',
            int(active),
            capacity,
            shift_id,
            session['doctor_id']
        )

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Cập nhật ca làm việc thành công',
            'shift': {
                'id': shift_id,
                'active': active,
                'capacity': capacity,
                'booked': booked,
                'available': (
                    max(0, capacity - booked)
                    if active else 0
                )
            }
        })

    except pyodbc.Error:
        if conn:
            conn.rollback()

        app.logger.exception(
            'Lỗi cập nhật ca làm việc bác sĩ'
        )

        return jsonify({
            'success': False,
            'message': 'Không thể cập nhật ca làm việc'
        }), 500

    finally:
        if conn:
            conn.close()


# ==========================================================
# API 2: LỊCH KHÁM SẮP TỚI
# ==========================================================

@app.get('/api/doctor/upcoming')
@doctor_required
def doctor_upcoming():
    start = date.today() + timedelta(days=1)
    end = date.today() + timedelta(days=7)

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute('''
                SELECT
                    lh.Id,
                    lh.HoTen,
                    lh.NgayKham,
                    lh.GioKham,
                    lh.LyDo,
                    lh.TrangThai,
                    bs.PhongKham
                FROM dbo.LichHen AS lh
                LEFT JOIN dbo.BacSi AS bs
                    ON bs.Id = lh.BacSiId
                WHERE
                    lh.BacSiId = ?
                    AND lh.NgayKham >= ?
                    AND lh.NgayKham <= ?
                    AND lh.TrangThai IN (
                        N'Đã xác nhận',
                        N'Đang khám'
                    )
                ORDER BY lh.NgayKham, lh.GioKham, lh.Id
            ''', session['doctor_id'], start, end)

            appointments = []

            for r in cursor.fetchall():
                appointments.append({
                    'id': r.Id,
                    'date': r.NgayKham.isoformat(),
                    'time': (
                        str(r.GioKham)[:5]
                        if r.GioKham
                        else ''
                    ),
                    'patient': r.HoTen or 'Chưa có tên',
                    'reason': r.LyDo or '',
                    'status': r.TrangThai,
                    'room': r.PhongKham or 'Chưa phân phòng'
                })

        return jsonify(appointments)

    except pyodbc.Error:
        app.logger.exception(
            'Lỗi lấy lịch khám sắp tới'
        )
        return jsonify({
            'success': False,
            'message': 'Không đọc được lịch khám sắp tới'
        }), 500


# ==========================================================
# API 3: LỊCH ĐÃ KHÁM
# ==========================================================

@app.get('/api/doctor/completed')
@doctor_required
def doctor_completed():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute('''
                SELECT
                    lh.Id,
                    lh.HoTen,
                    lh.NgayKham,
                    lh.GioKham,
                    lh.LyDo,
                    bs.PhongKham
                FROM dbo.LichHen AS lh
                LEFT JOIN dbo.BacSi AS bs
                    ON bs.Id = lh.BacSiId
                WHERE
                    lh.BacSiId = ?
                    AND lh.TrangThai = N'Hoàn tất'
                ORDER BY
                    lh.NgayKham DESC,
                    lh.GioKham DESC,
                    lh.Id DESC
            ''', session['doctor_id'])

            rows = []

            for r in cursor.fetchall():
                rows.append({
                    'id': r.Id,
                    'date': (
                        r.NgayKham.isoformat()
                        if r.NgayKham
                        else ''
                    ),
                    'time': (
                        str(r.GioKham)[:5]
                        if r.GioKham
                        else ''
                    ),
                    'patient': r.HoTen or 'Chưa có tên',
                    'reason': r.LyDo or '',
                    'room': r.PhongKham or 'Chưa phân phòng'
                })

        return jsonify(rows)

    except pyodbc.Error:
        app.logger.exception(
            'Lỗi lấy lịch đã khám'
        )
        return jsonify({
            'success': False,
            'message': 'Không đọc được lịch đã khám'
        }), 500


# ==========================================================
# API 4: DANH SÁCH BỆNH NHÂN CỦA BÁC SĨ
# ==========================================================

@app.get('/api/doctor/patients')
@doctor_required
def doctor_patients():
    """
    Lấy toàn bộ lịch hẹn được phân công cho bác sĩ.

    Có mã bệnh nhân thực tế từ BenhNhanId,
    chẩn đoán, đơn thuốc và ghi chú nếu đã khám.
    """

    try:
        with get_db_connection() as conn:
            cur = conn.cursor()

            cur.execute('''
                SELECT
                    lh.Id,
                    lh.BenhNhanId,
                    lh.HoTen,
                    lh.SoDienThoai,
                    lh.NgayKham,
                    lh.GioKham,
                    lh.LyDo,
                    lh.TrangThai,

                    bn.HoTen AS TenBenhNhan,
                    bn.NgaySinh,

                    hs.ChanDoan,
                    hs.DonThuoc,
                    hs.GhiChu,
                    hs.NgayCapNhat

                FROM dbo.LichHen AS lh

                LEFT JOIN dbo.BenhNhan AS bn
                    ON bn.Id = lh.BenhNhanId

                LEFT JOIN dbo.HoSoKhamBenh AS hs
                    ON hs.LichHenId = lh.Id

                WHERE lh.BacSiId = ?

                ORDER BY
                    lh.NgayKham DESC,
                    lh.GioKham DESC,
                    lh.Id DESC
            ''', session['doctor_id'])

            items = []

            for r in cur.fetchall():
                items.append({
                    'id': r.Id,
                    'patientId': r.BenhNhanId,
                    'patientCode': (
                        f'BN-{r.BenhNhanId:05d}'
                        if r.BenhNhanId
                        else None
                    ),
                   'name': (
                        r.TenBenhNhan
                        or r.HoTen
                        or 'Chưa có tên'
                    ),
                    'phone': r.SoDienThoai or '',
                    'birthday': (
                        r.NgaySinh.isoformat()
                        if r.NgaySinh
                        else None
                    ),
                    'date': (
                        r.NgayKham.isoformat()
                        if r.NgayKham
                        else ''
                    ),
                    'time': (
                        str(r.GioKham)[:5]
                        if r.GioKham
                        else ''
                    ),
                    'reason': r.LyDo or '',
                    'status': r.TrangThai or '',
                    'diagnosis': r.ChanDoan or '',
                    'prescription': r.DonThuoc or '',
                    'note': r.GhiChu or '',
                    'updatedAt': (
                        r.NgayCapNhat.isoformat()
                        if r.NgayCapNhat
                        else None
                    )
                })

        return jsonify(items)

    except pyodbc.Error:
        app.logger.exception(
            'Lỗi lấy danh sách bệnh nhân bác sĩ'
        )
        return jsonify({
            'success': False,
            'message': 'Không tải được danh sách bệnh nhân'
        }), 500


# ==========================================================
# API 5: HỒ SƠ KHÁM BỆNH
# ==========================================================

@app.get('/api/doctor/patients/<int:patient_id>/records')
@doctor_required
def doctor_patient_records(patient_id):
    """
    Lưu ý:
    Endpoint này hiện nhận mã lịch hẹn trong tham số
    patient_id để tương thích với giao diện hiện tại.
    """

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute('''
                SELECT
                    lh.Id,
                    lh.NgayKham,
                    hs.ChanDoan,
                    hs.DonThuoc,
                    hs.GhiChu,
                    hs.NgayCapNhat

                FROM dbo.LichHen AS lh

                LEFT JOIN dbo.HoSoKhamBenh AS hs
                    ON hs.LichHenId = lh.Id

                WHERE
                    lh.Id = ?
                    AND lh.BacSiId = ?
            ''', patient_id, session['doctor_id'])

            row = cursor.fetchone()

            if row is None:
                return jsonify({
                    'success': False,
                    'message': (
                        'Không tìm thấy lịch khám '
                        'thuộc bác sĩ này'
                    )
                }), 404

            if row.NgayCapNhat is None:
                return jsonify([])

            return jsonify([{
                'appointmentId': int(row.Id),
                'date': (
                    row.NgayKham.strftime('%d/%m/%Y')
                    if row.NgayKham
                    else ''
                ),
                'diagnosis': row.ChanDoan or '',
                'prescription': row.DonThuoc or '',
                'note': row.GhiChu or '',
                'updatedAt': (
                    row.NgayCapNhat.isoformat()
                    if row.NgayCapNhat
                    else ''
                )
            }])

    except pyodbc.Error:
        app.logger.exception(
            'Lỗi đọc hồ sơ khám'
        )
        return jsonify({
            'success': False,
            'message': 'Không đọc được hồ sơ khám'
        }), 500


# ==========================================================
# API 6: BẮT ĐẦU KHÁM VÀ HOÀN THÀNH KHÁM
# ==========================================================

@app.post('/api/doctor/appointments/<int:appointment_id>/start')
@app.post('/api/doctor/appointments/<int:appointment_id>/complete')
@doctor_required
def doctor_change_status(appointment_id):
    complete = request.path.endswith('/complete')

    old_status = (
        'Đang khám'
        if complete
        else 'Đã xác nhận'
    )

    new_status = (
        'Hoàn tất'
        if complete
        else 'Đang khám'
    )

    payload = request.get_json(silent=True) or {}

    if not isinstance(payload, dict):
        return jsonify(
            success=False,
            message='Dữ liệu không hợp lệ'
        ), 400

    if complete:
        diagnosis = str(
            payload.get('diagnosis') or ''
        ).strip()

        prescription = ''

        advice = str(
            payload.get('advice') or ''
        ).strip()

        items = payload.get('medicines')

        if not isinstance(items, list) or len(items) > 100:
            return jsonify(
                success=False,
                message='Danh sách thuốc không hợp lệ'
            ), 400

        note = str(
            payload.get('note') or ''
        ).strip()

        if not diagnosis:
            return jsonify({
                'success': False,
                'message': (
                    'Vui lòng nhập chẩn đoán '
                    'trước khi hoàn thành'
                )
            }), 400

    conn = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Kiểm tra quyền và cập nhật trạng thái lịch hẹn
        cursor.execute('''
            UPDATE dbo.LichHen
            SET TrangThai = ?
            WHERE
                Id = ?
                AND BacSiId = ?
                AND TrangThai = ?
                AND (
                    ? = 1
                    OR (
                        NgayKham = CAST(GETDATE() AS DATE)
                        AND EXISTS (
                            SELECT 1
                            FROM dbo.TiepNhanLichHen AS tn
                            WHERE tn.LichHenId = LichHen.Id
                            AND tn.ThoiGianCheckIn IS NOT NULL
                        )
                    )
                )
        ''',
            new_status,
            appointment_id,
            session['doctor_id'],
            old_status,
            1 if complete else 0
        )

        if cursor.rowcount <= 0:
            conn.rollback()

            return jsonify({
                'success': False,
                'message': (
                    'Không thể hoàn thành lịch khám.'
                    if complete else
                    'Chỉ được bắt đầu khám lịch hôm nay '
                    'đã được lễ tân check-in, thuộc bác sĩ '
                    'và đang ở trạng thái đã xác nhận.'
                )
            }), 409

        if complete:

            # =============================================
            # KIỂM TRA DANH SÁCH THUỐC
            # =============================================

            validated = []
            seen = set()

            for item in items:

                if not isinstance(item, dict):
                    raise ValueError(
                        'Thông tin thuốc không hợp lệ'
                    )

                try:
                    tid = item.get('id')

                    if (
                        type(tid) is not int
                        or not 0 < tid <= 2147483647
                        or tid in seen
                    ):
                        raise ValueError()

                    qty = Decimal(
                        str(item.get('quantity'))
                    )

                    if (
                        not qty.is_finite()
                        or not 0 < qty <= Decimal('99999999.99')
                        or qty != qty.quantize(Decimal('0.01'))
                    ):
                        raise ValueError()

                    raw_days = item.get('days')

                    days = (
                        None
                        if raw_days in (None, '')
                        else int(str(raw_days))
                    )

                    if (
                        days is not None
                        and not 0 < days <= 2147483647
                    ):
                        raise ValueError()

                except (
                    ValueError,
                    TypeError,
                    InvalidOperation,
                    OverflowError
                ):
                    raise ValueError(
                        'Mã thuốc, số lượng hoặc '
                        'số ngày dùng không hợp lệ'
                    )

                seen.add(tid)

                dosage = str(
                    item.get('dosage') or ''
                ).strip()

                usage = str(
                    item.get('usage') or ''
                ).strip()

                instruction = str(
                    item.get('instruction') or ''
                ).strip()

                if (
                    not dosage
                    or not usage
                    or len(dosage) > 255
                    or len(usage) > 255
                    or len(instruction) > 1000
                ):
                    raise ValueError(
                        'Cần nhập liều dùng, cách dùng '
                        'và đúng giới hạn ký tự'
                    )

                # Lấy thuốc và đơn giá trực tiếp từ SQL
                cursor.execute('''
                    SELECT
                        t.TenThuoc,
                        t.DonViTinh,
                        t.DonGia

                    FROM dbo.Thuoc t WITH (HOLDLOCK)

                    JOIN dbo.LichHen lh
                        ON lh.Id = ?

                    JOIN dbo.BacSi bs
                        ON bs.Id = lh.BacSiId

                    WHERE t.Id = ?
                        AND t.TrangThai = 1
                        AND t.DonGia > 0

                        AND EXISTS (
                            SELECT 1
                            FROM dbo.ThuocChuyenKhoa tc
                                WITH (HOLDLOCK)
                            WHERE tc.ThuocId = t.Id
                            AND tc.ChuyenKhoaId =
                                bs.ChuyenKhoaId
                        )

                        AND (
                            NOT EXISTS (
                                SELECT 1
                                FROM dbo.ThuocDichVu td
                                    WITH (HOLDLOCK)
                                WHERE td.ThuocId = t.Id
                            )

                            OR EXISTS (
                                SELECT 1
                                FROM dbo.ThuocDichVu td
                                    WITH (HOLDLOCK)
                                WHERE td.ThuocId = t.Id
                                AND td.DichVuId =
                                    lh.DichVuId
                            )
                        )
                ''', appointment_id, tid)

                drug = cursor.fetchone()

                if drug is None:
                    raise ValueError(
                        'Thuốc không còn hoạt động, '
                        'chưa có giá hoặc không phù hợp ca khám'
                    )

                validated.append((
                    tid,
                    drug.TenThuoc,
                    drug.DonViTinh,
                    qty,
                    dosage,
                    usage,
                    days,
                    instruction,
                    drug.DonGia
                ))

            # =============================================
            # TẠO ĐƠN THUỐC DẠNG VĂN BẢN
            # Tương thích với hồ sơ bệnh nhân hiện tại
            # =============================================

            lines = []

            for v in validated:

                line = (
                    f'{v[1]} | '
                    f'{v[3]:f} {v[2]} | '
                    f'Liều: {v[4]} | '
                    f'Cách dùng: {v[5]}'
                )

                if v[6]:
                    line += f' | {v[6]} ngày'

                if v[7]:
                    line += f' | {v[7]}'

                line += ' | Đơn giá: ' + format(v[8], ',.0f').replace(',', '.') + ' đ'

                lines.append(line)

            if validated:
                total = sum(
                    v[3] * v[8]
                    for v in validated
                )

                lines.append(
                    'Tổng tiền thuốc: '
                    + format(total, ',.0f').replace(',', '.')
                    + ' đ'
                )

            if advice:
                lines.append('Lời dặn: ' + advice)

            prescription = '\n'.join(lines)

            # =============================================
            # LƯU HỒ SƠ KHÁM BỆNH
            # =============================================

            cursor.execute('''
                UPDATE dbo.HoSoKhamBenh
                SET
                    ChanDoan = ?,
                    DonThuoc = ?,
                    GhiChu = ?,
                    NgayCapNhat = SYSDATETIME()
                WHERE LichHenId = ?
            ''',
                diagnosis,
                prescription,
                note,
                appointment_id
            )

            # Chưa có hồ sơ thì tạo mới
            if cursor.rowcount == 0:

                cursor.execute('''
                    INSERT INTO dbo.HoSoKhamBenh
                    (
                        LichHenId,
                        ChanDoan,
                        DonThuoc,
                        GhiChu
                    )
                    VALUES (?, ?, ?, ?)
                ''',
                    appointment_id,
                    diagnosis,
                    prescription,
                    note
                )

            # Lấy ID hồ sơ khám bệnh
            cursor.execute('''
                SELECT Id
                FROM dbo.HoSoKhamBenh
                WHERE LichHenId = ?
            ''', appointment_id)

            records = cursor.fetchall()

            if len(records) != 1:
                raise ValueError(
                    'Hồ sơ khám không duy nhất'
                )

            record_id = records[0].Id

            # =============================================
            # KIỂM TRA TRÙNG ĐƠN THUỐC
            # =============================================

            cursor.execute('''
                SELECT Id
                FROM dbo.DonThuoc
                    WITH (UPDLOCK, HOLDLOCK)
                WHERE HoSoKhamBenhId = ?
            ''', record_id)

            if cursor.fetchone() is not None:
                raise ValueError(
                    'Hồ sơ đã có đơn thuốc, '
                    'không được lưu trùng'
                )

            # =============================================
            # LƯU ĐƠN THUỐC
            # =============================================

            if validated or advice:

                cursor.execute('''
                    INSERT INTO dbo.DonThuoc
                    (
                        HoSoKhamBenhId,
                        BacSiId,
                        LoiDan
                    )
                    OUTPUT INSERTED.Id
                    VALUES (?, ?, ?)
                ''',
                    record_id,
                    session['doctor_id'],
                    advice
                )

                rx_id = cursor.fetchone()[0]

                # =========================================
                # LƯU CHI TIẾT TỪNG THUỐC
                # =========================================

                for v in validated:

                    cursor.execute('''
                        INSERT INTO dbo.ChiTietDonThuoc
                        (
                            DonThuocId,
                            ThuocId,
                            TenThuocTaiThoiDiemKe,
                            DonViTinh,
                            SoLuong,
                            LieuDung,
                            CachDung,
                            SoNgayDung,
                            HuongDan,
                            DonGiaTaiThoiDiemKe
                        )
                        VALUES (
                            ?, ?, ?, ?, ?,
                            ?, ?, ?, ?, ?
                        )
                    ''', rx_id, *v)

        # Lưu toàn bộ dữ liệu trong cùng giao dịch
        conn.commit()

        return jsonify({
            'success': True,
            'status': new_status
        })

    except ValueError as e:

        if conn:
            conn.rollback()

        return jsonify(
            success=False,
            message=str(e)
        ), 400

    except pyodbc.Error:

        if conn:
            conn.rollback()

        app.logger.exception(
            'Lỗi lưu kết quả khám / cập nhật trạng thái'
        )

        return jsonify({
            'success': False,
            'message': (
                'Không lưu được kết quả khám; '
                'trạng thái lịch hẹn chưa thay đổi'
            )
        }), 500

    finally:
        if conn:
            conn.close()

# ==========================================================
# API 7: DANH SÁCH HỒ SƠ KHÁM BỆNH
# ==========================================================

@app.get('/api/doctor/records')
@doctor_required
def doctor_records():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute('''
                SELECT
                    hs.Id AS RecordId,
                    lh.Id AS AppointmentId,
                    lh.BenhNhanId,
                    COALESCE(
                        bn.HoTen,
                        lh.HoTen
                    ) AS PatientName,
                    lh.NgayKham,
                    lh.GioKham,
                    lh.LyDo,
                    hs.ChanDoan,
                    hs.DonThuoc,
                    hs.GhiChu,
                    hs.NgayCapNhat

                FROM dbo.HoSoKhamBenh AS hs

                INNER JOIN dbo.LichHen AS lh
                    ON lh.Id = hs.LichHenId

                LEFT JOIN dbo.BenhNhan AS bn
                    ON bn.Id = lh.BenhNhanId

                WHERE
                    lh.BacSiId = ?
                    AND lh.TrangThai = N'Hoàn tất'

                ORDER BY
                    lh.NgayKham DESC,
                    lh.GioKham DESC,
                    lh.Id DESC

            ''', session['doctor_id'])

            records = []

            for r in cursor.fetchall():
                records.append({
                    'id': r.RecordId,
                    'appointmentId': r.AppointmentId,
                    'appointmentCode': (
                        f'LH-{r.AppointmentId:06d}'
                    ),
                    'patientId': r.BenhNhanId,
                    'patientCode': (
                        f'BN-{r.BenhNhanId:05d}'
                        if r.BenhNhanId
                        else 'Chưa liên kết'
                    ),
                    'name': (
                        r.PatientName or 'Chưa có tên'
                    ),
                    'date': (
                        r.NgayKham.isoformat()
                        if r.NgayKham
                        else ''
                    ),
                    'time': (
                        str(r.GioKham)[:5]
                        if r.GioKham
                        else ''
                    ),
                    'reason': r.LyDo or '',
                    'diagnosis': r.ChanDoan or '',
                    'prescription': r.DonThuoc or '',
                    'note': r.GhiChu or '',
                    'updatedAt': (
                        r.NgayCapNhat.isoformat()
                        if r.NgayCapNhat
                        else ''
                    )
                })

        response = jsonify(records)
        response.headers['Cache-Control'] = 'no-store'
        return response

    except pyodbc.Error:
        app.logger.exception(
            'Lỗi lấy danh sách hồ sơ khám bệnh'
        )

        return jsonify({
            'success': False,
            'message': 'Không tải được hồ sơ khám bệnh'
        }), 500
# ==========================================================
# API: DANH MỤC THUỐC THEO CA KHÁM
# ==========================================================

@app.get('/api/doctor/appointments/<int:appointment_id>/medicines')
@doctor_required
def doctor_appointment_medicines(appointment_id):
    conn = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Kiểm tra lịch hẹn thuộc bác sĩ đang đăng nhập
        cursor.execute('''
            SELECT
                lh.Id,
                lh.DichVuId,
                lh.TrangThai,
                bs.ChuyenKhoaId
            FROM dbo.LichHen AS lh
            JOIN dbo.BacSi AS bs
                ON bs.Id = lh.BacSiId
            WHERE lh.Id = ?
                AND lh.BacSiId = ?
        ''', appointment_id, session['doctor_id'])

        appointment = cursor.fetchone()

        if appointment is None:
            return jsonify({
                'success': False,
                'message': 'Không tìm thấy lịch khám của bạn.'
            }), 404

        if appointment.TrangThai != 'Đang khám':
            return jsonify({
                'success': False,
                'message': 'Ca khám chưa ở trạng thái đang khám.'
            }), 409

        # Chỉ lấy thuốc hoạt động, có giá và đúng phạm vi
        cursor.execute('''
            SELECT
                t.Id,
                t.MaThuoc,
                t.TenThuoc,
                t.HoatChat,
                t.HamLuong,
                t.DonViTinh,
                t.DonGia
            FROM dbo.Thuoc AS t
            WHERE t.TrangThai = 1
                AND t.DonGia > 0

                AND EXISTS (
                    SELECT 1
                    FROM dbo.ThuocChuyenKhoa AS tc
                    WHERE tc.ThuocId = t.Id
                        AND tc.ChuyenKhoaId = ?
                )

                AND (
                    NOT EXISTS (
                        SELECT 1
                        FROM dbo.ThuocDichVu AS td
                        WHERE td.ThuocId = t.Id
                    )
                    OR EXISTS (
                        SELECT 1
                        FROM dbo.ThuocDichVu AS td
                        WHERE td.ThuocId = t.Id
                            AND td.DichVuId = ?
                    )
                )

            ORDER BY t.TenThuoc, t.MaThuoc
        ''',
            appointment.ChuyenKhoaId,
            appointment.DichVuId
        )

        medicines = []

        for row in cursor.fetchall():
            medicines.append({
                'id': int(row.Id),
                'code': row.MaThuoc,
                'name': row.TenThuoc,
                'ingredient': row.HoatChat or '',
                'strength': row.HamLuong or '',
                'unit': row.DonViTinh,
                'price': float(row.DonGia)
            })

        return jsonify({
            'success': True,
            'medicines': medicines
        })

    except pyodbc.Error:
        app.logger.exception(
            'Lỗi lấy danh mục thuốc của bác sĩ'
        )

        return jsonify({
            'success': False,
            'message': 'Không thể tải danh mục thuốc.'
        }), 500

    finally:
        if conn:
            conn.close()
            
if __name__ == '__main__':
    app.run(port=5002, debug=True)
