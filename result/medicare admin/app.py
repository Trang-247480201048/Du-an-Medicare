
import os
import secrets
import re
import pyodbc
from urllib.parse import urlsplit
from time import sleep
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, jsonify, flash
)
from flask_cors import CORS
from dotenv import load_dotenv
from functools import wraps
from flask import g, make_response
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
import threading
from datetime import date, datetime, time, timedelta
from werkzeug.security import check_password_hash, generate_password_hash

def build_schedule_slots(shifts, appointments, slot_minutes=30):
    """
    Chia ca làm việc thành các ô thời gian 30 phút.
    appointments là danh sách lịch hẹn đọc từ SQL Server.
    """
    slots = []

    for shift in shifts:
        start = datetime.strptime(shift["start"], "%H:%M")
        end = datetime.strptime(shift["end"], "%H:%M")

        current = start

        while current + timedelta(minutes=slot_minutes) <= end:
            slot_end = current + timedelta(minutes=slot_minutes)
            start_text = current.strftime("%H:%M")
            end_text = slot_end.strftime("%H:%M")

            # Chỉ lấy lịch hẹn của đúng bác sĩ, đúng ngày,
            # và giờ khám nằm trong ô hiện tại.
            booked_appointments = [
                appointment
                for appointment in appointments
                if appointment["doctor_id"] == shift["doctor_id"]
                and appointment["date_iso"] == shift["date_iso"]
                and appointment["time"] >= start_text
                and appointment["time"] < end_text
                and appointment["status"] != "Đã hủy"
            ]

            if not shift["status"]:
                status = "off"
                label = "Ca đã tắt"
            elif len(booked_appointments) >= 1:
                status = "booked"
                label = "Đã có lịch hẹn"
            else:
                status = "available"
                label = "Còn trống"

            slots.append({
                "shift_id": shift["id"],
                "doctor_id": shift["doctor_id"],
                "date_iso": shift["date_iso"],
                "day": shift["day"],
                "start": start_text,
                "end": end_text,
                "label": label,
                "status": status,
                "booked": len(booked_appointments),
                "appointments": booked_appointments,
                "note": shift["note"]
            })

            current = slot_end

    return slots


load_dotenv()

# =====================================================
# 1. CAU HINH SQL SERVER
# =====================================================

SQL_SERVER = os.getenv("SQL_SERVER", r"LAPTOP-6A5KNTQH\SQLEXPRESS")
SQL_DATABASE = os.getenv("SQL_DATABASE", "MediCare")
SQL_DRIVER = os.getenv("SQL_DRIVER", "ODBC Driver 18 for SQL Server")

app = Flask(__name__)
app.config["SESSION_COOKIE_NAME"] = "medicare_admin_session"
secret_key = os.getenv("MEDICARE_ADMIN_SECRET_KEY")

if not secret_key or len(secret_key) < 32:
    raise RuntimeError(
        "Chưa cấu hình MEDICARE_ADMIN_SECRET_KEY hợp lệ."
    )

app.secret_key = secret_key

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax"
)


CORS(
    app,
    resources={
        r"/api/*": {
            "origins": ["http://127.0.0.1:5500"]
        }
    }
)

ADMIN_USERNAME = os.getenv("MEDICARE_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("MEDICARE_ADMIN_PASSWORD", "Admin@12345")
ADMIN_PASSWORD_HASH = generate_password_hash(ADMIN_PASSWORD)
TRUSTED_ORIGINS = {
    "http://127.0.0.1:5001",
    "http://localhost:5001",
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


def get_db_connection():
    connection_string = (
        f"DRIVER={{{SQL_DRIVER}}};"
        f"SERVER={SQL_SERVER};"
        f"DATABASE={SQL_DATABASE};"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    )
    return pyodbc.connect(connection_string)

def get_pending_appointments_count():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*)
            FROM dbo.LichHen
            WHERE TrangThai = N'Chờ xác nhận'
               OR TrangThai IS NULL
        """)
        return cursor.fetchone()[0]
    finally:
        conn.close()


@app.context_processor
def inject_pending_count():
    try:
        return {"pending_count": get_pending_appointments_count()}
    except Exception:
        app.logger.exception("Lỗi đếm lịch hẹn chờ xác nhận")
        return {"pending_count": None}


# =====================================================
# 2. CAC HAM DUNG CHUNG
# =====================================================

def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped_view


def get_doctor_specialty(doctor_name):
    """Tra cứu chuyên khoa trực tiếp từ SQL Server."""
    name = (doctor_name or "").strip()

    if not name:
        return "Chưa phân loại"

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT TOP 1 ck.TenChuyenKhoa
            FROM dbo.BacSi AS bs
            INNER JOIN dbo.ChuyenKhoa AS ck
                ON bs.ChuyenKhoaId = ck.Id
            WHERE LTRIM(RTRIM(bs.HoTen)) = ?
            ORDER BY bs.Id
        """, (name,))

        row = cursor.fetchone()
        return row.TenChuyenKhoa if row else "Chưa phân loại"
    finally:
        conn.close()



# =====================================================
# 2. DANH SACH CHUYEN KHOA VA BAC SI
# =====================================================

def get_specialties_from_db():
    """Lấy danh sách chuyên khoa từ SQL Server."""
    conn = get_db_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT Id, TenChuyenKhoa
            FROM dbo.ChuyenKhoa
            ORDER BY TenChuyenKhoa
        """)

        return [
            {
                "id": row.Id,
                "name": row.TenChuyenKhoa
            }
            for row in cursor.fetchall()
        ]

    finally:
        conn.close()


def get_active_room_options():
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT Id, MaPhong, TenPhong FROM dbo.PhongKham WHERE TrangThai = 1 ORDER BY MaPhong")
        return [{"id": r.Id, "code": r.MaPhong, "name": r.TenPhong} for r in cur.fetchall()]
    finally:
        conn.close()


def lock_active_room(cur, room_id):
    cur.execute("SELECT TenPhong FROM dbo.PhongKham WITH (UPDLOCK, HOLDLOCK) WHERE Id = ? AND TrangThai = 1", (room_id,))
    row = cur.fetchone()
    if not row:
        raise ValueError("Phòng khám không tồn tại hoặc đã ngừng hoạt động.")
    return row.TenPhong


def get_doctors_from_db():
    """Lấy danh sách bác sĩ và hồ sơ từ SQL Server."""
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                bs.Id,
                bs.HoTen,
                bs.ChuyenKhoaId,
                ck.TenChuyenKhoa,
                bs.PhongKham,
                bs.PhongKhamId,
                bs.TrangThai,
                hs.HocVi,
                hs.KinhNghiem,
                hs.SoDienThoai,
                hs.Email,
                CASE ck.TenChuyenKhoa
                    WHEN N'Nội khoa' THEN 250000
                    WHEN N'Ngoại khoa' THEN 250000
                    WHEN N'Nhi khoa' THEN 250000
                    WHEN N'Tim mạch' THEN 350000
                    WHEN N'Da liễu' THEN 200000
                    WHEN N'Tai - Mũi - Họng' THEN 250000
                    ELSE 0
                END AS PhiKham,
                (
                    SELECT COUNT(*)
                    FROM dbo.LichHen AS lh
                    WHERE lh.BacSiId = bs.Id
                      AND lh.NgayKham = CAST(GETDATE() AS DATE)
                      AND (
                          lh.TrangThai IS NULL
                          OR lh.TrangThai <> N'Đã hủy'
                      )
                ) AS LichHenHomNay
            FROM dbo.BacSi AS bs
            INNER JOIN dbo.ChuyenKhoa AS ck
                ON bs.ChuyenKhoaId = ck.Id
            LEFT JOIN dbo.HoSoBacSi AS hs
                ON bs.Id = hs.BacSiId
            ORDER BY bs.Id ASC
        """)

        doctors = []

        for row in cursor.fetchall():
            doctors.append({
                "id": row.Id,
                "code": f"BS-{row.Id:03d}",
                "name": row.HoTen or "",
                "title": row.HocVi or "Bác sĩ",
                "specialty": row.TenChuyenKhoa,
                "specialty_id": row.ChuyenKhoaId,
                "experience": row.KinhNghiem or "",
                "status": (
                    "Đang làm việc"
                    if row.TrangThai
                    else "Tạm ngưng"
                ),
                "email": row.Email or "",
                "phone": row.SoDienThoai or "",
                "fee": row.PhiKham or 0,
                "fee_display": f"{(row.PhiKham or 0):,}đ".replace(",", "."),
                "room": row.PhongKham or "",
                "room_id": row.PhongKhamId,
                "today_booked": row.LichHenHomNay or 0
            })

        return doctors

    finally:
        conn.close()


def get_doctor_profile_from_db(doctor_id):
    """Lấy hồ sơ chi tiết bác sĩ từ SQL Server."""
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                bs.Id,
                bs.HoTen,
                bs.ChuyenKhoaId,
                ck.TenChuyenKhoa,
                bs.PhongKham,
                bs.PhongKhamId,
                bs.TrangThai,
                hs.HocVi,
                hs.BangCap,
                hs.KinhNghiem,
                hs.DaoTao,
                hs.ChuyenMon,
                hs.NoiCongTac,
                hs.SoDienThoai,
                hs.Email,
                hs.GioiThieu,
                CASE ck.TenChuyenKhoa
                    WHEN N'Nội khoa' THEN 250000
                    WHEN N'Ngoại khoa' THEN 250000
                    WHEN N'Nhi khoa' THEN 250000
                    WHEN N'Tim mạch' THEN 350000
                    WHEN N'Da liễu' THEN 200000
                    WHEN N'Tai - Mũi - Họng' THEN 250000
                    ELSE 0
                END AS PhiKham
            FROM dbo.BacSi AS bs
            INNER JOIN dbo.ChuyenKhoa AS ck
                ON bs.ChuyenKhoaId = ck.Id
            LEFT JOIN dbo.HoSoBacSi AS hs
                ON bs.Id = hs.BacSiId
            WHERE bs.Id = ?
        """, (doctor_id,))

        row = cursor.fetchone()

        if row is None:
            return None

        fee = row.PhiKham or 0

        return {
            "id": row.Id,
            "code": f"BS-{row.Id:03d}",
            "name": row.HoTen or "",
            "title": row.HocVi or "Bác sĩ",
            "specialty": row.TenChuyenKhoa or "",
            "specialty_id": row.ChuyenKhoaId,
            "room": row.PhongKham or "",
                "room_id": row.PhongKhamId,
            "status": (
                "Đang làm việc"
                if row.TrangThai
                else "Tạm ngưng"
            ),
            "email": row.Email or "",
            "phone": row.SoDienThoai or "",
            "experience": row.KinhNghiem or "",
            "education": row.BangCap or "",
            "training": row.DaoTao or "",
            "degree": row.HocVi or "",
            "focus": row.ChuyenMon or "",
            "workplace": row.NoiCongTac or "",
            "fee": fee,
            "fee_display": f"{fee:,}đ".replace(",", "."),
            "intro": row.GioiThieu or ""
        }

    finally:
        conn.close()

# =====================================================
# 3. DOC LICH HEN TU SQL SERVER
# =====================================================

def get_appointments_from_db():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                lh.Id,
                lh.BenhNhanId,
                lh.HoTen,
                lh.SoDienThoai,
                lh.BacSi,
                lh.BacSiId,
                lh.NgayKham,
                lh.GioKham,
                lh.LyDo,
                lh.TrangThai,
                ck.TenChuyenKhoa,
                lh.DichVuId,
                dv.TenDichVu,
                lh.GiaTaiThoiDiemDat
            FROM dbo.LichHen AS lh
            LEFT JOIN dbo.BacSi AS bs
                ON lh.BacSiId = bs.Id
            LEFT JOIN dbo.ChuyenKhoa AS ck
                ON bs.ChuyenKhoaId = ck.Id
            LEFT JOIN dbo.DichVuKham AS dv
                ON lh.DichVuId = dv.Id
            ORDER BY lh.Id DESC
        """)

        result = []
        for row in cursor.fetchall():
            appointment_date = row.NgayKham
            doctor_name = (
                row.BacSi or ""
            ).strip()

            if row.BacSiId and row.BacSiId:
                # Ưu tiên tên bác sĩ trong bảng BacSi nếu có liên kết ID.
                if row.BacSi:
                    doctor_name = row.BacSi

            result.append({
                "id": row.Id,
                "code": f"LH-{row.Id:06d}",
                "patient": row.HoTen or "",
                "patient_code": (
                    f"BN-{row.BenhNhanId:05d}"
                    if row.BenhNhanId is not None
                    else "Chưa liên kết"
                ),
                "phone": row.SoDienThoai or "",
                "time": str(row.GioKham)[:5] if row.GioKham else "",
                "doctor": doctor_name,
                "specialty": (
                    row.TenChuyenKhoa
                    or get_doctor_specialty(doctor_name)
                ),
                "date": (
                    appointment_date.strftime("%d/%m/%Y")
                    if appointment_date else ""
                ),
                "reason": row.LyDo or "",
                "status": row.TrangThai or "Chờ xác nhận",
                "service_id": row.DichVuId,
                "service_name": row.TenDichVu or "",
                # Gia da chot luc dat lich; khong lay gia moi cua dich vu.
                "booked_fee": (
                    int(row.GiaTaiThoiDiemDat)
                    if row.GiaTaiThoiDiemDat is not None else None
                ),
                "has_booked_fee": row.GiaTaiThoiDiemDat is not None
            })

        return result
    finally:
        conn.close()


