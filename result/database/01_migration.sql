USE MediCare;
GO
SET XACT_ABORT ON;
BEGIN TRANSACTION;
IF COL_LENGTH('dbo.LichHen','TaiKhoanDatLichId') IS NULL
    ALTER TABLE dbo.LichHen ADD TaiKhoanDatLichId INT NULL;
IF COL_LENGTH('dbo.LichHen','LyDoHuy') IS NULL
    ALTER TABLE dbo.LichHen ADD LyDoHuy NVARCHAR(1000) NULL;
IF COL_LENGTH('dbo.LichHen','NgayHuy') IS NULL
    ALTER TABLE dbo.LichHen ADD NgayHuy DATETIME2 NULL;
IF COL_LENGTH('dbo.LichHen','NguoiHuy') IS NULL
    ALTER TABLE dbo.LichHen ADD NguoiHuy NVARCHAR(150) NULL;
IF OBJECT_ID('dbo.YeuCauHuyLich','U') IS NULL
BEGIN
    CREATE TABLE dbo.YeuCauHuyLich (
        Id INT IDENTITY(1,1) PRIMARY KEY,
        LichHenId INT NOT NULL REFERENCES dbo.LichHen(Id),
        TaiKhoanId INT NOT NULL REFERENCES dbo.TaiKhoanNguoiDung(Id),
        LyDo NVARCHAR(1000) NOT NULL,
        TrangThai NVARCHAR(20) NOT NULL DEFAULT N'PENDING' CHECK (TrangThai IN (N'PENDING',N'APPROVED',N'REJECTED')),
        NgayTao DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
        LyDoXuLy NVARCHAR(1000) NULL,
        NguoiXuLy NVARCHAR(150) NULL,
        NgayXuLy DATETIME2 NULL
    );
    CREATE UNIQUE INDEX UX_YeuCauHuy_Pending ON dbo.YeuCauHuyLich(LichHenId) WHERE TrangThai=N'PENDING';
END;
IF OBJECT_ID('dbo.ThongBaoEmailGiaLap','U') IS NULL
    THROW 50001, N'Chay tao_bang_email_gia_lap.sql truoc.', 1;
IF COL_LENGTH('dbo.ThongBaoEmailGiaLap','DaDoc') IS NULL
    ALTER TABLE dbo.ThongBaoEmailGiaLap ADD DaDoc BIT NOT NULL DEFAULT 0;
IF OBJECT_ID('dbo.TiepNhanLichHen','U') IS NULL
    THROW 50002, N'Chay tao_bang_tiep_nhan.sql truoc.', 1;
COMMIT TRANSACTION;
GO
