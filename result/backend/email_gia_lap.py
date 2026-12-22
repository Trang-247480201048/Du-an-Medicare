"""MediCare: hộp thư mô phỏng nội bộ. Không SMTP, không kết nối mạng ngoài."""
import re
import secrets
import uuid
from flask import Blueprint, render_template, request, session, redirect, url_for, flash, abort, current_app


def ghi_email_gia_lap(cursor, *, tai_khoan_id, lich_hen_id=None, tieu_de, noi_dung, loai, ma_su_kien):
    """Dùng chung transaction với nghiệp vụ; caller chịu trách nhiệm commit/rollback.
    ID tài khoản phải đến từ quan hệ sở hữu đã xác thực, không lấy từ số điện thoại.
    Trả False nếu không có email hợp lệ hoặc sự kiện đã được ghi.
    """
    cursor.execute("SELECT Email FROM dbo.TaiKhoanNguoiDung WHERE Id = ?", (tai_khoan_id,))
    row = cursor.fetchone()
    email = str(row[0] or '').strip() if row else ''
    if len(email) > 254 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        return False
    if not (0 < len(tieu_de) <= 200 and 0 < len(loai) <= 40 and 0 < len(ma_su_kien) <= 150):
        raise ValueError('Thông tin email giả lập không hợp lệ')
    cursor.execute("""
        INSERT INTO dbo.ThongBaoEmailGiaLap
            (TaiKhoanId, LichHenId, EmailNguoiNhan, TieuDe, NoiDung, Loai, MaSuKien)
        SELECT ?, ?, ?, ?, ?, ?, ?
        WHERE NOT EXISTS (
            SELECT 1 FROM dbo.ThongBaoEmailGiaLap WITH (UPDLOCK, HOLDLOCK)
            WHERE MaSuKien = ?
        )
    """, (tai_khoan_id, lich_hen_id, email, tieu_de, noi_dung, loai, ma_su_kien, ma_su_kien))
    return cursor.rowcount == 1

def register_email_gia_lap(app, get_db_connection, admin_required):
    """Gắn thêm route Admin, không sửa các route cũ."""
    bp = Blueprint('email_gia_lap', __name__)

    @bp.after_request
    def no_cache(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @bp.get('/email-gia-lap')
    @admin_required
    def inbox():
        token = session.get('email_gia_lap_csrf')
        if not token:
            token = secrets.token_urlsafe(32)
            session['email_gia_lap_csrf'] = token
        conn = None
        accounts, messages = [], []
        error = None
        try:
            conn = get_db_connection()
            cur = conn.cursor()
            cur.execute("""
                SELECT Id, HoTen, Email FROM dbo.TaiKhoanNguoiDung
                WHERE Email IS NOT NULL AND LTRIM(RTRIM(Email)) <> ''
                AND TrangThai = N'Hoạt động' ORDER BY HoTen, Id
            """)
            accounts = [{'id': r[0], 'name': r[1], 'email': r[2]} for r in cur.fetchall()]
            cur.execute("""
                SELECT TOP (100) Id, EmailNguoiNhan, TieuDe, NoiDung, Loai, NgayTao, LichHenId
                FROM dbo.ThongBaoEmailGiaLap ORDER BY Id DESC
            """)
            messages = [{'id':r[0], 'email':r[1], 'subject':r[2], 'body':r[3], 'kind':r[4], 'date':r[5], 'appointment_id':r[6]} for r in cur.fetchall()]
        except Exception:
            current_app.logger.exception('Lỗi đọc hộp thư giả lập')
            error = 'Không đọc được dữ liệu. Hãy kiểm tra kết nối SQL và chạy tao_bang_email_gia_lap.sql.'
        finally:
            if conn is not None:
                conn.close()
        return render_template('email-gia-lap.html', accounts=accounts, messages=messages, token=token, error=error)

    @bp.post('/email-gia-lap/gui-thu')
    @admin_required
    def send_test():
        token = session.get('email_gia_lap_csrf', '')
        provided = request.form.get('csrf_token', '')
        if not token or not secrets.compare_digest(token, provided):
            abort(403)
        try:
            account_id = int(request.form.get('tai_khoan_id', ''))
            if account_id <= 0:
                raise ValueError()
        except ValueError:
            flash('Vui lòng chọn tài khoản bệnh nhân hợp lệ.', 'error')
            return redirect(url_for('email_gia_lap.inbox'))
        conn = None
        try:
            conn = get_db_connection()
            cur = conn.cursor()
            cur.execute("SELECT HoTen FROM dbo.TaiKhoanNguoiDung WHERE Id = ? AND TrangThai = N'Hoạt động'", (account_id,))
            row = cur.fetchone()
            if row is None:
                flash('Tài khoản không hoạt động hoặc không tồn tại.', 'error')
            else:
                ok = ghi_email_gia_lap(cur, tai_khoan_id=account_id,
                    tieu_de='[DEMO] Kiểm thử thông báo MediCare',
                    noi_dung=f'Kính gửi {row[0] or "bệnh nhân"},\n\nĐây là email kiểm thử nội bộ của MediCare. Thư chỉ được lưu vào hộp thư mô phỏng trong SQL Server. Không có lịch hẹn nào được tạo, hủy hoặc thay đổi bởi thao tác này.\n\nTrân trọng,\nPhòng khám MediCare',
                    loai='KIEM_THU', ma_su_kien='test:'+uuid.uuid4().hex)
                if ok:
                    conn.commit()
                    flash('Đã lưu email kiểm thử vào hộp thư giả lập.', 'success')
                else:
                    conn.rollback()
                    flash('Tài khoản chưa có địa chỉ email hợp lệ.', 'error')
        except Exception:
            if conn is not None:
                conn.rollback()
            current_app.logger.exception('Lỗi ghi email giả lập')
            flash('Không lưu được email. Kiểm tra SQL Server.', 'error')
        finally:
            if conn is not None:
                conn.close()
        return redirect(url_for('email_gia_lap.inbox'))

    app.register_blueprint(bp)