def get_schedule_appointments_from_db(doctor_id, selected_date):
    """Lấy lịch hẹn của bác sĩ trong ngày được chọn."""
    conn = get_db_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                lh.Id,
                lh.BacSiId,
                lh.HoTen,
                lh.SoDienThoai,
                lh.NgayKham,
                lh.GioKham,
                lh.TrangThai,
                lh.LyDo
            FROM dbo.LichHen AS lh
            WHERE lh.BacSiId = ?
              AND lh.NgayKham = ?
              AND (
                  lh.TrangThai IS NULL
                  OR lh.TrangThai <> N'Đã hủy'
              )
            ORDER BY lh.GioKham
        """, (doctor_id, selected_date))

        appointments = []

        for row in cursor.fetchall():
            appointments.append({
                "id": row.Id,
                "doctor_id": row.BacSiId,
                "patient": row.HoTen or "Chưa có tên",
                "phone": row.SoDienThoai or "",
                "date_iso": (
                    row.NgayKham.strftime("%Y-%m-%d")
                    if row.NgayKham else ""
                ),
                "time": str(row.GioKham)[:5] if row.GioKham else "",
                "status": row.TrangThai or "Chờ xác nhận",
                "reason": row.LyDo or ""
            })

        return appointments

    finally:
        conn.close()

def update_appointment_status(code, status):
    if not code or not code.startswith("LH-"):
        return False

    try:
        appointment_id = int(code[3:])
    except (ValueError, TypeError):
        return False

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE dbo.LichHen
            SET TrangThai = ?
            WHERE Id = ? AND (TrangThai IS NULL OR TrangThai = N'Chờ xác nhận')
        """, (status, appointment_id))

        updated = cursor.rowcount > 0

        if updated and status == "Đã xác nhận":
            gui_email_xac_nhan(cursor, appointment_id)

        conn.commit()
        return updated
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# =====================================================
# 4. DOC LICH LAM VIEC TU SQL SERVER
# =====================================================

def get_work_shifts_from_db(doctor_id):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                llv.Id,
                llv.BacSiId,
                llv.NgayLamViec,
                llv.GioBatDau,
                llv.GioKetThuc,
                llv.SoLuongToiDa,
                llv.GhiChu,
                llv.TrangThai,
                (
                    SELECT COUNT(*)
                    FROM dbo.LichHen AS lh
                    WHERE lh.BacSiId = llv.BacSiId
                      AND lh.NgayKham = llv.NgayLamViec
                      AND lh.GioKham >=
                          CONVERT(VARCHAR(5), llv.GioBatDau, 108)
                      AND lh.GioKham <
                          CONVERT(VARCHAR(5), llv.GioKetThuc, 108)
                      AND (
                        lh.TrangThai IS NULL
                        OR lh.TrangThai <> N'Đã hủy'
                    )
                ) AS SoLichHen
            FROM dbo.LichLamViec AS llv
            WHERE llv.BacSiId = ?
            ORDER BY llv.NgayLamViec, llv.GioBatDau
        """, (doctor_id,))

        shifts = []
        weekday_names = [
            "Thứ Hai", "Thứ Ba", "Thứ Tư",
            "Thứ Năm", "Thứ Sáu", "Thứ Bảy",
            "Chủ Nhật"
        ]

        for row in cursor.fetchall():
            work_date = row.NgayLamViec
            start_time = str(row.GioBatDau)[:5]
            end_time = str(row.GioKetThuc)[:5]

            shifts.append({
                "id": row.Id,
                "doctor_id": row.BacSiId,
                "day": weekday_names[work_date.weekday()],
                "date": work_date.strftime("%d/%m/%Y"),
                "date_iso": work_date.strftime("%Y-%m-%d"),
                "start": start_time,
                "end": end_time,
                "morning": f"{start_time} – {end_time}",
                "afternoon": "",
                "morning_booked": row.SoLichHen or 0,
                "morning_capacity": row.SoLuongToiDa,
                "afternoon_booked": 0,
                "afternoon_capacity": 0,
                "booked": row.SoLichHen or 0,
                "capacity": row.SoLuongToiDa,
                "note": row.GhiChu or "",
                "status": bool(row.TrangThai)
            })

        return shifts
    finally:
        conn.close()


def create_work_shift(doctor_id, work_date, start_time,
                      end_time, capacity, note):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT Id
            FROM dbo.BacSi
            WHERE Id = ?
        """, (doctor_id,))

        if cursor.fetchone() is None:
            raise ValueError("Không tìm thấy bác sĩ.")

        cursor.execute("""
            INSERT INTO dbo.LichLamViec
                (BacSiId, NgayLamViec, GioBatDau, GioKetThuc,
                 SoLuongToiDa, GhiChu, TrangThai, NgayTao)
            VALUES (?, ?, ?, ?, ?, ?, 1, SYSDATETIME())
        """, (
            doctor_id, work_date, start_time,
            end_time, capacity, note or None
        ))

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# =====================================================
# 5. DANG NHAP / DANG XUAT
# =====================================================

@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("admin_logged_in"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if (
            username == ADMIN_USERNAME
            and check_password_hash(ADMIN_PASSWORD_HASH, password)
        ):
            session.clear()
            session["admin_logged_in"] = True
            session["admin_username"] = username

            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)

            return redirect(url_for("dashboard"))

        flash(
            "Tên đăng nhập hoặc mật khẩu chưa đúng. Vui lòng thử lại.",
            "error"
        )

    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# =====================================================
# 6. DASHBOARD
# =====================================================

@app.route("/")
@admin_required
def dashboard():
    try:
        appointment_list = get_appointments_from_db()
        db_error = None
    except Exception:
        app.logger.exception("Không đọc được lịch hẹn")
        appointment_list = []
        db_error = "Không thể tải lịch hẹn từ cơ sở dữ liệu."

    return render_template(
        "dashboard.html",
        appointments=appointment_list,
        today=date.today().strftime("%d/%m/%Y"),
        admin_username=session.get("admin_username", "admin"),
        db_error=db_error,
        active_page="dashboard"
    )


# =====================================================
# 7. API XAC NHAN / HUY LICH HEN
# =====================================================

@app.post("/api/appointments/<code>/confirm")
@admin_required
def confirm_appointment(code):
    try:
        updated = update_appointment_status(code, "Đã xác nhận")
        if not updated:
            return jsonify({
                "success": False,
                "message": "Không tìm thấy lịch hẹn."
            }), 404

        return jsonify({
            "success": True,
            "status": "Đã xác nhận",
            "message": "Đã xác nhận lịch hẹn thành công."
        })
    except Exception:
        app.logger.exception("Lỗi xác nhận lịch hẹn")
        return jsonify({
            "success": False,
            "message": "Không thể cập nhật lịch hẹn."
        }), 500


@app.post("/api/appointments/<code>/cancel")
@admin_required
def cancel_appointment(code):
    from huy_lich_admin import direct_cancel
    return direct_cancel(get_db_connection, code)


# =====================================================
# 8. TRANG QUAN LY LICH HEN
# =====================================================

