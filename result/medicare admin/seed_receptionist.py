"""Tạo hoặc chủ động đặt lại mật khẩu Lễ tân (không có mật khẩu mặc định)."""
import argparse
import getpass
import re
import sys
from werkzeug.security import generate_password_hash
from app import get_db_connection


def main():
    parser = argparse.ArgumentParser(description="MediCare: thêm tài khoản Lễ tân an toàn")
    parser.add_argument("--reset", action="store_true", help="Chủ động thay mật khẩu tài khoản đang có")
    args = parser.parse_args()
    username = input("Tên đăng nhập [letan01]: ").strip() or "letan01"
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{4,40}", username):
        print("Tên đăng nhập cần 4-40 ký tự chữ, số, gạch dưới hoặc dấu chấm.")
        return 1
    fullname = input("Họ tên Lễ tân [Lễ tân MediCare]: ").strip() or "Lễ tân MediCare"
    password = getpass.getpass("Đặt mật khẩu (ít nhất 10 ký tự): ")
    repeat = getpass.getpass("Nhập lại mật khẩu: ")
    if len(password) < 10 or password != repeat:
        print("Mật khẩu không khớp hoặc ngắn hơn 10 ký tự.")
        return 1
    password_hash = generate_password_hash(password)
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT Id FROM dbo.TaiKhoanLeTan WHERE TenDangNhap = ?", (username,))
        row = cur.fetchone()
        if row is not None:
            if not args.reset:
                print("Tài khoản đã tồn tại; không ghi đè. Nếu muốn đổi mật khẩu, chạy: py seed_receptionist.py --reset")
                return 1
            cur.execute("""
                UPDATE dbo.TaiKhoanLeTan
                SET MatKhauHash = ?, HoTen = ?, TrangThai = 1, PhienBan = PhienBan + 1
                WHERE Id = ?
            """, (password_hash, fullname, row.Id))
            print("Đã cập nhật mật khẩu và thu hồi các phiên cũ.")
        else:
            cur.execute("""
                INSERT INTO dbo.TaiKhoanLeTan (TenDangNhap, HoTen, MatKhauHash)
                VALUES (?, ?, ?)
            """, (username, fullname, password_hash))
            print("Đã tạo tài khoản Lễ tân trong SQL.")
        conn.commit()
        print("Tên đăng nhập:", username)
        print("Đường dẫn đăng nhập: http://127.0.0.1:5001/le-tan/login")
        return 0
    except Exception as e:
        if conn:
            conn.rollback()
        print("Lỗi tạo tài khoản. Kiểm tra SQL Server và bảng TaiKhoanLeTan.", type(e).__name__)
        return 1
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
