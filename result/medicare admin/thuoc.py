import secrets
import pyodbc

from decimal import Decimal, InvalidOperation

from flask import (
    render_template,
    jsonify,
    session,
    request
)


def register_medicines(app, get_db_connection, admin_required):

    # ==========================================
    # TRANG QUẢN LÝ THUỐC
    # ==========================================

    @app.get("/thuoc")
    @admin_required
    def medicines_page():

        if not session.get("medicine_csrf"):
            session["medicine_csrf"] = secrets.token_urlsafe(32)

        return render_template(
            "thuoc.html",
            active_page="medicines",
            medicine_csrf=session["medicine_csrf"],
            admin_username=session.get("admin_username", "Admin")
        )

    # ==========================================
    # API DANH SÁCH THUỐC
    # ==========================================

    @app.get("/api/admin/medicines")
    @admin_required
    def get_medicines():

        conn = get_db_connection()

        try:
            cur = conn.cursor()

            cur.execute("""
                SELECT
                    Id,
                    MaThuoc,
                    TenThuoc,
                    HoatChat,
                    HamLuong,
                    DonViTinh,
                    DonGia,
                    MoTa,
                    TrangThai
                FROM dbo.Thuoc
                ORDER BY Id
            """)

            medicines = [
                {
                    "id": r.Id,
                    "code": r.MaThuoc,
                    "name": r.TenThuoc,
                    "ingredient": r.HoatChat or "",
                    "strength": r.HamLuong or "",
                    "unit": r.DonViTinh,
                    "price": str(r.DonGia) if r.DonGia is not None else "0",
                    "description": r.MoTa or "",
                    "active": bool(r.TrangThai),
                    "specialty_ids": [],
                    "service_ids": []
                }
                for r in cur.fetchall()
            ]

            medicine_map = {
                m["id"]: m for m in medicines
            }

            # Liên kết thuốc - chuyên khoa
            cur.execute("""
                SELECT ThuocId, ChuyenKhoaId
                FROM dbo.ThuocChuyenKhoa
            """)

            for r in cur.fetchall():
                if r.ThuocId in medicine_map:
                    medicine_map[r.ThuocId][
                        "specialty_ids"
                    ].append(r.ChuyenKhoaId)

            # Liên kết thuốc - dịch vụ
            cur.execute("""
                SELECT ThuocId, DichVuId
                FROM dbo.ThuocDichVu
            """)

            for r in cur.fetchall():
                if r.ThuocId in medicine_map:
                    medicine_map[r.ThuocId][
                        "service_ids"
                    ].append(r.DichVuId)

            # Danh sách chuyên khoa
            cur.execute("""
                SELECT Id, TenChuyenKhoa
                FROM dbo.ChuyenKhoa
                ORDER BY Id
            """)

            specialties = [
                {
                    "id": r.Id,
                    "name": r.TenChuyenKhoa
                }
                for r in cur.fetchall()
            ]

            # Danh sách dịch vụ
            cur.execute("""
                SELECT
                    Id,
                    ChuyenKhoaId,
                    TenDichVu,
                    TrangThai
                FROM dbo.DichVuKham
                ORDER BY Id
            """)

            services = [
                {
                    "id": r.Id,
                    "specialty_id": r.ChuyenKhoaId,
                    "name": r.TenDichVu,
                    "status": r.TrangThai
                }
                for r in cur.fetchall()
            ]

            return jsonify(
                success=True,
                data=medicines,
                specialties=specialties,
                services=services,
                stats={
                    "total": len(medicines),
                    "active": sum(
                        1 for m in medicines if m["active"]
                    ),
                    "inactive": sum(
                        1 for m in medicines if not m["active"]
                    ),
                    "unpriced": sum(
                        1 for m in medicines
                        if float(m["price"]) <= 0
                    )
                }
            )

        except Exception:
            app.logger.exception("Lỗi tải danh mục thuốc")

            return jsonify(
                success=False,
                message="Không thể tải danh mục thuốc."
            ), 500

        finally:
            conn.close()

    # ==========================================
    # KIỂM TRA DỮ LIỆU THUỐC
    # ==========================================

    def valid_medicine_csrf():
        expected = session.get("medicine_csrf", "")
        received = request.headers.get("X-CSRF-Token", "")

        return bool(expected) and secrets.compare_digest(
            expected, received
        )


    def validate_medicine(data):

        if not isinstance(data, dict):
            raise ValueError("Dữ liệu không hợp lệ.")

        fields = {
            "code": 30,
            "name": 255,
            "ingredient": 255,
            "strength": 100,
            "unit": 50
        }

        result = {}

        for key, max_length in fields.items():

            value = data.get(key, "")

            if not isinstance(value, str):
                raise ValueError("Thông tin thuốc không hợp lệ.")

            value = value.strip()

            if len(value) > max_length:
                raise ValueError(
                    f"Trường {key} vượt quá {max_length} ký tự."
                )

            result[key] = value

        result["code"] = result["code"].upper()

        if not result["code"]:
            raise ValueError("Vui lòng nhập mã thuốc.")

        if not result["name"]:
            raise ValueError("Vui lòng nhập tên thuốc.")

        if not result["unit"]:
            raise ValueError("Vui lòng nhập đơn vị tính.")

        try:
            price = Decimal(str(data.get("price", 0)))

            if (
                not price.is_finite()
                or price < 0
                or price > Decimal("9999999999999999.99")
                or price != price.quantize(Decimal("0.01"))
            ):
                raise ValueError()

        except (InvalidOperation, ValueError, TypeError):
            raise ValueError("Đơn giá thuốc không hợp lệ.")

        active = data.get("active", False)

        if not isinstance(active, bool):
            raise ValueError("Trạng thái thuốc không hợp lệ.")

        def parse_ids(key):

            values = data.get(key, [])

            if not isinstance(values, list):
                raise ValueError("Danh sách liên kết không hợp lệ.")

            if any(
                type(x) is not int or x <= 0
                for x in values
            ):
                raise ValueError("Mã liên kết không hợp lệ.")

            return sorted(set(values))

        specialty_ids = parse_ids("specialty_ids")
        service_ids = parse_ids("service_ids")

        if active and price <= 0:
            raise ValueError(
                "Thuốc hoạt động phải có đơn giá lớn hơn 0."
            )

        if active and not specialty_ids:
            raise ValueError(
                "Thuốc hoạt động phải có ít nhất một chuyên khoa."
            )

        description = data.get("description", "")

        if not isinstance(description, str):
            raise ValueError("Mô tả không hợp lệ.")

        result.update({
            "price": price,
            "active": active,
            "description": description.strip(),
            "specialty_ids": specialty_ids,
            "service_ids": service_ids
        })

        return result


    def validate_medicine_links(cur, data):

        for specialty_id in data["specialty_ids"]:

            cur.execute("""
                SELECT Id
                FROM dbo.ChuyenKhoa
                WHERE Id = ?
            """, (specialty_id,))

            if cur.fetchone() is None:
                raise ValueError(
                    "Chuyên khoa không tồn tại."
                )

        for service_id in data["service_ids"]:

            cur.execute("""
                SELECT ChuyenKhoaId
                FROM dbo.DichVuKham
                WHERE Id = ?
            """, (service_id,))

            row = cur.fetchone()

            if row is None:
                raise ValueError("Dịch vụ không tồn tại.")

            if row.ChuyenKhoaId not in data["specialty_ids"]:
                raise ValueError(
                    "Dịch vụ không thuộc chuyên khoa đã chọn."
                )


    def save_medicine_links(cur, medicine_id, data):

        cur.execute("""
            DELETE FROM dbo.ThuocDichVu
            WHERE ThuocId = ?
        """, (medicine_id,))

        cur.execute("""
            DELETE FROM dbo.ThuocChuyenKhoa
            WHERE ThuocId = ?
        """, (medicine_id,))

        for specialty_id in data["specialty_ids"]:

            cur.execute("""
                INSERT INTO dbo.ThuocChuyenKhoa
                    (ThuocId, ChuyenKhoaId)
                VALUES (?, ?)
            """, (medicine_id, specialty_id))

        for service_id in data["service_ids"]:

            cur.execute("""
                INSERT INTO dbo.ThuocDichVu
                    (ThuocId, DichVuId)
                VALUES (?, ?)
            """, (medicine_id, service_id))

    # ==========================================
    # API THÊM VÀ SỬA THUỐC
    # ==========================================

    @app.post("/api/admin/medicines")
    @app.put("/api/admin/medicines/<int:medicine_id>")
    @admin_required
    def save_medicine(medicine_id=None):

        if not valid_medicine_csrf():
            return jsonify(
                success=False,
                message="Phiên bảo mật không hợp lệ."
            ), 403

        conn = None

        try:

            data = validate_medicine(
                request.get_json(silent=True)
            )

            conn = get_db_connection()
            cur = conn.cursor()

            # Kiểm tra thuốc tồn tại khi chỉnh sửa
            if medicine_id is not None:

                cur.execute("""
                    SELECT Id
                    FROM dbo.Thuoc WITH (UPDLOCK, HOLDLOCK)
                    WHERE Id = ?
                """, (medicine_id,))

                if cur.fetchone() is None:
                    return jsonify(
                        success=False,
                        message="Không tìm thấy thuốc."
                    ), 404

            # Kiểm tra trùng mã thuốc
            cur.execute("""
                SELECT Id
                FROM dbo.Thuoc WITH (UPDLOCK, HOLDLOCK)
                WHERE MaThuoc = ?
                  AND Id <> ?
            """, (data["code"], medicine_id or 0))

            if cur.fetchone() is not None:
                return jsonify(
                    success=False,
                    message="Mã thuốc đã tồn tại."
                ), 409

            validate_medicine_links(cur, data)

            values = (
                data["code"],
                data["name"],
                data["ingredient"] or None,
                data["strength"] or None,
                data["unit"],
                data["price"],
                data["description"] or None,
                int(data["active"])
            )

            is_new = medicine_id is None

            if is_new:

                cur.execute("""
                    INSERT INTO dbo.Thuoc (
                        MaThuoc,
                        TenThuoc,
                        HoatChat,
                        HamLuong,
                        DonViTinh,
                        DonGia,
                        MoTa,
                        TrangThai,
                        NgayTao
                    )
                    OUTPUT INSERTED.Id
                    VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?,
                        SYSDATETIME()
                    )
                """, values)

                medicine_id = cur.fetchone()[0]

            else:

                cur.execute("""
                    UPDATE dbo.Thuoc
                    SET
                        MaThuoc = ?,
                        TenThuoc = ?,
                        HoatChat = ?,
                        HamLuong = ?,
                        DonViTinh = ?,
                        DonGia = ?,
                        MoTa = ?,
                        TrangThai = ?,
                        NgayCapNhat = SYSDATETIME()
                    WHERE Id = ?
                """, values + (medicine_id,))

            save_medicine_links(
                cur, medicine_id, data
            )

            conn.commit()

            return jsonify(
                success=True,
                id=medicine_id,
                message=(
                    "Thêm thuốc thành công."
                    if is_new else
                    "Cập nhật thuốc thành công."
                )
            ), 201 if is_new else 200

        except ValueError as error:

            if conn:
                conn.rollback()

            return jsonify(
                success=False,
                message=str(error)
            ), 400

        except Exception:

            if conn:
                conn.rollback()

            app.logger.exception("Lỗi lưu thuốc")

            return jsonify(
                success=False,
                message="Không thể lưu thuốc."
            ), 500

        finally:

            if conn:
                conn.close()

    # ==========================================
    # API BẬT / TẮT THUỐC
    # ==========================================

    @app.patch("/api/admin/medicines/<int:medicine_id>/status")
    @admin_required
    def update_medicine_status(medicine_id):

        if not valid_medicine_csrf():
            return jsonify(
                success=False,
                message="Phiên bảo mật không hợp lệ."
            ), 403

        data = request.get_json(silent=True)

        if (
            not isinstance(data, dict)
            or not isinstance(data.get("active"), bool)
        ):
            return jsonify(
                success=False,
                message="Trạng thái không hợp lệ."
            ), 400

        active = data["active"]
        conn = None

        try:

            conn = get_db_connection()
            cur = conn.cursor()

            cur.execute("""
                SELECT Id, DonGia
                FROM dbo.Thuoc WITH (UPDLOCK, HOLDLOCK)
                WHERE Id = ?
            """, (medicine_id,))

            row = cur.fetchone()

            if row is None:
                return jsonify(
                    success=False,
                    message="Không tìm thấy thuốc."
                ), 404

            if active:

                if row.DonGia is None or row.DonGia <= 0:
                    raise ValueError(
                        "Cần cập nhật đơn giá trước khi bật thuốc."
                    )

                cur.execute("""
                    SELECT COUNT(*)
                    FROM dbo.ThuocChuyenKhoa
                    WHERE ThuocId = ?
                """, (medicine_id,))

                if cur.fetchone()[0] == 0:
                    raise ValueError(
                        "Thuốc chưa được gán chuyên khoa."
                    )

            cur.execute("""
                UPDATE dbo.Thuoc
                SET TrangThai = ?,
                    NgayCapNhat = SYSDATETIME()
                WHERE Id = ?
            """, (int(active), medicine_id))

            conn.commit()

            return jsonify(
                success=True,
                message=(
                    "Đã bật hoạt động thuốc."
                    if active else
                    "Đã ngừng hoạt động thuốc."
                )
            )

        except ValueError as error:

            if conn:
                conn.rollback()

            return jsonify(
                success=False,
                message=str(error)
            ), 400

        except Exception:

            if conn:
                conn.rollback()

            app.logger.exception("Lỗi cập nhật trạng thái thuốc")

            return jsonify(
                success=False,
                message="Không thể cập nhật trạng thái."
            ), 500

        finally:

            if conn:
                conn.close()

    # ==========================================
    # API XÓA THUỐC
    # ==========================================

    @app.delete("/api/admin/medicines/<int:medicine_id>")
    @admin_required
    def delete_medicine(medicine_id):

        if not valid_medicine_csrf():
            return jsonify(
                success=False,
                message="Phiên bảo mật không hợp lệ."
            ), 403

        conn = None

        try:

            conn = get_db_connection()
            cur = conn.cursor()

            cur.execute("""
                SELECT Id
                FROM dbo.Thuoc WITH (UPDLOCK, HOLDLOCK)
                WHERE Id = ?
            """, (medicine_id,))

            if cur.fetchone() is None:
                return jsonify(
                    success=False,
                    message="Không tìm thấy thuốc."
                ), 404

            cur.execute("""
                SELECT TOP 1 Id
                FROM dbo.ChiTietDonThuoc
                    WITH (UPDLOCK, HOLDLOCK)
                WHERE ThuocId = ?
            """, (medicine_id,))

            if cur.fetchone() is not None:

                return jsonify(
                    success=False,
                    message=(
                        "Thuốc đã được kê đơn, không thể xóa. "
                        "Hãy ngừng hoạt động thuốc."
                    )
                ), 409

            cur.execute("""
                DELETE FROM dbo.ThuocDichVu
                WHERE ThuocId = ?
            """, (medicine_id,))

            cur.execute("""
                DELETE FROM dbo.ThuocChuyenKhoa
                WHERE ThuocId = ?
            """, (medicine_id,))

            cur.execute("""
                DELETE FROM dbo.Thuoc
                WHERE Id = ?
            """, (medicine_id,))

            conn.commit()

            return jsonify(
                success=True,
                message="Xóa thuốc thành công."
            )

        except pyodbc.IntegrityError:

            if conn:
                conn.rollback()

            return jsonify(
                success=False,
                message="Thuốc đang được sử dụng, không thể xóa."
            ), 409

        except Exception:

            if conn:
                conn.rollback()

            app.logger.exception("Lỗi xóa thuốc")

            return jsonify(
                success=False,
                message="Không thể xóa thuốc."
            ), 500

        finally:

            if conn:
                conn.close()