@app.get("/api/appointments/form-options")
@admin_required
def appointment_form_options():
    conn = None
    try:
        doctors = get_doctors_from_db()
        specialties = get_specialties_from_db()

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT dv.Id, dv.ChuyenKhoaId,
                   dv.TenDichVu, dv.PhiKham,
                   pc.BacSiId
            FROM dbo.DichVuKham AS dv
            INNER JOIN dbo.BacSiDichVu AS pc
                ON pc.DichVuId = dv.Id
            INNER JOIN dbo.BacSi AS bs
                ON bs.Id = pc.BacSiId
                AND bs.ChuyenKhoaId = dv.ChuyenKhoaId
            WHERE dv.TrangThai = 'active'
              AND bs.TrangThai = 1
              AND dv.ThoiLuongPhut = 30
            ORDER BY dv.Id
        """)

        services = {}

        for row in cursor.fetchall():
            sid = int(row.Id)

            if sid not in services:
                services[sid] = {
                    "id": sid,
                    "specialty_id": row.ChuyenKhoaId,
                    "name": row.TenDichVu,
                    "price": float(row.PhiKham),
                    "doctorIds": []
                }

            services[sid]["doctorIds"].append(
                int(row.BacSiId)
            )

        return jsonify({
            "success": True,
            "doctors": doctors,
            "specialties": specialties,
            "services": list(services.values())
        })

    except Exception:
        app.logger.exception("Lỗi tải form đặt lịch")
        return jsonify({
            "success": False,
            "message": "Không thể tải dữ liệu đặt lịch."
        }), 500

    finally:
        if conn:
            conn.close()


APPOINTMENT_MINUTES = 30


def available_appointment_slots(cursor, doctor_id, exam_date):
    """Khung 30 phút thuộc ca đang bật, không đè lên lịch chưa hủy."""
    cursor.execute("""
        SELECT GioBatDau, GioKetThuc, SoLuongToiDa
        FROM dbo.LichLamViec
        WHERE BacSiId = ? AND NgayLamViec = ? AND TrangThai = 1
        ORDER BY GioBatDau
    """, (doctor_id, exam_date))
    shifts = cursor.fetchall()
    cursor.execute("""
        SELECT GioKham FROM dbo.LichHen
        WHERE BacSiId = ? AND NgayKham = ?
          AND (TrangThai IS NULL OR TrangThai <> N'Đã hủy')
    """, (doctor_id, exam_date))
    booked = []
    for row in cursor.fetchall():
        raw = str(row.GioKham)[:5]
        try:
            booked.append(datetime.combine(exam_date, time.fromisoformat(raw)))
        except ValueError:
            continue

    slots = {}
    now = datetime.now()
    duration = timedelta(minutes=APPOINTMENT_MINUTES)
    for shift in shifts:
        begin = datetime.combine(exam_date, time.fromisoformat(str(shift.GioBatDau)[:8]))
        end = datetime.combine(exam_date, time.fromisoformat(str(shift.GioKetThuc)[:8]))
        current = begin
        while current + duration <= end:
            if current >= now:
                overlap = any(current < b + duration and b < current + duration for b in booked)
                key = current.strftime('%H:%M')
                # Bất kỳ ca hợp lệ nào còn chỗ thì slot được chọn.
                slots[key] = slots.get(key, False) or not overlap
            current += duration
    return [{"time": key, "end": (datetime.combine(exam_date, time.fromisoformat(key)) + duration).strftime('%H:%M'),
             "available": slots[key]} for key in sorted(slots)]


@app.get("/api/appointments/available-slots")
@admin_required
def appointment_available_slots():
    try:
        doctor_id = int(request.args.get('doctor_id', ''))
        exam_date = date.fromisoformat(request.args.get('date', ''))
    except (ValueError, TypeError):
        return jsonify({"success": False, "message": "Bác sĩ hoặc ngày khám không hợp lệ."}), 400
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT Id FROM dbo.BacSi WHERE Id = ? AND TrangThai = 1", (doctor_id,))
        if not cursor.fetchone():
            return jsonify({"success": False, "message": "Bác sĩ không hoạt động."}), 400
        return jsonify({"success": True, "duration_minutes": APPOINTMENT_MINUTES,
                        "slots": available_appointment_slots(cursor, doctor_id, exam_date)})
    except Exception:
        app.logger.exception('Lỗi tải giờ khám trống')
        return jsonify({"success": False, "message": "Không thể tải giờ trống từ SQL Server."}), 500
    finally:
        if conn:
            conn.close()

def is_booking_deadlock(exc):
    return (
        isinstance(exc, pyodbc.Error)
        and exc.args
        and exc.args[0] == "40001"
        and "(1205)" in str(exc)
    )


def retry_booking(action):
    for attempt in range(3):
        try:
            return action()

        except pyodbc.Error as exc:
            if not is_booking_deadlock(exc):
                raise

            if attempt == 2:
                return jsonify({
                    "success": False,
                    "message": "Hệ thống đang bận. Vui lòng thử lại."
                }), 503

            app.logger.warning("Deadlock khi đặt lịch, đang thử lại.")
            sleep(0.2 * (attempt + 1))

@app.post("/api/appointments")
@admin_required
def create_counter_appointment():
    return retry_booking(_create_counter_appointment_once)


def _create_counter_appointment_once():
    """Đặt lịch tại quầy; ghi cùng bảng LichHen với lịch online."""

    data = request.get_json(silent=True) or {}
    patient = str(data.get("patient", "")).strip()
    phone = str(data.get("phone", "")).strip()
    reason = str(data.get("reason", "")).strip()

    # ID bệnh nhân được chọn từ danh sách
    raw_patient_id = data.get("patient_id")
    selected_patient_id = None

    if raw_patient_id is not None and raw_patient_id != "":
        try:
            selected_patient_id = int(str(raw_patient_id))

            if selected_patient_id <= 0:
                raise ValueError()

        except (ValueError, TypeError):
            return jsonify({
                "success": False,
                "message": "Mã bệnh nhân không hợp lệ."
            }), 400

    try:
        doctor_id = int(data.get("doctor_id"))
        service_id = int(data.get("service_id"))
        exam_date = date.fromisoformat(str(data.get("date", "")))
        exam_time = time.fromisoformat(str(data.get("time", "")))

    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "message": "Bác sĩ, ngày hoặc giờ khám không hợp lệ."
        }), 400

    if selected_patient_id is None and (not patient or not phone):
        return jsonify({
            "success": False,
            "message": "Cần chọn bệnh nhân hoặc nhập họ tên và số điện thoại."
        }), 400

    if len(patient) > 150 or len(phone) > 30 or len(reason) > 1000:
        return jsonify({
            "success": False,
            "message": "Thông tin nhập quá dài."
        }), 400

    if datetime.combine(exam_date, exam_time) < datetime.now():
        return jsonify({
            "success": False,
            "message": "Không thể đặt lịch ở thời điểm đã qua."
        }), 400

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT HoTen, ChuyenKhoaId FROM dbo.BacSi WHERE Id = ? AND TrangThai = 1", (doctor_id,))
        doctor = cursor.fetchone()
        if doctor is None:
            return jsonify({"success": False, "message": "Bác sĩ không tồn tại hoặc đã ngừng hoạt động."}), 400

        cursor.execute("""
            SELECT dv.Id, dv.TenDichVu, dv.PhiKham
            FROM dbo.DichVuKham AS dv
            INNER JOIN dbo.BacSiDichVu AS pc
                ON pc.DichVuId = dv.Id
            INNER JOIN dbo.BacSi AS bs
                ON bs.Id = pc.BacSiId
                AND bs.ChuyenKhoaId = dv.ChuyenKhoaId
            WHERE dv.Id = ?
              AND bs.Id = ?
              AND dv.TrangThai = 'active'
              AND bs.TrangThai = 1
              AND dv.ThoiLuongPhut = 30
        """, (service_id, doctor_id))

        service = cursor.fetchone()

        if service is None:
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Dịch vụ không hợp lệ hoặc bác sĩ chưa được phân công."
            }), 400

        booked_fee = service.PhiKham

        if booked_fee is None or booked_fee < 0:
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Dịch vụ chưa có giá khám hợp lệ."
            }), 400
        
        # Khóa theo bác sĩ + ngày để hai lượt đặt cùng lúc không vượt qua kiểm tra.
        lock_name = f"MediCare:booking:{doctor_id}:{exam_date.isoformat()}"
        cursor.execute("""
            SET NOCOUNT ON;
            DECLARE @result int;
            EXEC @result = sp_getapplock @Resource=?, @LockMode='Exclusive',
                @LockOwner='Transaction', @LockTimeout=10000;
            SELECT @result;
        """, (lock_name,))
        if cursor.fetchone()[0] < 0:
            conn.rollback()
            return jsonify({"success": False, "message": "Hệ thống đang xử lý lịch của bác sĩ. Vui lòng thử lại."}), 409

        slot_key = exam_time.strftime('%H:%M')
        slots = available_appointment_slots(cursor, doctor_id, exam_date)
        chosen = next((slot for slot in slots if slot['time'] == slot_key), None)
        if chosen is None:
            conn.rollback()
            return jsonify({"success": False, "message": "Giờ khám phải thuộc ca làm việc đang bật và đủ 30 phút. Hãy chọn giờ khác."}), 409
        if not chosen['available']:
            conn.rollback()
            return jsonify({"success": False, "message": "Khung giờ này đã có lịch khám. Hãy chọn giờ còn trống."}), 409

                       # XAC DINH MA BENH NHAN KHI DAT LICH TAI QUAY

        if selected_patient_id is not None:

            # Truong hop 1: Admin chon benh nhan theo ID
            cursor.execute("""
                SELECT Id, HoTen, SoDienThoai
                FROM dbo.BenhNhan WITH (UPDLOCK, HOLDLOCK)
                WHERE Id = ?
            """, (selected_patient_id,))

            selected_patient = cursor.fetchone()

            if selected_patient is None:
                conn.rollback()
                return jsonify({
                    "success": False,
                    "message": "Không tìm thấy bệnh nhân đã chọn."
                }), 404

            benh_nhan_id = selected_patient.Id

            # Lay thong tin chinh xac tu SQL Server
            patient = selected_patient.HoTen
            phone = selected_patient.SoDienThoai

        else:

            # Truong hop 2: Admin nhap thong tin thu cong
            cursor.execute("""
                SELECT Id
                FROM dbo.BenhNhan WITH (UPDLOCK, HOLDLOCK)
                WHERE LOWER(LTRIM(RTRIM(HoTen))) = LOWER(?)
                  AND SoDienThoai = ?
            """, (patient.strip(), phone.strip()))

            matched_patients = cursor.fetchall()

            if len(matched_patients) > 1:
                conn.rollback()
                return jsonify({
                    "success": False,
                    "message": "Có nhiều hồ sơ trùng thông tin. Vui lòng chọn theo mã bệnh nhân."
                }), 409

            if len(matched_patients) == 1:

                # Benh nhan da co ho so
                benh_nhan_id = matched_patients[0].Id

            else:

                # Tao ho so benh nhan moi
                cursor.execute("""
                    INSERT INTO dbo.BenhNhan
                        (HoTen, SoDienThoai, TaiKhoanId)
                    OUTPUT INSERTED.Id
                    VALUES (?, ?, NULL)
                """, (patient, phone))

                benh_nhan_id = cursor.fetchone()[0]

        # Bao ve du lieu lich hen
        if benh_nhan_id is None:
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Không thể xác định mã bệnh nhân."
            }), 500

        # LUU LICH HEN KEM MA BENH NHAN VA DICH VU
        cursor.execute("""
            INSERT INTO dbo.LichHen
                (
                    HoTen,
                    SoDienThoai,
                    BacSi,
                    BacSiId,
                    NgayKham,
                    GioKham,
                    LyDo,
                    TrangThai,
                    BenhNhanId,
                    DichVuId,
                    GiaTaiThoiDiemDat
                )
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?, ?, ?, ?, ?,
                    N'Đã xác nhận', ?, ?, ?)
        """, (
            patient,
            phone,
            doctor.HoTen,
            doctor_id,
            exam_date,
            exam_time,
            reason or None,
            benh_nhan_id,
            service_id,
            booked_fee
        ))
        new_id = cursor.fetchone()[0]
        conn.commit()
        return jsonify({"success": True, "code": f"LH-{new_id:06d}",
                        "message": "Đã lưu lịch hẹn tại quầy vào SQL Server."}), 201
    except Exception as exc:
        if conn:
            conn.rollback()

        if is_booking_deadlock(exc):
            raise

        app.logger.exception("Lỗi tạo lịch hẹn tại quầy")
        return jsonify({"success": False, "message": "Không thể lưu lịch. Kiểm tra cấu trúc bảng LichHen và nhật ký Flask."}), 500
    finally:
        if conn:
            conn.close()


@app.route("/appointments")
@admin_required
def appointments_page():
    try:
        appointment_list = get_appointments_from_db()
        db_error = None
    except Exception:
        app.logger.exception("Không đọc được lịch hẹn")
        appointment_list = []
        db_error = "Không thể tải lịch hẹn từ cơ sở dữ liệu."

    return render_template(
        "appointments.html",
        appointments=appointment_list,
        today=date.today().strftime("%d/%m/%Y"),
        admin_username=session.get("admin_username", "admin"),
        db_error=db_error,
        active_page="appointments"
    )


@app.route("/doctors", methods=["GET", "POST"])
@admin_required
def doctors_page():

    if not session.get("doctor_room_csrf"):
        session["doctor_room_csrf"] = secrets.token_urlsafe(32)

    # -----------------------------
    # THEM BAC SI
    # -----------------------------
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        specialty_id = request.form.get("specialty_id", "").strip()
        raw_room = request.form.get("room_id", "").strip()
        if not secrets.compare_digest(session["doctor_room_csrf"], request.form.get("doctor_room_csrf", "")):
            return "Phiên bảo mật không hợp lệ.", 403

        if not name or not specialty_id:
            flash(
                "Vui lòng nhập tên bác sĩ và chọn chuyên khoa.",
                "error"
            )
            return redirect(url_for("doctors_page"))

        conn = None

        try:
            specialty_id = int(specialty_id)
            room_id = int(raw_room) if raw_room else None
            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute("""
                SELECT Id
                FROM dbo.ChuyenKhoa
                WHERE Id = ?
            """, (specialty_id,))

            if cursor.fetchone() is None:
                flash("Chuyên khoa không tồn tại.", "error")
                return redirect(url_for("doctors_page"))

            room = lock_active_room(cursor, room_id) if room_id is not None else None
            cursor.execute("""
                INSERT INTO dbo.BacSi
                    (HoTen, ChuyenKhoaId, PhongKham, PhongKhamId, TrangThai, NgayTao)
                OUTPUT INSERTED.Id
                VALUES (?, ?, ?, ?, 1, SYSDATETIME())
            """, (name, specialty_id, room, room_id))

            new_doctor_id = cursor.fetchone()[0]

            cursor.execute("""
                INSERT INTO dbo.HoSoBacSi (
                    BacSiId,
                    PhiKham
                )
                SELECT
                    ?,
                    CASE ck.TenChuyenKhoa
                        WHEN N'Nội khoa' THEN 250000
                        WHEN N'Ngoại khoa' THEN 250000
                        WHEN N'Nhi khoa' THEN 250000
                        WHEN N'Tim mạch' THEN 350000
                        WHEN N'Da liễu' THEN 200000
                        WHEN N'Tai - Mũi - Họng' THEN 250000
                        ELSE 0
                    END
                FROM dbo.ChuyenKhoa AS ck
                WHERE ck.Id = ?
            """, (new_doctor_id, specialty_id))

            conn.commit()
            flash("Đã thêm bác sĩ thành công.", "success")

        except ValueError as exc:
            if conn:
                conn.rollback()
            flash(str(exc), "error")

        except Exception:
            if conn:
                conn.rollback()

            app.logger.exception("Lỗi thêm bác sĩ")
            flash(
                "Không thể thêm bác sĩ vào SQL Server.",
                "error"
            )

        finally:
            if conn:
                conn.close()

        return redirect(url_for("doctors_page"))

    # -----------------------------
    # DOC DU LIEU VA PHAN TRANG
    # -----------------------------
    try:
        # Lấy danh sách bác sĩ và chuyên khoa từ SQL Server
        all_doctors = get_doctors_from_db()
        specialty_options = get_specialties_from_db()
        room_options = get_active_room_options()


        # Lấy điều kiện tìm kiếm từ URL
        keyword = request.args.get("keyword", "").strip()
        selected_specialty = request.args.get("specialty", "").strip()
        selected_status = request.args.get("status", "").strip()

        # Lọc danh sách trước khi phân trang
        filtered_doctors = all_doctors

        if keyword:
            keyword_lower = keyword.casefold()

            filtered_doctors = [
                d for d in filtered_doctors
                if keyword_lower in d["name"].casefold()
                or keyword_lower in d["code"].casefold()
                or keyword_lower in d["room"].casefold()
            ]

        if selected_specialty:
            filtered_doctors = [
                d for d in filtered_doctors
                if d["specialty"] == selected_specialty
            ]

        if selected_status:
            filtered_doctors = [
                d for d in filtered_doctors
                if d["status"] == selected_status
            ]

        # Thống kê toàn bộ bác sĩ, không chỉ trang đang xem
        total_doctors = len(all_doctors)

        active_doctors = sum(
            1 for d in all_doctors
            if d["status"] == "Đang làm việc"
        )

        off_shift_doctors = sum(
            1 for d in all_doctors
            if d["status"] == "Ngoài ca"
        )

        suspended_doctors = sum(
            1 for d in all_doctors
            if d["status"] == "Tạm ngưng"
        )

        # Mỗi trang hiển thị tối đa 6 bác sĩ
        per_page = 6
        filtered_total = len(filtered_doctors)

        total_pages = max(
            1,
            (filtered_total + per_page - 1) // per_page
        )

        try:
            page = int(request.args.get("page", 1))
        except (ValueError, TypeError):
            page = 1

        # Đảm bảo số trang hợp lệ
        page = max(1, min(page, total_pages))

        # Lấy đúng 6 bác sĩ của trang hiện tại
        start_index = (page - 1) * per_page
        end_index = start_index + per_page

        doctors = filtered_doctors[start_index:end_index]

        db_error = None

    except Exception:
        app.logger.exception("Lỗi tải danh sách bác sĩ")

        doctors = []
        specialty_options = []
        room_options = []
        keyword = request.args.get("keyword", "").strip()
        selected_specialty = request.args.get("specialty", "").strip()
        selected_status = request.args.get("status", "").strip()

        total_doctors = 0
        active_doctors = 0
        off_shift_doctors = 0
        suspended_doctors = 0
        filtered_total = 0
        page = 1
        total_pages = 1

        db_error = "Không thể tải dữ liệu bác sĩ từ SQL Server."

    # Truyền dữ liệu sang doctors.html
    return render_template(
        "doctors.html",
        doctors=doctors,
        specialties=[
            s["name"] for s in specialty_options
        ],
        specialty_options=specialty_options,
        room_options=room_options,
        doctor_room_csrf=session["doctor_room_csrf"],

        total_doctors=total_doctors,
        active_doctors=active_doctors,
        off_shift_doctors=off_shift_doctors,
        suspended_doctors=suspended_doctors,

        filtered_total=filtered_total,
        page=page,
        total_pages=total_pages,
        keyword=keyword,
        selected_specialty=selected_specialty,
        selected_status=selected_status,

        today=date.today().strftime("%d/%m/%Y"),
        admin_username=session.get("admin_username", "admin"),
        active_page="doctors",
        db_error=db_error
    )

@app.post("/api/doctors/<int:doctor_id>/room")
@admin_required
def update_doctor_room(doctor_id):
    expected = session.get("doctor_room_csrf", "")
    if not expected or not secrets.compare_digest(expected, request.headers.get("X-Doctor-Room-CSRF", "")):
        return jsonify(success=False, message="Phiên bảo mật không hợp lệ."), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or type(data.get("room_id")) is not int or data["room_id"] <= 0:
        return jsonify(success=False, message="Chọn phòng khám hợp lệ."), 400
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        room_id = data["room_id"]
        room = lock_active_room(cur, room_id)
        cur.execute("UPDATE dbo.BacSi SET PhongKhamId = ?, PhongKham = ? WHERE Id = ?", (room_id, room, doctor_id))
        if cur.rowcount != 1:
            return jsonify(success=False, message="Không tìm thấy bác sĩ."), 404
        conn.commit()
        return jsonify(success=True, message="Đã cập nhật phòng khám.")
    except ValueError as exc:
        return jsonify(success=False, message=str(exc)), 409
    except Exception:
        app.logger.exception("Lỗi phân phòng bác sĩ")
        return jsonify(success=False, message="Không thể cập nhật phòng khám."), 500
    finally:
        conn.rollback()
        conn.close()


@app.route("/api/doctors/<int:doctor_id>/profile", methods=["GET"])
@admin_required
def doctor_profile_api(doctor_id):
    try:
        # 1. Lấy thông tin hồ sơ bác sĩ
        profile = get_doctor_profile_from_db(doctor_id)

        if profile is None:
            return jsonify({
                "success": False,
                "message": "Không tìm thấy bác sĩ."
            }), 404

        # Ngày hiện tại trên máy chủ Flask
        today = date.today()

        # 2. Lấy lịch hẹn của bác sĩ trong hôm nay
        appointments = get_schedule_appointments_from_db(
            doctor_id,
            today
        )

        profile["today_appointments"] = [
            {
                "id": item["id"],
                "time": item["time"],
                "patient_name": item["patient"],
                "phone": item["phone"],
                "reason": item["reason"],
                "status": item["status"]
            }
            for item in appointments
        ]

        # 3. Lấy lịch làm việc và chỉ giữ các ca hôm nay
        all_shifts = get_work_shifts_from_db(doctor_id)

        today_iso = today.isoformat()

        today_shifts = [
            shift for shift in all_shifts
            if shift["date_iso"] == today_iso
        ]

        profile["today_shifts"] = [
            {
                "id": shift["id"],
                "start": shift["start"],
                "end": shift["end"],
                "status": (
                    "Đang hoạt động"
                    if shift["status"]
                    else "Đã tắt"
                ),
                "note": shift.get("note", "")
            }
            for shift in today_shifts
        ]

        # Trả dữ liệu cho giao diện
        return jsonify({
            "success": True,
            "doctor": profile
        })

    except Exception:
        app.logger.exception("Lỗi API hồ sơ bác sĩ")

        return jsonify({
            "success": False,
            "message": "Không thể tải thông tin hồ sơ bác sĩ."
        }), 500



# =====================================================
# 10. QUAN LY LICH LAM VIEC
# =====================================================

@app.route("/schedule", methods=["GET", "POST"])
@admin_required
def schedule_page():
    if request.method == "POST":
        doctor_id = None

        try:
            doctor_id = int(request.form.get("doctor_id", ""))
            work_date = date.fromisoformat(
                request.form.get("work_date", "")
            )
            start_time = request.form.get("start_time", "").strip()
            end_time = request.form.get("end_time", "").strip()
            capacity = int(request.form.get("capacity", "14"))
            note = request.form.get("note", "").strip()

            if not start_time or not end_time or end_time <= start_time:
                flash("Giờ kết thúc phải sau giờ bắt đầu.", "error")
                return redirect(url_for("schedule_page", doctor=doctor_id))

            if capacity < 1:
                flash("Số lượng lịch tối đa phải lớn hơn 0.", "error")
                return redirect(url_for("schedule_page", doctor=doctor_id))

            create_work_shift(
                doctor_id,
                work_date,
                start_time,
                end_time,
                capacity,
                note
            )

            flash("Đã thêm ca làm việc vào SQL Server.", "success")

        except (ValueError, TypeError):
            flash("Vui lòng kiểm tra lại thông tin ca làm việc.", "error")

        except Exception:
            app.logger.exception("Lỗi thêm ca làm việc")
            flash("Không thể lưu ca làm việc vào SQL Server.", "error")

        return redirect(url_for(
            "schedule_page",
            doctor=doctor_id
        ) if doctor_id else url_for("schedule_page"))


    doctor_list = []
    selected_doctor = None
    shifts = []
    slots = []
    db_error = None

    selected_date_text = request.args.get(
        "date", date.today().isoformat()
    )

    try:
        selected_date = date.fromisoformat(selected_date_text)
    except ValueError:
        selected_date = date.today()

    try:
        doctor_list = get_doctors_from_db()
        doctor_param = request.args.get("doctor", "").strip()

        try:
            selected_id = (
                int(doctor_param)
                if doctor_param
                else (doctor_list[0]["id"] if doctor_list else None)
            )
        except ValueError:
            selected_id = doctor_list[0]["id"] if doctor_list else None

        selected_doctor = next(
            (d for d in doctor_list if d["id"] == selected_id),
            None
        )

        if selected_doctor:
            all_shifts = get_work_shifts_from_db(
                selected_doctor["id"]
            )

            shifts = [
                shift for shift in all_shifts
                if shift["date_iso"] == selected_date.isoformat()
            ]

            appointments = get_schedule_appointments_from_db(
                selected_doctor["id"], selected_date
            )

            slots = build_schedule_slots(
                shifts, appointments, slot_minutes=30
            )

    except Exception:
        app.logger.exception("Lỗi tải thời khóa biểu")
        db_error = (
            "Không thể tải thời khóa biểu từ SQL Server. "
            "Hãy kiểm tra kết nối và cấu trúc bảng."
        )

    total_shifts = len(shifts)
    active_shifts = sum(1 for s in shifts if s["status"])
    inactive_shifts = total_shifts - active_shifts
    total_capacity = sum(s["capacity"] or 0 for s in shifts)
    total_booked = sum(s["booked"] or 0 for s in shifts)

    fill_rate = (
        round(total_booked * 100 / total_capacity)
        if total_capacity > 0 else 0
    )

    return render_template(
        "schedule.html",
        doctors=doctor_list,
        selected_doctor=selected_doctor,
        shifts=shifts,
        slots=slots,
        selected_date=selected_date.isoformat(),
        total_shifts=total_shifts,
        active_shifts=active_shifts,
        inactive_shifts=inactive_shifts,
        total_capacity=total_capacity,
        total_booked=total_booked,
        fill_rate=fill_rate,
        today=date.today().strftime("%d/%m/%Y"),
        today_iso=date.today().isoformat(),
        admin_username=session.get("admin_username", "admin"),
        active_page="schedule",
        db_error=db_error
    )



@app.post("/api/schedule/<int:shift_id>/toggle")
@admin_required
def toggle_work_shift(shift_id):
    conn = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE dbo.LichLamViec
            SET TrangThai =
                CASE WHEN TrangThai = 1 THEN 0 ELSE 1 END
            WHERE Id = ?
        """, (shift_id,))

        if cursor.rowcount == 0:
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Không tìm thấy ca làm việc."
            }), 404

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Đã cập nhật trạng thái ca làm việc."
        })

    except Exception:
        if conn:
            conn.rollback()

        app.logger.exception("Lỗi đổi trạng thái ca làm việc")

        return jsonify({
            "success": False,
            "message": "Không thể cập nhật trạng thái ca."
        }), 500

    finally:
        if conn:
            conn.close()


