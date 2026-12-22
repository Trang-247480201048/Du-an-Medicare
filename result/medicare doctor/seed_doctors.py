"""Thêm tài khoản Doctor còn thiếu từ BacSi/HoSoBacSi.

Chạy: py seed_doctors.py
- Giữ nguyên tất cả tài khoản có sẵn (kể cả hash và trạng thái).
- Đăng nhập trên web bằng HoSoBacSi.Email; TenDangNhap chỉ là khóa duy nhất.
- Nhập chính mật khẩu demo cũ tại terminal, không ghi vào file.
"""

import getpass
from werkzeug.security import check_password_hash, generate_password_hash
from app import get_db_connection


def main():
    password = getpass.getpass("Nhập mật khẩu demo ĐANG DÙNG của 6 bác sĩ (không hiển thị): ")
    if len(password) < 10:
        raise ValueError("Mật khẩu cần ít nhất 10 ký tự. Không thay đổi dữ liệu.")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT OBJECT_ID(N'dbo.TaiKhoanBacSi', N'U')")
        if cursor.fetchone()[0] is None:
            raise RuntimeError("Chưa có bảng dbo.TaiKhoanBacSi. Không thay đổi dữ liệu.")

        cursor.execute("""
            SELECT bs.Id, bs.HoTen, LTRIM(RTRIM(hs.Email)) AS Email
            FROM dbo.BacSi AS bs
            LEFT JOIN dbo.HoSoBacSi AS hs ON hs.BacSiId = bs.Id
            ORDER BY bs.Id
        """)
        doctors = [(int(row[0]), str(row[1]), (row[2] or '').strip().lower())
                   for row in cursor.fetchall()]
        if len(doctors) != 24:
            raise RuntimeError(f"Tìm thấy {len(doctors)} bác sĩ, không phải 24. Dừng để tránh thêm nhầm.")

        emails = [email for _, _, email in doctors]
        if any(not email or '@' not in email for email in emails):
            raise RuntimeError("Có bác sĩ chưa có email hợp lệ trong HoSoBacSi. Dừng.")
        if len(set(emails)) != len(emails):
            raise RuntimeError("Có email bác sĩ bị trùng trong HoSoBacSi. Dừng.")

        cursor.execute("SELECT BacSiId, MatKhauHash FROM dbo.TaiKhoanBacSi")
        existing = {int(r[0]): r[1] for r in cursor.fetchall()}
        unmatched = [id_ for id_, _, _ in doctors
                     if id_ in existing and not check_password_hash(existing[id_], password)]
        if unmatched:
            raise RuntimeError(
                "Mật khẩu nhập không khớp tài khoản Doctor đã có của bác sĩ ID: "
                + ', '.join(map(str, unmatched))
                + ". Không thêm tài khoản nào."
            )

        to_add = [(id_, name, email) for id_, name, email in doctors if id_ not in existing]
        # TenDangNhap cũ vẫn được giữ nguyên; tài khoản mới dùng khóa bs_XXX.
        cursor.execute("SELECT TenDangNhap FROM dbo.TaiKhoanBacSi")
        usernames = {str(r[0]).lower() for r in cursor.fetchall()}
        for id_, _, _ in to_add:
            if f'bs_{id_:03d}'.lower() in usernames:
                raise RuntimeError(f"Tên đăng nhập bs_{id_:03d} đã tồn tại. Dừng.")

        print(f"Bác sĩ trong SQL: {len(doctors)} | Đã có tài khoản: {len(doctors)-len(to_add)} | Sẽ thêm: {len(to_add)}")
        for id_, name, email in to_add:
            cursor.execute("""
                INSERT INTO dbo.TaiKhoanBacSi (BacSiId, TenDangNhap, MatKhauHash, KichHoat)
                VALUES (?, ?, ?, 1)
            """, id_, f'bs_{id_:03d}', generate_password_hash(password))
        conn.commit()
        print(f"HOÀN TẤT: Đã thêm {len(to_add)} tài khoản. Tổng bác sĩ có tài khoản: 24.")
        print("Đăng nhập tại /doctor/login bằng EMAIL trong HoSoBacSi và mật khẩu demo cũ.")
        print("Không thay đổi tài khoản đã có, giá khám, lịch hẹn hay hồ sơ.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == '__main__':
    main()
