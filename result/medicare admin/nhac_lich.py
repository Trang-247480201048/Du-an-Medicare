import threading

from email_gia_lap import ghi_email_gia_lap


def gui_nhac_lich(get_db_connection):
    conn = get_db_connection()

    try:
        cur = conn.cursor()

        cur.execute("""
            SET TRANSACTION ISOLATION LEVEL SERIALIZABLE
        """)

        cur.execute("""
            SELECT
                lh.Id,
                lh.TaiKhoanDatLichId,
                lh.HoTen,
                lh.BacSi,
                lh.NgayKham,
                lh.GioKham,
                ISNULL(lh.SoLanDoiLich, 0)
            FROM dbo.LichHen lh WITH (UPDLOCK, HOLDLOCK)

            INNER JOIN dbo.TaiKhoanNguoiDung tk
                ON tk.Id = lh.TaiKhoanDatLichId

            CROSS APPLY (
                SELECT DATEADD(
                    SECOND,
                    DATEDIFF(
                        SECOND,
                        CAST('00:00:00' AS time),
                        TRY_CONVERT(time, lh.GioKham)
                    ),
                    CAST(lh.NgayKham AS datetime2)
                ) AS ThoiDiemKham
            ) AS tg

            WHERE lh.TrangThai = N'Đã xác nhận'
              AND tk.TrangThai = N'Hoạt động'
              AND tg.ThoiDiemKham > GETDATE()
              AND tg.ThoiDiemKham <= DATEADD(
                    HOUR, 24, GETDATE()
              )

              AND NOT EXISTS (
                  SELECT 1
                  FROM dbo.TiepNhanLichHen tn
                  WHERE tn.LichHenId = lh.Id
              )

              AND NOT EXISTS (
                  SELECT 1
                  FROM dbo.YeuCauHuyLich yc
                  WHERE yc.LichHenId = lh.Id
                    AND yc.TrangThai = N'PENDING'
              )

            ORDER BY lh.Id
        """)

        appointments = cur.fetchall()

        sent = 0

        for row in appointments:

            lich_hen_id = row[0]
            tai_khoan_id = row[1]
            ho_ten = row[2] or "Bệnh nhân"
            bac_si = row[3] or "Bác sĩ"
            ngay_kham = row[4].strftime("%d/%m/%Y")
            gio_kham = str(row[5])[:5]
            so_lan_doi = row[6]

            ma_lich = f"LH-{lich_hen_id:06d}"

            ma_su_kien = (
                f"nhac-lich:{lich_hen_id}:{so_lan_doi}"
            )

            noi_dung = (
                f"Kính gửi {ho_ten},\n\n"
                "MediCare xin nhắc bạn về lịch khám "
                "sắp tới.\n\n"
                f"Mã lịch hẹn: {ma_lich}\n"
                f"Bác sĩ: {bac_si}\n"
                f"Ngày khám: {ngay_kham}\n"
                f"Giờ khám: {gio_kham}\n\n"
                "Vui lòng đến trước giờ khám "
                "15 phút để làm thủ tục tiếp nhận.\n\n"
                "Trân trọng,\n"
                "Phòng khám MediCare"
            )

            ok = ghi_email_gia_lap(
                cur,
                tai_khoan_id=tai_khoan_id,
                lich_hen_id=lich_hen_id,
                tieu_de=f"[MediCare] Nhắc lịch khám {ma_lich}",
                noi_dung=noi_dung,
                loai="NHAC_LICH",
                ma_su_kien=ma_su_kien
            )

            if ok:
                sent += 1

        conn.commit()

        return sent

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def start_reminder_worker(app, get_db_connection):

    stop_event = threading.Event()

    def worker():

        print("[NHAC LICH] Da khoi dong.", flush=True)

        while not stop_event.is_set():

            try:
                sent = gui_nhac_lich(
                    get_db_connection
                )

                print(
                    f"[NHAC LICH] Quet thanh cong - Tao {sent} email moi.",
                    flush=True
                )

            except Exception:
                app.logger.exception(
                    "[NHAC LICH] Loi xu ly nhac lich."
                )

            stop_event.wait(60)

    thread = threading.Thread(
        target=worker,
        name="medicare-reminder",
        daemon=True
    )

    thread.start()

    return stop_event