@app.post("/api/schedule/<int:shift_id>/delete")
@admin_required
def delete_work_shift(shift_id):
    conn = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Không xóa ca nếu ca đó đã có lịch hẹn chưa bị hủy.
        cursor.execute("""
            SELECT COUNT(*)
            FROM dbo.LichHen AS lh
            INNER JOIN dbo.LichLamViec AS llv
                ON lh.BacSiId = llv.BacSiId
                AND lh.NgayKham = llv.NgayLamViec
                AND CONVERT(TIME, lh.GioKham) >= llv.GioBatDau
                AND CONVERT(TIME, lh.GioKham) < llv.GioKetThuc
            WHERE llv.Id = ?
              AND lh.TrangThai <> N'Đã hủy'
        """, (shift_id,))

        booked_count = cursor.fetchone()[0]

        if booked_count > 0:
            return jsonify({
                "success": False,
                "message": (
                    "Ca đã có lịch hẹn. Hãy xử lý các lịch hẹn "
                    "trước khi xóa ca."
                )
            }), 400

        cursor.execute("""
            DELETE FROM dbo.LichLamViec
            WHERE Id = ?
        """, (shift_id,))

        if cursor.rowcount == 0:
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Không tìm thấy ca làm việc."
            }), 404

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Đã xóa ca làm việc."
        })

    except Exception:
        if conn:
            conn.rollback()

        app.logger.exception("Lỗi xóa ca làm việc")

        return jsonify({
            "success": False,
            "message": "Không thể xóa ca làm việc."
        }), 500

    finally:
        if conn:
            conn.close()



