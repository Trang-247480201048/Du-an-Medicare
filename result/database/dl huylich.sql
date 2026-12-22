USE MediCare;
GO
SET XACT_ABORT ON;
GO
IF OBJECT_ID(N'dbo.ThongBaoEmailGiaLap', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ThongBaoEmailGiaLap (
        Id BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        TaiKhoanId INT NOT NULL,
        LichHenId INT NULL,
        EmailNguoiNhan NVARCHAR(254) NOT NULL,
        TieuDe NVARCHAR(200) NOT NULL,
        NoiDung NVARCHAR(MAX) NOT NULL,
        Loai NVARCHAR(40) NOT NULL,
        MaSuKien NVARCHAR(150) NOT NULL UNIQUE,
        NgayTao DATETIME2(0) NOT NULL DEFAULT SYSDATETIME()
    );
    CREATE INDEX IX_ThongBaoEmailGiaLap_TaiKhoanId ON dbo.ThongBaoEmailGiaLap(TaiKhoanId, Id DESC);
END;
GO
SELECT TOP (20) Id, TaiKhoanId, EmailNguoiNhan, TieuDe, Loai, NgayTao
FROM dbo.ThongBaoEmailGiaLap ORDER BY Id DESC;
GO
