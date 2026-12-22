USE MediCare;
GO

SELECT
    hs.Id AS MaHoSo,
    hs.LichHenId AS MaLichHen,

    CASE
        WHEN lh.BenhNhanId IS NOT NULL
        THEN 'BN-' + RIGHT(
            '00000' + CAST(lh.BenhNhanId AS VARCHAR(20)),
            5
        )
        ELSE NULL
    END AS MaBenhNhan,

    lh.HoTen AS TenBenhNhan,
    lh.TrangThai,
    hs.ChanDoan,
    hs.DonThuoc,
    hs.GhiChu,
    hs.NgayCapNhat

FROM dbo.HoSoKhamBenh AS hs
LEFT JOIN dbo.LichHen AS lh
    ON hs.LichHenId = lh.Id
ORDER BY hs.NgayCapNhat DESC;