# =====================================================
# 11. QUAN LY BENH NHAN - DOC TRUC TIEP TU SQL SERVER
# =====================================================
def get_patients_from_db():
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                bn.Id AS BenhNhanId,
                bn.TaiKhoanId,
                bn.HoTen,
                bn.SoDienThoai,
                bn.NgaySinh,
                tk.Email,
                tk.TrangThai,
                lh.LanKhamGanNhat,
                lh.LanDatLichGanNhat,
                ISNULL(lh.SoLuotKham, 0) AS SoLuotKham

            FROM dbo.BenhNhan AS bn

            LEFT JOIN dbo.TaiKhoanNguoiDung AS tk
                ON bn.TaiKhoanId = tk.Id

            LEFT JOIN (
                SELECT
                    BenhNhanId,
                    MAX(NgayKham) AS LanKhamGanNhat,
                    MAX(NgayTao) AS LanDatLichGanNhat,
                    COUNT(*) AS SoLuotKham
                FROM dbo.LichHen
                WHERE BenhNhanId IS NOT NULL
                GROUP BY BenhNhanId
            ) AS lh
                ON bn.Id = lh.BenhNhanId

            ORDER BY
                bn.NgayTao DESC,
                bn.Id DESC
        """)

        results = []
        today = date.today()

        for row in cursor.fetchall():
            age = None

            if row.NgaySinh:
                age = today.year - row.NgaySinh.year

                if (today.month, today.day) < (
                    row.NgaySinh.month,
                    row.NgaySinh.day
                ):
                    age -= 1

            code = f"BN-{row.BenhNhanId:05d}"

            if (
                row.TaiKhoanId is None
                or row.TrangThai == "Hoạt động"
            ):
                status = "Đang hoạt động"
            else:
                status = "Đã khóa"

            results.append({
                "id": code,
                "patient_id": row.BenhNhanId,
                "account_id": row.TaiKhoanId,
                "name": row.HoTen or "",
                "phone": row.SoDienThoai or "",
                "age": age,
                "dob": (
                    row.NgaySinh.strftime("%Y-%m-%d")
                    if row.NgaySinh else ""
                ),
                "email": row.Email or "",
                "last_visit": (
                    row.LanKhamGanNhat.strftime("%Y-%m-%d")
                    if row.LanKhamGanNhat else ""
                ),
                "visits": row.SoLuotKham or 0,
                "status": status
            })

        return results

    finally:
        conn.close()

@app.route("/patients", endpoint="patients")
@admin_required
def patients_page():
    # Giao dien nhan du lieu dong tu /api/patients, khong nhung danh sach mau.
    return render_template(
        "patients.html",
        patients=[],
        today_long=date.today().strftime("%A, %d/%m/%Y"),
        today=date.today().strftime("%d/%m/%Y"),
        admin_username=session.get("admin_username", "admin"),
        active_page="patients"
    )


@app.get("/api/patients")
@admin_required
def patients_api():
    try:
        patients = get_patients_from_db()
        return jsonify({
            "success": True,
            "count": len(patients),
            "patients": patients
        })
    except Exception:
        app.logger.exception("Loi doc danh sach benh nhan tu SQL Server")
        return jsonify({
            "success": False,
            "message": "Khong the tai benh nhan tu SQL Server."
        }), 500


# ==================================================
# ADMIN - THEM HO SO BENH NHAN KHONG CAN TAI KHOAN
# ==================================================

@app.post("/api/patients/profile")
@admin_required
def create_patient_profile():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "message": "Dữ liệu không hợp lệ."
        }), 400

    name = str(data.get("name") or "").strip()
    phone = str(data.get("phone") or "").strip()
    dob = str(data.get("dob") or "").strip()
    gender = str(data.get("gender") or "").strip()
    address = str(data.get("address") or "").strip()
    history = str(data.get("history") or "").strip()

    # Kiem tra thong tin bat buoc
    if not name or not phone:
        return jsonify({
            "success": False,
            "message": "Vui lòng nhập họ tên và số điện thoại."
        }), 400

    if len(name) > 150:
        return jsonify({
            "success": False,
            "message": "Họ tên không được vượt quá 150 ký tự."
        }), 400

    # Chuan hoa so dien thoai
    phone = re.sub(r"[\s().-]", "", phone)

    if not re.fullmatch(r"\+?[0-9]{9,15}", phone):
        return jsonify({
            "success": False,
            "message": "Số điện thoại không hợp lệ."
        }), 400

    # Kiem tra ngay sinh
    try:
        birth_date = date.fromisoformat(dob) if dob else None

        if birth_date and birth_date > date.today():
            raise ValueError("future birth date")

    except ValueError:
        return jsonify({
            "success": False,
            "message": "Ngày sinh không hợp lệ."
        }), 400

    # Kiem tra gioi tinh
    if gender not in ("", "Nam", "Nữ", "Khác"):
        return jsonify({
            "success": False,
            "message": "Giới tính không hợp lệ."
        }), 400

    if len(address) > 500:
        return jsonify({
            "success": False,
            "message": "Địa chỉ không được vượt quá 500 ký tự."
        }), 400

    if len(history) > 5000:
        return jsonify({
            "success": False,
            "message": "Tiền sử bệnh không được vượt quá 5000 ký tự."
        }), 400

    conn = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Tao ho so benh nhan doc lap
        # Khong tao tai khoan dang nhap
        # Cho phep trung so dien thoai

        cursor.execute("""
            INSERT INTO dbo.BenhNhan
            (
                HoTen,
                SoDienThoai,
                NgaySinh,
                GioiTinh,
                DiaChi,
                TienSuBenh,
                TaiKhoanId
            )
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?, ?, ?, ?, NULL)
        """, (
            name,
            phone,
            birth_date,
            gender or None,
            address or None,
            history or None
        ))

        patient_id = cursor.fetchone()[0]

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Thêm bệnh nhân thành công.",
            "patient": {
                "id": f"BN-{patient_id:05d}",
                "patient_id": patient_id,
                "account_id": None,
                "name": name,
                "phone": phone
            }
        }), 201

    except Exception:
        if conn:
            conn.rollback()

        app.logger.exception(
            "Loi tao ho so benh nhan"
        )

        return jsonify({
            "success": False,
            "message": "Không thể lưu hồ sơ bệnh nhân."
        }), 500

    finally:
        if conn:
            conn.close()


@app.post("/api/patients")
@admin_required
def create_patient():
    """Tao tai khoan benh nhan THAT trong SQL Server, khong luu RAM.

    Yeu cau Admin nhap mat khau du 8 ky tu; khong tao tai khoan voi
    mat khau mac dinh hay mat khau khong ai biet.
    """
    data = request.get_json(silent=True) or request.form
    name = str(data.get("name", "")).strip()
    phone = str(data.get("phone", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    dob = str(data.get("dob", "")).strip()
    password = str(data.get("password", ""))

    if not name or not phone or not password:
        return jsonify({
            "success": False,
            "message": "Can nhap ho ten, so dien thoai va mat khau."
        }), 400
    if len(password) < 8:
        return jsonify({
            "success": False,
            "message": "Mat khau phai co it nhat 8 ky tu."
        }), 400
    if len(name) > 150 or not re.fullmatch(r"[0-9+() .-]{9,20}", phone):
        return jsonify({
            "success": False,
            "message": "Ho ten hoac so dien thoai khong hop le."
        }), 400
    if email and (len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)):
        return jsonify({
            "success": False,
            "message": "Email khong hop le."
        }), 400
    try:
        birth_date = date.fromisoformat(dob) if dob else None
        if birth_date and birth_date > date.today():
            raise ValueError("future birth date")
    except ValueError:
        return jsonify({
            "success": False,
            "message": "Ngay sinh khong hop le."
        }), 400

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT Id FROM dbo.TaiKhoanNguoiDung
            WHERE SoDienThoai = ? OR (? <> '' AND Email = ?)
        """, (phone, email, email))
        if cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "So dien thoai hoac email da duoc dang ky."
            }), 409

        cursor.execute("""
            INSERT INTO dbo.TaiKhoanNguoiDung
                (HoTen, SoDienThoai, Email, NgaySinh, MatKhauHash, TrangThai)
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?, ?, ?, N'Hoạt động')
        """, (
            name, phone, email or None, birth_date,
            generate_password_hash(password)
        ))
        account_id = cursor.fetchone()[0]

        cursor.execute("""
            INSERT INTO dbo.BenhNhan
                (HoTen, SoDienThoai, NgaySinh, TaiKhoanId)
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?, ?)
        """, (name, phone, birth_date, account_id))

        patient_id = cursor.fetchone()[0]

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Đã tạo bệnh nhân trong SQL Server.",
            "patient": {
                "id": f"BN-{patient_id:05d}",
                "patient_id": patient_id,
                "account_id": account_id,
                "name": name,
                "phone": phone
            }
        }), 201
    except Exception:
        if conn:
            conn.rollback()
        app.logger.exception("Loi them benh nhan vao SQL Server")
        return jsonify({
            "success": False,
            "message": "Khong the luu benh nhan vao SQL Server."
        }), 500
    finally:
        if conn:
            conn.close()


# =====================================================
# 12. KIEM TRA KET NOI SQL SERVER
# =====================================================

@app.route("/test-db")
@admin_required
def test_db():
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT DB_NAME()")
        database_name = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM dbo.LichHen")
        appointment_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM dbo.BacSi")
        doctor_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM dbo.LichLamViec")
        shift_count = cursor.fetchone()[0]

        return jsonify({
            "success": True,
            "message": "Kết nối SQL Server thành công",
            "database": database_name,
            "appointments": appointment_count,
            "doctors": doctor_count,
            "work_shifts": shift_count
        })
    except Exception as e:
        app.logger.exception("Lỗi kiểm tra SQL Server")
        return jsonify({
            "success": False,
            "message": str(e)
        }), 500
    finally:
        if conn:
            conn.close()


# =====================================================
# 13. API LICH SU KHAM BENH
# =====================================================

@app.get("/api/my-appointments")
def my_appointments_api():
    return jsonify(
        success=False,
        message="API này không còn được hỗ trợ tại phân hệ Admin."
    ), 403
# =====================================================
# QUAN LY CHUYEN KHOA VA DICH VU
# =====================================================

@app.route("/chuyen-khoa")
@admin_required
def specialties_page():
    return render_template(
        "chuyen-khoa.html",
        today=date.today().strftime("%d/%m/%Y"),
        admin_username=session.get("admin_username", "admin"),
        active_page="specialties"
    )

@app.get('/api/admin/specialties')
@admin_required
def ck_api_list():
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute('''SELECT ck.Id, ck.TenChuyenKhoa, COALESCE(cfg.PhiKham,250000) AS PhiKham,
            (SELECT COUNT(*) FROM dbo.BacSi b WHERE b.ChuyenKhoaId=ck.Id) AS DoctorCount
            FROM dbo.ChuyenKhoa ck LEFT JOIN dbo.CauHinhChuyenKhoa cfg ON cfg.ChuyenKhoaId=ck.Id
            ORDER BY ck.Id''')
        specialties = [{'id':int(r.Id),'name':r.TenChuyenKhoa,'fee':float(r.PhiKham),
                        'doctorCount':int(r.DoctorCount),'services':[]} for r in cur.fetchall()]
        by_id = {x['id']:x for x in specialties}
        cur.execute('''SELECT Id, ChuyenKhoaId, TenDichVu, PhiKham, ThoiLuongPhut, TrangThai
                       FROM dbo.DichVuKham ORDER BY Id''')
        for r in cur.fetchall():
            if r.ChuyenKhoaId in by_id:
                by_id[r.ChuyenKhoaId]['services'].append({
                    'id':int(r.Id), 'code':f'DV-{r.Id:03d}', 'name':r.TenDichVu,
                    'fee':float(r.PhiKham), 'duration':int(r.ThoiLuongPhut),
                    'status':r.TrangThai})
        return jsonify(success=True, data=specialties)
    except Exception:
        app.logger.exception('Lỗi tải danh mục dịch vụ')
        return jsonify(success=False,message='Không thể tải danh mục từ SQL Server.'),500
    finally:
        conn.close()

@app.post('/api/admin/specialties')
@admin_required
def ck_api_create_specialty():
    body=request.get_json(silent=True) or {}
    name=str(body.get('name') or '').strip()
    try: fee=float(body.get('fee'))
    except (TypeError,ValueError): fee=-1
    if not name or len(name)>120 or not 0<=fee<=100000000:
        return jsonify(success=False,message='Tên hoặc phí chuyên khoa không hợp lệ.'),400
    conn=get_db_connection()
    try:
        cur=conn.cursor()
        cur.execute('SELECT Id FROM dbo.ChuyenKhoa WHERE TenChuyenKhoa=?',(name,))
        if cur.fetchone(): return jsonify(success=False,message='Chuyên khoa đã tồn tại.'),409
        cur.execute('INSERT INTO dbo.ChuyenKhoa(TenChuyenKhoa) OUTPUT INSERTED.Id VALUES (?)',(name,))
        new_id=int(cur.fetchone()[0])
        cur.execute('INSERT INTO dbo.CauHinhChuyenKhoa(ChuyenKhoaId,PhiKham) VALUES (?,?)',(new_id,fee))
        conn.commit()
        return jsonify(success=True,id=new_id),201
    except Exception:
        conn.rollback(); app.logger.exception('Lỗi tạo chuyên khoa')
        return jsonify(success=False,message='Không tạo được chuyên khoa; kiểm tra cấu trúc bảng ChuyenKhoa.'),500
    finally: conn.close()

@app.put('/api/admin/specialties/<int:specialty_id>')
@admin_required
def ck_api_update_specialty(specialty_id):
    body=request.get_json(silent=True) or {}
    name=str(body.get('name') or '').strip()
    try: fee=float(body.get('fee'))
    except (TypeError,ValueError): fee=-1
    if not name or len(name)>120 or not 0<=fee<=100000000:
        return jsonify(success=False,message='Tên hoặc phí chuyên khoa không hợp lệ.'),400
    conn=get_db_connection()
    try:
        cur=conn.cursor()
        cur.execute('SELECT Id FROM dbo.ChuyenKhoa WHERE Id=?',(specialty_id,))
        if not cur.fetchone(): return jsonify(success=False,message='Không thấy chuyên khoa.'),404
        cur.execute('SELECT Id FROM dbo.ChuyenKhoa WHERE TenChuyenKhoa=? AND Id<>?',(name,specialty_id))
        if cur.fetchone(): return jsonify(success=False,message='Tên chuyên khoa bị trùng.'),409
        cur.execute('UPDATE dbo.ChuyenKhoa SET TenChuyenKhoa=? WHERE Id=?',(name,specialty_id))
        cur.execute('''UPDATE dbo.CauHinhChuyenKhoa SET PhiKham=? WHERE ChuyenKhoaId=?;
                       IF @@ROWCOUNT=0 INSERT INTO dbo.CauHinhChuyenKhoa(ChuyenKhoaId,PhiKham) VALUES (?,?)''',
                    (fee,specialty_id,specialty_id,fee))
        conn.commit()
        return jsonify(success=True)
    except Exception:
        conn.rollback(); app.logger.exception('Lỗi sửa chuyên khoa')
        return jsonify(success=False,message='Không sửa được chuyên khoa.'),500
    finally: conn.close()

def ck_validate_service(body):
    name=str(body.get('name') or '').strip()
    try: fee=float(body.get('fee')); duration=int(body.get('duration'))
    except (ValueError,TypeError): return None
    status=body.get('status')
    if not name or len(name)>120 or not 0<fee<=100000000 or duration not in (15,20,30,45,60) or status not in ('active','paused'):
        return None
    return name,fee,duration,status

