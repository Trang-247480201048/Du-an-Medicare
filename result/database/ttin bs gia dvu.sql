USE MediCare;
GO

WITH DS_BacSi AS (
    SELECT
        bs.Id AS BacSiId,
        bs.ChuyenKhoaId,
        bs.HoTen,
        hs.ChuyenMon,
        ROW_NUMBER() OVER (
            PARTITION BY bs.ChuyenKhoaId
            ORDER BY bs.Id
        ) AS STT
    FROM dbo.BacSi bs
    LEFT JOIN dbo.HoSoBacSi hs
        ON hs.BacSiId = bs.Id
),
DS_DichVu AS (
    SELECT
        Id AS DichVuId,
        ChuyenKhoaId,
        TenDichVu,
        PhiKham,
        ROW_NUMBER() OVER (
            PARTITION BY ChuyenKhoaId
            ORDER BY Id
        ) AS STT
    FROM dbo.DichVuKham
    WHERE TrangThai = 'active'
)
SELECT
    ck.TenChuyenKhoa,
    bs.BacSiId,
    bs.HoTen AS TenBacSi,
    bs.ChuyenMon,
    dv.DichVuId,
    dv.TenDichVu,
    dv.PhiKham
FROM DS_BacSi bs
INNER JOIN dbo.ChuyenKhoa ck
    ON ck.Id = bs.ChuyenKhoaId
LEFT JOIN DS_DichVu dv
    ON dv.ChuyenKhoaId = bs.ChuyenKhoaId
    AND dv.STT = bs.STT
ORDER BY ck.Id, bs.BacSiId;