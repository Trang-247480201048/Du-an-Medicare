-- Chạy trong SSMS sau khi đã tạo dbo.TaiKhoanLeTan.
-- Ghi check-in RIÊNG, không sửa TrangThai của LichHen (tránh ảnh hưởng Doctor).
USE MediCare;
GO
IF OBJECT_ID(N'dbo.TiepNhanLichHen', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TiepNhanLichHen (
        LichHenId INT NOT NULL PRIMARY KEY,
        LeTanId INT NOT NULL,
        ThoiGianCheckIn DATETIME2 NOT NULL CONSTRAINT DF_TiepNhan_ThoiGian DEFAULT SYSDATETIME(),
        CONSTRAINT FK_TiepNhan_LichHen FOREIGN KEY (LichHenId) REFERENCES dbo.LichHen(Id),
        CONSTRAINT FK_TiepNhan_LeTan FOREIGN KEY (LeTanId) REFERENCES dbo.TaiKhoanLeTan(Id)
    );
    PRINT N'Đã tạo bảng TiepNhanLichHen.';
END
ELSE
    PRINT N'Bảng TiepNhanLichHen đã tồn tại, không thay đổi dữ liệu.';
GO