@app.post('/api/admin/specialties/<int:specialty_id>/services')
@admin_required
def ck_api_create_service(specialty_id):
    values=ck_validate_service(request.get_json(silent=True) or {})
    if not values: return jsonify(success=False,message='Thông tin dịch vụ không hợp lệ.'),400
    conn=get_db_connection()
    try:
        cur=conn.cursor()
        cur.execute('SELECT Id FROM dbo.ChuyenKhoa WHERE Id=?',(specialty_id,))
        if not cur.fetchone(): return jsonify(success=False,message='Không thấy chuyên khoa.'),404
        cur.execute('''INSERT INTO dbo.DichVuKham(ChuyenKhoaId,TenDichVu,PhiKham,ThoiLuongPhut,TrangThai)
                       OUTPUT INSERTED.Id VALUES (?,?,?,?,?)''',(specialty_id,*values))
        new_id=int(cur.fetchone()[0]); conn.commit()
        return jsonify(success=True,id=new_id),201
    except Exception:
        conn.rollback(); app.logger.exception('Lỗi tạo dịch vụ')
        return jsonify(success=False,message='Không lưu được dịch vụ vào SQL Server.'),500
    finally: conn.close()

@app.put('/api/admin/services/<int:service_id>')
@admin_required
def ck_api_update_service(service_id):
    values=ck_validate_service(request.get_json(silent=True) or {})
    if not values: return jsonify(success=False,message='Thông tin dịch vụ không hợp lệ.'),400
    conn=get_db_connection()
    try:
        cur=conn.cursor()
        cur.execute('''UPDATE dbo.DichVuKham SET TenDichVu=?,PhiKham=?,ThoiLuongPhut=?,TrangThai=?,
                       NgayCapNhat=SYSDATETIME() WHERE Id=?''',(*values,service_id))
        if cur.rowcount==0: return jsonify(success=False,message='Không thấy dịch vụ.'),404
        conn.commit(); return jsonify(success=True)
    except Exception:
        conn.rollback(); app.logger.exception('Lỗi sửa dịch vụ')
        return jsonify(success=False,message='Không sửa được dịch vụ.'),500
    finally: conn.close()


# =====================================================
# 15. DANG NHAP LE TAN - PHIEN RIENG, KHONG DUNG QUYEN ADMIN
# =====================================================
# Chỉ dành cho UI Lễ tân; chưa cho phép thao tác dữ liệu thật tại quầy.
# Không dùng session["admin_logged_in"] hay tài khoản Admin để xác thực Lễ tân.
# Cookie Lễ tân có tên/đường dẫn riêng nên không ghi đè phiên Admin.

RECEPTION_COOKIE_NAME = "medicare_reception_session"
RECEPTION_COOKIE_MAX_AGE = 8 * 60 * 60
_reception_auth_signer = URLSafeTimedSerializer(
    app.secret_key, salt="medicare-reception-auth-v1"
)
_reception_csrf_signer = URLSafeTimedSerializer(
    app.secret_key, salt="medicare-reception-logout-v1"
)
_reception_login_lock = threading.Lock()
_reception_login_attempts = {}


def _reception_rate_allowed(ip):
    """Giới hạn số lần đăng nhập thử; chỉ phù hợp demo 1 process."""
    now = datetime.now().timestamp()
    with _reception_login_lock:
        if len(_reception_login_attempts) > 1000:
            for key, values in list(_reception_login_attempts.items()):
                if not values or values[-1] < now - 300:
                    _reception_login_attempts.pop(key, None)
        values = _reception_login_attempts.setdefault(ip, [])
        values[:] = [t for t in values if now - t < 300]
        if len(values) >= 8:
            return False
        values.append(now)
        return True


def _current_receptionist():
    """Xác thực cookie đã ký và kiểm tra tài khoản còn hoạt động trong SQL."""
    token = request.cookies.get(RECEPTION_COOKIE_NAME)
    if not token:
        return None
    try:
        info = _reception_auth_signer.loads(token, max_age=RECEPTION_COOKIE_MAX_AGE)
        if not isinstance(info, dict) or info.get("purpose") != "receptionist":
            return None
        account_id = int(info.get("id"))
        version = int(info.get("version"))
        if account_id <= 0:
            return None
    except (BadSignature, SignatureExpired, TypeError, ValueError, KeyError):
        return None

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT Id, TenDangNhap, HoTen, TrangThai, PhienBan
            FROM dbo.TaiKhoanLeTan WHERE Id = ?
        """, (account_id,))
        row = cursor.fetchone()
        if not row or not bool(row.TrangThai) or int(row.PhienBan) != version:
            return None
        return {"id": int(row.Id), "username": row.TenDangNhap, "name": row.HoTen}
    except Exception:
        app.logger.exception("Không xác thực được tài khoản Lễ tân")
        return None
    finally:
        if conn:
            conn.close()


def receptionist_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        user = _current_receptionist()
        if not user:
            if request.path.startswith("/le-tan/api/"):
                return jsonify(success=False, message="Bạn cần đăng nhập Lễ tân."), 401
            return redirect(url_for("receptionist_login", next=request.path))
        g.receptionist = user
        return view(*args, **kwargs)
    return wrapped_view


def _safe_reception_next(path):
    # Chỉ được chuyển tới chính khu vực Lễ tân, tránh open redirect.
    if path == "/le-tan" or (path.startswith("/le-tan/") and not path.startswith("//")):
        if path not in ("/le-tan/login", "/le-tan/logout"):
            return path
    return url_for("receptionist_dashboard")


@app.route("/le-tan/login", methods=["GET", "POST"])
def receptionist_login():
    next_url = _safe_reception_next(str(request.values.get("next") or ""))
    if request.method == "GET" and _current_receptionist():
        return redirect(next_url)

    error = None
    if request.method == "POST":
        username = str(request.form.get("username") or "").strip()
        password = str(request.form.get("password") or "")
        if not username or not password or len(username) > 100 or len(password) > 200:
            error = "Vui lòng nhập đúng tên đăng nhập và mật khẩu."
        elif not _reception_rate_allowed(request.remote_addr or "unknown"):
            error = "Đăng nhập quá nhiều lần. Vui lòng thử lại sau 5 phút."
        else:
            conn = None
            try:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT Id, HoTen, MatKhauHash, TrangThai, PhienBan
                    FROM dbo.TaiKhoanLeTan WHERE TenDangNhap = ?
                """, (username,))
                account = cursor.fetchone()
                if (account and bool(account.TrangThai)
                        and check_password_hash(account.MatKhauHash, password)):
                    token = _reception_auth_signer.dumps({
                        "purpose": "receptionist",
                        "id": int(account.Id),
                        "version": int(account.PhienBan)
                    })
                    response = make_response(redirect(next_url))
                    response.set_cookie(
                        RECEPTION_COOKIE_NAME, token,
                        max_age=RECEPTION_COOKIE_MAX_AGE,
                        httponly=True, samesite="Lax",
                        secure=request.is_secure,
                        path="/le-tan"
                    )
                    return response
                error = "Tên đăng nhập hoặc mật khẩu không đúng, hoặc tài khoản bị khóa."
            except Exception:
                app.logger.exception("Lỗi đăng nhập Lễ tân")
                error = "Không thể đăng nhập. Kiểm tra kết nối SQL và bảng TaiKhoanLeTan."
            finally:
                if conn:
                    conn.close()
    return render_template("le-tan-login.html", error=error, next_url=next_url)


@app.get("/le-tan")
@receptionist_required
def receptionist_dashboard():
    csrf = _reception_csrf_signer.dumps({"purpose": "logout", "id": g.receptionist["id"]})
    api_csrf = _reception_csrf_signer.dumps({"purpose": "api", "id": g.receptionist["id"]})
    return render_template(
        "le-tan.html",
        receptionist_name=g.receptionist["name"],
        receptionist_username=g.receptionist["username"],
        receptionist_logout_csrf=csrf,
        receptionist_api_csrf=api_csrf
    )


@app.get("/le-tan/api/me")
@receptionist_required
def receptionist_profile():
    return jsonify(success=True, role="receptionist", user=g.receptionist)


