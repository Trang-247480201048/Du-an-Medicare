
from datetime import datetime, timedelta
import re
from flask import Blueprint, jsonify, request, session, current_app

from huy_lich_common import lock_booking, valid_token, fail


def register_patient_reschedule(app, get_connection):

    bp = Blueprint("patient_reschedule", __name__)

    @bp.post("/api/my-appointments/<int:appointment_id>/reschedule")
    def reschedule_appointment(appointment_id):

        uid = session.get("user_id")

        if not uid:
            return fail("Vui lòng đăng nhập.", 401)

        if not valid_token(
            "patient_cancel_csrf",
            request.headers.get("X-Cancel-CSRF", "")
        ):
            return fail("Phiên bảo mật không hợp lệ.", 403)

        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return fail("Dữ liệu không hợp lệ.", 400)

        ngay_kham = str(data.get("ngay_kham") or "").strip()
        gio_kham = str(data.get("gio_kham") or "").strip()

        # 1. Kiem tra ngay gio moi
        try:
            new_dt = datetime.strptime(
                ngay_kham + " " + gio_kham,
                "%Y-%m-%d %H:%M"
            )

            if new_dt.minute not in (0, 30):
                raise ValueError()

        except ValueError:
            return fail("Ngày hoặc giờ khám không hợp lệ.", 400)

        if new_dt.hour not in (8, 9, 10, 11, 13, 14, 15, 16):
            return fail("Vui lòng chọn giờ hành chính.", 400)

        end_time = (new_dt + timedelta(minutes=30)).strftime("%H:%M")

        conn = None

        try:
            conn = get_connection()
            cur = conn.cursor()

            cur.execute(
                "SET TRANSACTION ISOLATION LEVEL SERIALIZABLE"
            )

            # 2. Kiem tra tai khoan
            cur.execute("""
                SELECT Id
                FROM dbo.TaiKhoanNguoiDung WITH (UPDLOCK, HOLDLOCK)
                WHERE Id = ?
                  AND TrangThai = N'Hoạt động'
            """, (uid,))

            if not cur.fetchone():
                return fail("Tài khoản không còn hoạt động.", 401)

            # 3. Kiem tra quyen so huu va trang thai lich
            row = lock_booking(cur, appointment_id)

            if not row or row[0] != uid:
                return fail(
                    "Không tìm thấy lịch thuộc tài khoản của bạn.",
                    404
                )

            if not row[1]:
                return fail("Lịch hẹn không còn đủ điều kiện đổi.")

            # 4. Kiem tra yeu cau huy dang cho duyet
            cur.execute("""
                SELECT Id
                FROM dbo.YeuCauHuyLich
                WHERE LichHenId = ?
                  AND TrangThai = N'PENDING'
            """, (appointment_id,))

            if cur.fetchone():
                return fail(
                    "Lịch đang chờ duyệt hủy nên không thể đổi."
                )

            # 5. Lay thong tin lich cu
            cur.execute("""
                SELECT BacSiId, NgayKham, GioKham, SoLanDoiLich
                FROM dbo.LichHen
                WHERE Id = ?
            """, (appointment_id,))

            booking = cur.fetchone()

            bac_si_id = booking[0]
            old_date = booking[1]
            old_time = str(booking[2])[:5]
            change_count = booking[3]

            if change_count >= 1:
                return fail("Bạn chỉ được đổi mỗi lịch hẹn một lần.")

            if (
                str(old_date)[:10] == ngay_kham
                and old_time == gio_kham
            ):
                return fail("Vui lòng chọn ngày hoặc giờ khám khác.")

            # 6. Kiem tra thoi gian theo SQL Server
            cur.execute("SELECT GETDATE()")

            if new_dt <= cur.fetchone()[0]:
                return fail("Không thể đổi sang thời gian đã qua.")

            # 7. Kiem tra bac si dang hoat dong
            cur.execute("""
                SELECT Id
                FROM dbo.BacSi
                WHERE Id = ? AND TrangThai = 1
            """, (bac_si_id,))

            if not cur.fetchone():
                return fail("Bác sĩ hiện không còn hoạt động.")

            # 8. Kiem tra ca lam viec moi
            cur.execute("""
                SELECT TOP 1
                    Id,
                    SoLuongToiDa
                FROM dbo.LichLamViec WITH (UPDLOCK, HOLDLOCK)
                WHERE BacSiId = ?
                  AND NgayLamViec = ?
                  AND TrangThai = 1
                  AND CAST(GioBatDau AS time) <= CAST(? AS time)
                  AND CAST(GioKetThuc AS time) >= CAST(? AS time)
                ORDER BY GioBatDau
            """, (
                bac_si_id,
                new_dt.date(),
                gio_kham,
                end_time
            ))

            shift = cur.fetchone()

            if not shift:
                return fail("Khung giờ không thuộc ca làm việc đang mở.")

            # 9. Kiem tra suc chua cua ca moi
            cur.execute("""
                SELECT COUNT(*)
                FROM dbo.LichHen lh WITH (UPDLOCK, HOLDLOCK)
                JOIN dbo.LichLamViec llv
                    ON lh.BacSiId = llv.BacSiId
                    AND lh.NgayKham = llv.NgayLamViec
                WHERE llv.Id = ?
                  AND lh.Id <> ?
                  AND CAST(lh.GioKham AS time)
                      >= CAST(llv.GioBatDau AS time)
                  AND CAST(lh.GioKham AS time)
                      < CAST(llv.GioKetThuc AS time)
                  AND (
                      lh.TrangThai IS NULL
                      OR lh.TrangThai <> N'Đã hủy'
                  )
            """, (shift[0], appointment_id))

            if cur.fetchone()[0] >= int(shift[1] or 0):
                return fail("Ca khám đã đủ số lượng bệnh nhân.")

            # 10. Kiem tra trung khung gio
            cur.execute("""
                SELECT COUNT(*)
                FROM dbo.LichHen WITH (UPDLOCK, HOLDLOCK)
                WHERE BacSiId = ?
                  AND NgayKham = ?
                  AND CAST(GioKham AS time) = CAST(? AS time)
                  AND Id <> ?
                  AND (
                      TrangThai IS NULL
                      OR TrangThai <> N'Đã hủy'
                  )
            """, (
                bac_si_id,
                new_dt.date(),
                gio_kham,
                appointment_id
            ))

            if cur.fetchone()[0] > 0:
                return fail(
                    "Khung giờ này đã có bệnh nhân đặt."
                )

            # 11. Cap nhat lich hen cu, khong tao lich moi
            cur.execute("""
                UPDATE dbo.LichHen
                SET NgayKham = ?,
                    GioKham = ?,
                    SoLanDoiLich = SoLanDoiLich + 1,
                    TrangThai = N'Chờ xác nhận'
                WHERE Id = ?
                  AND TaiKhoanDatLichId = ?
                  AND SoLanDoiLich = 0
            """, (
                new_dt.date(),
                gio_kham,
                appointment_id,
                uid
            ))

            if cur.rowcount != 1:
                conn.rollback()
                return fail("Không thể cập nhật lịch hẹn.")

            # Ghi thông báo đổi lịch giả lập
            cur.execute("""
                SELECT HoTen, Email
                FROM dbo.TaiKhoanNguoiDung
                WHERE Id = ?
                  AND TrangThai = N'Hoạt động'
            """, (uid,))

            account = cur.fetchone()

            if account:
                email = str(account[1] or "").strip()

                if (
                    len(email) <= 254
                    and re.fullmatch(
                        r"[^@\s]+@[^@\s]+\.[^@\s]+",
                        email
                    )
                ):
                    ma_lich = f"LH-{appointment_id:06d}"
                    ma_su_kien = f"doi-lich:{appointment_id}:1"

                    noi_dung = (
                        f"Kính gửi {account[0]},\n\n"
                        "Bạn đã đổi lịch khám thành công.\n\n"
                        f"Mã lịch hẹn: {ma_lich}\n"
                        f"Lịch cũ: {old_date.strftime('%d/%m/%Y')} "
                        f"- {old_time}\n"
                        f"Lịch mới: {new_dt.strftime('%d/%m/%Y')} "
                        f"- {gio_kham}\n\n"
                        "Lịch mới đang chờ phòng khám xác nhận.\n\n"
                        "Trân trọng,\n"
                        "Phòng khám MediCare"
                    )

                    cur.execute("""
                        INSERT INTO dbo.ThongBaoEmailGiaLap
                        (
                            TaiKhoanId,
                            LichHenId,
                            EmailNguoiNhan,
                            TieuDe,
                            NoiDung,
                            Loai,
                            MaSuKien
                        )
                        SELECT ?, ?, ?, ?, ?, ?, ?
                        WHERE NOT EXISTS (
                            SELECT 1
                            FROM dbo.ThongBaoEmailGiaLap
                                WITH (UPDLOCK, HOLDLOCK)
                            WHERE MaSuKien = ?
                        )
                    """, (
                        uid,
                        appointment_id,
                        email,
                        f"[MediCare] Đổi lịch hẹn {ma_lich}",
                        noi_dung,
                        "DOI_LICH",
                        ma_su_kien,
                        ma_su_kien
                    ))

            conn.commit()

            return jsonify(
                success=True,
                message="Đổi lịch hẹn thành công!",
                appointment_id=appointment_id,
                ngay_kham=ngay_kham,
                gio_kham=gio_kham,
                so_lan_doi_lich=1
            )

        except Exception:
            if conn:
                conn.rollback()

            current_app.logger.exception("Lỗi đổi lịch hẹn")

            return fail("Không thể đổi lịch hẹn.", 500)

        finally:
            if conn:
                conn.close()

    app.register_blueprint(bp)