@app.post("/le-tan/logout")
@receptionist_required
def receptionist_logout():
    token = str(request.form.get("csrf") or "")
    try:
        info = _reception_csrf_signer.loads(token, max_age=RECEPTION_COOKIE_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return jsonify(success=False, message="Phiên xác nhận không hợp lệ."), 403
    if info.get("purpose") != "logout" or info.get("id") != g.receptionist["id"]:
        return jsonify(success=False, message="Không đủ quyền đăng xuất phiên này."), 403
    response = make_response(redirect(url_for("receptionist_login")))
    response.delete_cookie(RECEPTION_COOKIE_NAME, path="/le-tan")
    return response


# =====================================================
# 16. API LE TAN - CHI READ + DAT LICH + XAC NHAN + CHECK-IN
# Phai nam trong cung app.py, SAU receptionist_required va TRUOC app.run.
# KHONG co endpoint HUY/DUYET HUY cho Le tan.
# =====================================================

RECEPTION_MAX_ACTIVE_BOOKINGS = max(1, min(10, int(os.getenv("MEDICARE_MAX_ACTIVE_BOOKINGS", "3"))))


def _reception_json(data, code=200):
    response = make_response(jsonify(data), code)
    response.headers["Cache-Control"] = "no-store"
    return response


def _reception_write_allowed():
    """Chống form/cross-site submit bằng token ký, gắn với tài khoản hiện tại."""
    token = request.headers.get("X-Reception-CSRF", "")
    try:
        info = _reception_csrf_signer.loads(token, max_age=RECEPTION_COOKIE_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return False
    return (info.get("purpose") == "api"
            and info.get("id") == g.receptionist["id"])


def _reception_phone_key(value):
    digits = re.sub(r"\D", "", str(value or ""))
    if digits.startswith("84") and len(digits) == 11:
        return "0" + digits[2:]
    return digits


def _reception_status(value, checked=False):
    status = (value or "Chờ xác nhận").strip()
    statuses = {
        "Chờ xác nhận": "pending",
        "Đã xác nhận": "confirmed",
        "Đang khám": "inprogress",
        "Đã hoàn tất": "completed",
        "Đã khám": "completed",
        "Đã hủy": "cancelled",
        "Không đến": "noshow",
        "Đã check-in": "checkedin"
    }
    state = statuses.get(status, "unknown")
    # Lưu check-in riêng; chỉ hiển thị đã check-in khi trạng thái gốc vẫn là đã xác nhận.
    return "checkedin" if checked and state == "confirmed" else state


def _reception_catalog(cursor):
    cursor.execute("""
        SELECT Id, HoTen, ChuyenKhoaId, PhongKham
        FROM dbo.BacSi WHERE TrangThai = 1 ORDER BY HoTen
    """)
    doctors = [dict(id=int(r[0]), name=r[1] or "", specialty_id=int(r[2]),
                    room=r[3] or "") for r in cursor.fetchall()]
    cursor.execute("SELECT Id, TenChuyenKhoa FROM dbo.ChuyenKhoa ORDER BY TenChuyenKhoa")
    specialties = [dict(id=int(r[0]), name=r[1] or "") for r in cursor.fetchall()]
    spec_by_id = {s["id"]: s["name"] for s in specialties}
    for d in doctors:
        d["specialty"] = spec_by_id.get(d["specialty_id"], "")

    cursor.execute("""
        SELECT dv.Id, dv.ChuyenKhoaId, dv.TenDichVu, dv.PhiKham,
               dv.ThoiLuongPhut, pc.BacSiId
        FROM dbo.DichVuKham dv
        INNER JOIN dbo.BacSiDichVu pc ON pc.DichVuId = dv.Id
        INNER JOIN dbo.BacSi bs ON bs.Id = pc.BacSiId AND bs.ChuyenKhoaId = dv.ChuyenKhoaId
        WHERE dv.TrangThai = 'active' AND bs.TrangThai = 1
          AND dv.ThoiLuongPhut = 30
        ORDER BY dv.ChuyenKhoaId, dv.Id, pc.BacSiId
    """)
    service_by_id = {}
    for r in cursor.fetchall():
        sid = int(r[0])
        if sid not in service_by_id:
            service_by_id[sid] = dict(id=sid, specialty_id=int(r[1]),
                specialty=spec_by_id.get(int(r[1]), ""), name=r[2] or "",
                price=float(r[3]), duration=int(r[4]), doctorIds=[])
        service_by_id[sid]["doctorIds"].append(int(r[5]))
    return specialties, doctors, list(service_by_id.values())


def _reception_appointments(cursor):
    # Không trả về chẩn đoán, đơn thuốc hay hồ sơ bệnh án cho Lễ tân.
    cursor.execute("""
        SELECT TOP (1000)
            lh.Id, lh.HoTen, lh.SoDienThoai, lh.NgayKham, lh.GioKham,
            lh.BacSiId, lh.TrangThai, lh.DichVuId, lh.GiaTaiThoiDiemDat,
            COALESCE(bs.HoTen, lh.BacSi), bs.PhongKham,
            ck.TenChuyenKhoa, dv.TenDichVu, tn.ThoiGianCheckIn,
            lh.BenhNhanId
        FROM dbo.LichHen lh
        LEFT JOIN dbo.BacSi bs ON bs.Id = lh.BacSiId
        LEFT JOIN dbo.ChuyenKhoa ck ON ck.Id = bs.ChuyenKhoaId
        LEFT JOIN dbo.DichVuKham dv ON dv.Id = lh.DichVuId
        LEFT JOIN dbo.TiepNhanLichHen tn ON tn.LichHenId = lh.Id
        ORDER BY lh.Id DESC
    """)
    result = []
    for r in cursor.fetchall():
        checked = r[13] is not None
        result.append(dict(
            id=f"LH-{int(r[0]):06d}", appointment_id=int(r[0]),
            patient=r[1] or "", phone=r[2] or "",
            patient_id=int(r[14]) if r[14] is not None else None,
            patient_code=(
                f"BN-{int(r[14]):05d}"
                if r[14] is not None
                else "Chưa liên kết"
            ),
            date=r[3].strftime("%Y-%m-%d") if r[3] else "",
            time=str(r[4])[:5] if r[4] else "",
            doctorId=int(r[5]) if r[5] is not None else None,
            dbStatus=r[6] or "Chờ xác nhận", status=_reception_status(r[6], checked),
            serviceId=int(r[7]) if r[7] is not None else None,
            fee=float(r[8]) if r[8] is not None else None,
            doctorName=r[9] or "", room=r[10] or "",
            specialty=r[11] or "", serviceName=r[12] or "",
            checkedIn=checked,
            checkInAt=r[13].isoformat() if checked else None
        ))
    return result


def _reception_shift_slots(cursor, doctor_id, exam_date):
    cursor.execute("""
        SELECT Id, GioBatDau, GioKetThuc, SoLuongToiDa
        FROM dbo.LichLamViec
        WHERE BacSiId=? AND NgayLamViec=? AND TrangThai=1
        ORDER BY GioBatDau
    """, (doctor_id, exam_date))
    shifts = cursor.fetchall()
    cursor.execute("""
        SELECT GioKham FROM dbo.LichHen
        WHERE BacSiId=? AND NgayKham=?
          AND (TrangThai IS NULL OR TrangThai <> N'Đã hủy')
    """, (doctor_id, exam_date))
    booked = []
    for row in cursor.fetchall():
        try:
            booked.append(datetime.combine(exam_date, time.fromisoformat(str(row[0])[:8])))
        except ValueError:
            continue
    result = {}
    now = datetime.now()
    duration = timedelta(minutes=30)
    for s in shifts:
        start = datetime.combine(exam_date, time.fromisoformat(str(s[1])[:8]))
        end = datetime.combine(exam_date, time.fromisoformat(str(s[2])[:8]))
        capacity = int(s[3] or 0)
        shift_booked = sum(1 for b in booked if start <= b < end)
        current = start
        while current + duration <= end:
            key = current.strftime("%H:%M")
            overlap = any(current < b + duration and b < current + duration for b in booked)
            available = current > now and not overlap and shift_booked < capacity
            result[key] = result.get(key, False) or available
            current += duration
    return [{"time": k, "available": result[k],
             "end": (datetime.combine(exam_date, time.fromisoformat(k)) + duration).strftime("%H:%M")}
            for k in sorted(result)]


@app.get("/le-tan/api/bootstrap")
@receptionist_required
def receptionist_bootstrap():
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        specialties, doctors, services = _reception_catalog(cursor)
        appointments = _reception_appointments(cursor)
        return _reception_json({"success": True, "specialties": specialties,
            "doctors": doctors, "services": services, "appointments": appointments,
            "limited_to": 1000, "max_active_bookings": RECEPTION_MAX_ACTIVE_BOOKINGS})
    except Exception:
        app.logger.exception("Lễ tân: không tải được dữ liệu SQL")
        return _reception_json({"success": False,
            "message": "Không tải được dữ liệu. Kiểm tra SQL và bảng TiepNhanLichHen."}, 500)
    finally:
        if conn:
            conn.close()


@app.get("/le-tan/api/slots")
@receptionist_required
def receptionist_slots():
    try:
        doctor_id = int(request.args.get("doctor_id", ""))
        exam_date = date.fromisoformat(request.args.get("date", ""))
        if doctor_id <= 0:
            raise ValueError()
    except (ValueError, TypeError):
        return _reception_json({"success": False, "message": "Ngày hoặc bác sĩ không hợp lệ."}, 400)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM dbo.BacSi WHERE Id=? AND TrangThai=1", (doctor_id,))
        if cursor.fetchone() is None:
            return _reception_json({"success": False, "message": "Bác sĩ không hoạt động."}, 400)
        return _reception_json({"success": True,
            "slots": _reception_shift_slots(cursor, doctor_id, exam_date)})
    except Exception:
        app.logger.exception("Lễ tân: không tải được khung giờ")
        return _reception_json({"success": False, "message": "Không tải được giờ khám từ SQL."}, 500)
    finally:
        if conn:
            conn.close()


@app.get("/le-tan/api/schedule")
@receptionist_required
def receptionist_schedule():
    try:
        exam_date = date.fromisoformat(request.args.get("date", ""))
    except (ValueError, TypeError):
        return _reception_json({"success": False, "message": "Ngày không hợp lệ."}, 400)
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT llv.Id, llv.BacSiId, llv.GioBatDau, llv.GioKetThuc,
                   llv.SoLuongToiDa, bs.HoTen, bs.PhongKham, ck.TenChuyenKhoa
            FROM dbo.LichLamViec llv
            INNER JOIN dbo.BacSi bs ON bs.Id=llv.BacSiId AND bs.TrangThai=1
            LEFT JOIN dbo.ChuyenKhoa ck ON ck.Id=bs.ChuyenKhoaId
            WHERE llv.NgayLamViec=? AND llv.TrangThai=1
            ORDER BY llv.GioBatDau, bs.HoTen
        """, (exam_date,))
        shifts = cur.fetchall()
        cur.execute("""
            SELECT BacSiId, GioKham FROM dbo.LichHen
            WHERE NgayKham=? AND (TrangThai IS NULL OR TrangThai <> N'Đã hủy')
        """, (exam_date,))
        appts = [(int(r[0]), time.fromisoformat(str(r[1])[:8])) for r in cur.fetchall() if r[0] is not None and r[1] is not None]
        data = []
        for s in shifts:
            start = time.fromisoformat(str(s[2])[:8])
            end = time.fromisoformat(str(s[3])[:8])
            booked = sum(1 for d, t in appts if d == int(s[1]) and start <= t < end)
            data.append(dict(id=int(s[0]), doctor_id=int(s[1]),
                start=str(s[2])[:5], end=str(s[3])[:5],
                capacity=int(s[4] or 0), booked=booked,
                doctor=s[5] or "", room=s[6] or "", specialty=s[7] or ""))
        return _reception_json({"success": True, "shifts": data})
    except Exception:
        app.logger.exception("Lễ tân: lỗi xem lịch bác sĩ")
        return _reception_json({"success": False, "message": "Không tải được ca làm việc."}, 500)
    finally:
        if conn:
            conn.close()
@app.get("/le-tan/api/patients")
@receptionist_required
def receptionist_patients_api():
    try:
        patients = get_patients_from_db()

        results = [
            {
                "id": p["id"],
                "patient_id": p["patient_id"],
                "name": p["name"],
                "phone": p["phone"],
                "dob": p["dob"]
            }
            for p in patients
        ]

        return _reception_json({
            "success": True,
            "count": len(results),
            "patients": results
        })

    except Exception:
        app.logger.exception("Lễ tân: lỗi tải danh sách bệnh nhân")

        return _reception_json({
            "success": False,
            "message": "Không thể tải danh sách bệnh nhân."
        }, 500)

@app.post("/le-tan/api/appointments")
@receptionist_required
def receptionist_create_appointment():
    return retry_booking(_receptionist_create_appointment_once)


def _receptionist_create_appointment_once():
    if not _reception_write_allowed():
        return _reception_json({"success": False, "message": "Phiên bảo mật không hợp lệ. Tải lại trang."}, 403)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _reception_json({"success": False, "message": "Yêu cầu phải là JSON."}, 400)
    patient = str(data.get("patient") or "").strip()
    phone = _reception_phone_key(data.get("phone"))
    note = str(data.get("note") or "").strip()

    raw_patient_id = data.get("patient_id")
    selected_patient_id = None

    try:
        if raw_patient_id not in (None, ""):
            selected_patient_id = int(raw_patient_id)

            if selected_patient_id <= 0:
                raise ValueError()

    except (ValueError, TypeError):
        return _reception_json({
            "success": False,
            "message": "Mã bệnh nhân không hợp lệ."
        }, 400)
    try:
        doctor_id = int(data.get("doctor_id"))
        service_id = int(data.get("service_id"))
        exam_date = date.fromisoformat(str(data.get("date")))
        exam_time = time.fromisoformat(str(data.get("time")))
    except (ValueError, TypeError):
        return _reception_json({"success": False, "message": "Thiếu dịch vụ, bác sĩ, ngày hoặc giờ."}, 400)
    if (not 2 <= len(patient) <= 150 or not re.fullmatch(r"0\d{9}", phone)
            or len(note) > 1000 or doctor_id <= 0 or service_id <= 0):
        return _reception_json({"success": False, "message": "Thông tin bệnh nhân hoặc số điện thoại không hợp lệ."}, 400)
    if (exam_time.second or exam_time.microsecond or exam_time.minute not in (0, 30)
            or datetime.combine(exam_date, exam_time) <= datetime.now()):
        return _reception_json({"success": False, "message": "Giờ khám phải là khung 30 phút trong tương lai."}, 400)
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        cur.execute("""
            SELECT bs.HoTen, dv.TenDichVu, dv.PhiKham, dv.ThoiLuongPhut
            FROM dbo.BacSi bs
            INNER JOIN dbo.BacSiDichVu pc ON pc.BacSiId=bs.Id
            INNER JOIN dbo.DichVuKham dv ON dv.Id=pc.DichVuId AND dv.ChuyenKhoaId=bs.ChuyenKhoaId
            WHERE bs.Id=? AND dv.Id=? AND bs.TrangThai=1 AND dv.TrangThai='active'
        """, (doctor_id, service_id))
        info = cur.fetchone()
        if not info or int(info[3]) != 30:
            conn.rollback()
            return _reception_json({"success": False, "message": "Dịch vụ chưa phân công hoặc không hỗ trợ 30 phút."}, 409)

        booked_fee = info[2]

        if booked_fee is None or booked_fee < 0:
            conn.rollback()
            return _reception_json({
                "success": False,
                "message": "Dịch vụ chưa có giá khám hợp lệ."
            }, 400)


        # Khóa theo bác sĩ/ngày và người bệnh; cùng các yêu cầu ghi từ Lễ tân/Admin.
        locks = sorted((f"MediCare:booking:{doctor_id}:{exam_date.isoformat()}",
                        f"MediCare:patient:{phone}:{patient.casefold()}"))
        for resource in locks:
            cur.execute("""
                SET NOCOUNT ON;
                DECLARE @result int;
                EXEC @result = sp_getapplock @Resource=?, @LockMode='Exclusive',
                    @LockOwner='Transaction', @LockTimeout=10000;
                SELECT @result;
            """, (resource,))
            if cur.fetchone()[0] < 0:
                conn.rollback()
                return _reception_json({"success": False, "message": "Đang có yêu cầu đặt lịch khác. Thử lại."}, 409)

        slot = next((s for s in _reception_shift_slots(cur, doctor_id, exam_date)
                     if s["time"] == exam_time.strftime("%H:%M")), None)
        if not slot or not slot["available"]:
            conn.rollback()
            return _reception_json({"success": False, "message": "Khung giờ hết chỗ hoặc ca đã đạt giới hạn."}, 409)

        
                # Xác định mã bệnh nhân khi đặt lịch tại quầy
        if selected_patient_id is not None:

            # Trường hợp lễ tân chọn hồ sơ có sẵn
            cur.execute("""
                SELECT Id, HoTen, SoDienThoai
                FROM dbo.BenhNhan WITH (UPDLOCK, HOLDLOCK)
                WHERE Id = ?
            """, (selected_patient_id,))

            selected_patient = cur.fetchone()

            if selected_patient is None:
                conn.rollback()
                return _reception_json({
                    "success": False,
                    "message": "Không tìm thấy hồ sơ bệnh nhân."
                }, 404)

            # Kiểm tra thông tin có khớp hồ sơ đã chọn
            db_name = str(selected_patient[1] or "").strip()
            db_phone = _reception_phone_key(selected_patient[2])

            if (
                patient.casefold() != db_name.casefold()
                or phone != db_phone
            ):
                conn.rollback()
                return _reception_json({
                    "success": False,
                    "message": "Thông tin không khớp với mã bệnh nhân đã chọn."
                }, 409)

            benh_nhan_id = int(selected_patient[0])

            # Sử dụng thông tin chính thức từ SQL Server
            patient = db_name
            phone = db_phone

        else:

            # Trường hợp nhập thông tin thủ công
            phone_plus84 = "84" + phone[1:]

            cur.execute("""
                SELECT Id
                FROM dbo.BenhNhan WITH (UPDLOCK, HOLDLOCK)
                WHERE LOWER(LTRIM(RTRIM(HoTen))) = LOWER(?)
                  AND REPLACE(REPLACE(REPLACE(REPLACE(
                      SoDienThoai, ' ', ''), '-', ''), '.', ''), '+', '')
                      IN (?, ?)
            """, (patient, phone, phone_plus84))

            matched_patients = cur.fetchall()

            if len(matched_patients) > 1:
                conn.rollback()
                return _reception_json({
                    "success": False,
                    "message": "Có nhiều hồ sơ trùng thông tin. Vui lòng chọn đúng mã bệnh nhân."
                }, 409)

            if len(matched_patients) == 1:

                # Sử dụng lại hồ sơ đã có
                benh_nhan_id = int(matched_patients[0][0])

            else:

                # Tạo hồ sơ bệnh nhân mới
                cur.execute("""
                    INSERT INTO dbo.BenhNhan
                        (HoTen, SoDienThoai, TaiKhoanId)
                    OUTPUT INSERTED.Id
                    VALUES (?, ?, NULL)
                """, (patient, phone))

                benh_nhan_id = int(cur.fetchone()[0])
        # Kiểm tra số lịch đang giữ theo mã bệnh nhân
        cur.execute("""
            SELECT COUNT(*)
            FROM dbo.LichHen WITH (UPDLOCK, HOLDLOCK)
            WHERE BenhNhanId = ?
              AND (
                  NgayKham > CAST(GETDATE() AS DATE)
                  OR (
                      NgayKham = CAST(GETDATE() AS DATE)
                      AND CAST(GioKham AS time) >
                          CAST(GETDATE() AS time)
                  )
              )
              AND (
                  TrangThai IS NULL
                  OR TrangThai NOT IN (
                      N'Đã hủy',
                      N'Đã hoàn tất',
                      N'Đã khám',
                      N'Không đến'
                  )
              )
        """, (benh_nhan_id,))

        if int(cur.fetchone()[0]) >= RECEPTION_MAX_ACTIVE_BOOKINGS:
            conn.rollback()
            return _reception_json({
                "success": False,
                "message": f"Người bệnh đang giữ tối đa {RECEPTION_MAX_ACTIVE_BOOKINGS} lịch sắp tới."
            }, 409)



        # Kiểm tra lần cuối với khóa range; không tính lịch đã hủy.
        cur.execute("""
            SELECT COUNT(*) FROM dbo.LichHen WITH (UPDLOCK, HOLDLOCK)
            WHERE BacSiId=? AND NgayKham=?
              AND CAST(GioKham AS time) >= CAST(? AS time)
              AND CAST(GioKham AS time) < DATEADD(minute, 30, CAST(? AS time))
              AND (TrangThai IS NULL OR TrangThai <> N'Đã hủy')
        """, (doctor_id, exam_date, exam_time.strftime("%H:%M"), exam_time.strftime("%H:%M")))
        if int(cur.fetchone()[0]) > 0:
            conn.rollback()
            return _reception_json({"success": False, "message": "Bác sĩ đã có bệnh nhân tại giờ này."}, 409)

        
        # Lưu lịch hẹn kèm mã bệnh nhân và giá dịch vụ
        cur.execute("""
            INSERT INTO dbo.LichHen
               (HoTen, SoDienThoai, BacSi, BacSiId,
                NgayKham, GioKham, LyDo, TrangThai,
                BenhNhanId, DichVuId, GiaTaiThoiDiemDat)
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?, ?, ?, ?, ?,
                    N'Đã xác nhận', ?, ?, ?)
        """, (
            patient,
            phone,
            info[0],
            doctor_id,
            exam_date,
            exam_time,
            note or None,
            benh_nhan_id,
            service_id,
            booked_fee
        ))

        new_id = int(cur.fetchone()[0])
        conn.commit()

        return _reception_json({
            "success": True,
            "code": f"LH-{new_id:06d}",
            "patient_id": benh_nhan_id,
            "patient_code": f"BN-{benh_nhan_id:05d}",
            "message": "Đã tạo lịch tại quầy và lưu vào SQL Server."
        }, 201)

    except Exception as exc:
        if conn:
            conn.rollback()

        if is_booking_deadlock(exc):
            raise

        app.logger.exception("Lễ tân: lỗi tạo lịch tại quầy")
        return _reception_json({"success": False, "message": "Không lưu được lịch. Xem log Flask và SQL Server."}, 500)
    finally:
        if conn:
            conn.close()


@app.post("/le-tan/api/appointments/<int:appointment_id>/confirm")
@receptionist_required
def receptionist_confirm(appointment_id):
    if not _reception_write_allowed():
        return _reception_json({"success": False, "message": "Phiên bảo mật không hợp lệ."}, 403)
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            UPDATE dbo.LichHen SET TrangThai=N'Đã xác nhận'
            WHERE Id=? AND NgayKham >= CAST(GETDATE() AS date)
              AND (TrangThai IS NULL OR TrangThai=N'Chờ xác nhận')
        """, (appointment_id,))
        if cur.rowcount != 1:
            conn.rollback()
            return _reception_json({"success": False, "message": "Lịch không còn chờ xác nhận."}, 409)
        gui_email_xac_nhan(cur, appointment_id)

        conn.commit()
        return _reception_json({"success": True, "message": "Đã xác nhận lịch thành công."})
    except Exception:
        if conn:
            conn.rollback()
        app.logger.exception("Lễ tân: lỗi xác nhận lịch")
        return _reception_json({"success": False, "message": "Không xác nhận được lịch."}, 500)
    finally:
        if conn:
            conn.close()


@app.post("/le-tan/api/appointments/<int:appointment_id>/checkin")
@receptionist_required
def receptionist_checkin(appointment_id):
    if not _reception_write_allowed():
        return _reception_json({"success": False, "message": "Phiên bảo mật không hợp lệ."}, 403)
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT NgayKham, TrangThai FROM dbo.LichHen WITH (UPDLOCK, HOLDLOCK)
            WHERE Id=?
        """, (appointment_id,))
        row = cur.fetchone()
        if not row or row[0] != date.today() or row[1] != "Đã xác nhận":
            conn.rollback()
            return _reception_json({"success": False,
                "message": "Chỉ check-in lịch đã xác nhận đúng ngày khám."}, 409)
        cur.execute("SELECT 1 FROM dbo.TiepNhanLichHen WITH (UPDLOCK, HOLDLOCK) WHERE LichHenId=?", (appointment_id,))
        if cur.fetchone() is not None:
            conn.rollback()
            return _reception_json({"success": False, "message": "Bệnh nhân đã check-in trước đó."}, 409)
        cur.execute("""
            INSERT INTO dbo.TiepNhanLichHen(LichHenId, LeTanId)
            VALUES (?, ?)
        """, (appointment_id, g.receptionist["id"]))
        conn.commit()
        return _reception_json({"success": True, "message": "Đã ghi nhận check-in trong SQL Server."})
    except Exception:
        if conn:
            conn.rollback()
        app.logger.exception("Lễ tân: lỗi check-in")
        return _reception_json({"success": False,
            "message": "Không check-in được. Kiểm tra bảng TiepNhanLichHen."}, 500)
    finally:
        if conn:
            conn.close()

from email_gia_lap import (
    register_email_gia_lap,
    gui_email_xac_nhan,
    gui_email_khong_den
)
register_email_gia_lap(app, get_db_connection, admin_required)
from huy_lich_admin import register_admin_cancel
register_admin_cancel(app, get_db_connection, admin_required)

# =====================================================
# LE TAN - XEM YEU CAU HUY LICH (CHI DOC)
# =====================================================

@app.get("/le-tan/api/cancel-requests")
@receptionist_required
def receptionist_cancel_requests():
    conn = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT TOP (200)
                y.Id,
                y.LichHenId,
                lh.HoTen,
                lh.BacSi,
                lh.NgayKham,
                lh.GioKham,
                y.LyDo,
                y.TrangThai,
                y.NgayTao,
                y.LyDoXuLy,
                y.NgayXuLy
            FROM dbo.YeuCauHuyLich AS y
            INNER JOIN dbo.LichHen AS lh
                ON lh.Id = y.LichHenId
            ORDER BY
                CASE
                    WHEN y.TrangThai = N'PENDING'
                    THEN 0 ELSE 1
                END,
                y.Id DESC
        """)

        results = []

        for row in cursor.fetchall():
            results.append({
                "id": row[0],
                "code": f"LH-{row[1]:06d}",
                "patient": row[2] or "",
                "doctor": row[3] or "",
                "date": str(row[4])[:10] if row[4] else "",
                "time": str(row[5])[:5] if row[5] else "",
                "reason": row[6] or "",
                "status": row[7],
                "created_at": (
                    row[8].strftime("%d/%m/%Y %H:%M")
                    if row[8] else ""
                ),
                "admin_reason": row[9] or "",
                "processed_at": (
                    row[10].strftime("%d/%m/%Y %H:%M")
                    if row[10] else ""
                )
            })

        return _reception_json({
            "success": True,
            "requests": results
        })

    except Exception:
        app.logger.exception(
            "Lỗi tải yêu cầu hủy bên Lễ tân"
        )

        return _reception_json({
            "success": False,
            "message": "Không tải được yêu cầu hủy lịch."
        }, 500)

    finally:
        if conn:
            conn.close()

# =====================================================
# QUAN LY BENH NHAN KHONG DEN KHAM (NO-SHOW)
# =====================================================

def mark_appointment_noshow(appointment_id):
    conn = None

    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("""
            SET TRANSACTION ISOLATION LEVEL SERIALIZABLE
        """)

        cur.execute("""
            SELECT
                TrangThai,
                CASE
                    WHEN DATEADD(
                        MINUTE, 30,
                        DATEADD(
                            SECOND,
                            DATEDIFF(
                                SECOND,
                                CAST('00:00:00' AS time),
                                TRY_CONVERT(time, GioKham)
                            ),
                            CAST(NgayKham AS datetime2)
                        )
                    ) <= GETDATE()
                    THEN 1
                    ELSE 0
                END AS DaQuaGio
            FROM dbo.LichHen WITH (UPDLOCK, HOLDLOCK)
            WHERE Id = ?
        """, (appointment_id,))

        row = cur.fetchone()

        if not row:
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Không tìm thấy lịch hẹn."
            }), 404

        if row[0] != "Đã xác nhận":
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Chỉ đánh dấu Không đến đối với lịch đã xác nhận."
            }), 409

        if not row[1]:
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Chưa kết thúc khung giờ khám 30 phút."
            }), 409

        cur.execute("""
            SELECT 1
            FROM dbo.TiepNhanLichHen
                WITH (UPDLOCK, HOLDLOCK)
            WHERE LichHenId = ?
        """, (appointment_id,))

        if cur.fetchone():
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Bệnh nhân đã check-in, không thể đánh dấu Không đến."
            }), 409

        cur.execute("""
            SELECT 1
            FROM dbo.YeuCauHuyLich
                WITH (UPDLOCK, HOLDLOCK)
            WHERE LichHenId = ?
              AND TrangThai = N'PENDING'
        """, (appointment_id,))

        if cur.fetchone():
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Lịch đang chờ xử lý yêu cầu hủy."
            }), 409

        cur.execute("""
            UPDATE dbo.LichHen
            SET TrangThai = N'Không đến'
            WHERE Id = ?
              AND TrangThai = N'Đã xác nhận'
        """, (appointment_id,))

        if cur.rowcount != 1:
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Trạng thái lịch đã thay đổi."
            }), 409

        gui_email_khong_den(cur, appointment_id)

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Đã đánh dấu bệnh nhân không đến khám.",
            "appointment_id": appointment_id,
            "status": "Không đến"
        })

    except Exception:
        if conn:
            conn.rollback()

        app.logger.exception("Lỗi xử lý No-show")

        return jsonify({
            "success": False,
            "message": "Không thể cập nhật trạng thái Không đến."
        }), 500

    finally:
        if conn:
            conn.close()


# API dành cho Admin
@app.post("/api/appointments/<int:appointment_id>/noshow")
@admin_required
def admin_mark_noshow(appointment_id):
    if request.headers.get("X-MediCare-Action") != "noshow":
        return jsonify({
            "success": False,
            "message": "Yêu cầu bảo mật không hợp lệ."
        }), 403

    if request.headers.get("Origin") != request.host_url.rstrip("/"):
        return jsonify({
            "success": False,
            "message": "Nguồn yêu cầu không hợp lệ."
        }), 403

    return mark_appointment_noshow(appointment_id)


# API dành cho Lễ tân
@app.post("/le-tan/api/appointments/<int:appointment_id>/noshow")
@receptionist_required
def receptionist_mark_noshow(appointment_id):
    if not _reception_write_allowed():
        return _reception_json({
            "success": False,
            "message": "Phiên bảo mật không hợp lệ."
        }, 403)

    return mark_appointment_noshow(appointment_id)

from bao_cao import register_reports

register_reports(
    app,
    get_db_connection,
    admin_required
)
from phong_kham import register_rooms

register_rooms(
    app,
    get_db_connection,
    admin_required
)

# Module quản lý thuốc
from thuoc import register_medicines

register_medicines(
    app,
    get_db_connection,
    admin_required
)

from nhac_lich import start_reminder_worker
        
# =====================================================
# 14. CHAY UNG DUNG
# =====================================================

if __name__ == "__main__":
    start_reminder_worker(app, get_db_connection)
    app.run(debug=True, use_reloader=False, port=5001)
