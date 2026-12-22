
import secrets
import pyodbc

from flask import (
    render_template, request, jsonify, session
)


def register_rooms(app, get_db_connection, admin_required):

    @app.get("/phong-kham")
    @admin_required
    def rooms_page():
        if not session.get("room_csrf"):
            session["room_csrf"] = secrets.token_urlsafe(32)

        return render_template(
            "phong-kham.html",
            room_csrf=session["room_csrf"],
            admin_username=session.get("admin_username", "Admin")
        )

    @app.get("/api/rooms")
    @admin_required
    def get_rooms():
        conn = get_db_connection()

        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT
                    pk.Id,
                    pk.MaPhong,
                    pk.TenPhong,
                    pk.ViTri,
                    pk.MoTa,
                    pk.TrangThai,
                    COUNT(bs.Id) AS SoBacSi
                FROM dbo.PhongKham pk
                LEFT JOIN dbo.BacSi bs
                    ON bs.PhongKhamId = pk.Id
                GROUP BY
                    pk.Id, pk.MaPhong, pk.TenPhong,
                    pk.ViTri, pk.MoTa, pk.TrangThai
                ORDER BY pk.Id
            """)

            rooms = [
                {
                    "id": r.Id,
                    "code": r.MaPhong,
                    "name": r.TenPhong,
                    "location": r.ViTri or "",
                    "description": r.MoTa or "",
                    "active": bool(r.TrangThai),
                    "doctor_count": r.SoBacSi
                }
                for r in cur.fetchall()
            ]

            return jsonify(success=True, data=rooms)

        finally:
            conn.close()

    def fail(message, status=400):
        return jsonify(
            success=False,
            message=message
        ), status

    def valid_csrf():
        expected = session.get("room_csrf", "")
        supplied = request.headers.get("X-Room-CSRF", "")

        return bool(expected) and secrets.compare_digest(
            expected, supplied
        )

    def read_room():
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            raise ValueError("Dữ liệu không hợp lệ.")

        fields = {}

        for key, limit in [
            ("code", 20),
            ("name", 50),
            ("location", 200),
            ("description", 500)
        ]:
            value = data.get(key, "")

            if not isinstance(value, str):
                raise ValueError("Dữ liệu không hợp lệ.")

            value = value.strip()

            if len(value) > limit:
                raise ValueError(
                    f"Trường {key} vượt quá {limit} ký tự."
                )

            fields[key] = value

        if not fields["code"] or not fields["name"]:
            raise ValueError("Nhập đầy đủ mã và tên phòng.")

        fields["code"] = fields["code"].upper()

        active = data.get("active", True)

        if not isinstance(active, bool):
            raise ValueError("Trạng thái không hợp lệ.")

        fields["active"] = active

        return fields

    def save_room(room_id=None):
        if not valid_csrf():
            return fail("Phiên bảo mật không hợp lệ.", 403)

        try:
            data = read_room()
        except ValueError as exc:
            return fail(str(exc))

        conn = get_db_connection()

        try:
            cur = conn.cursor()

            cur.execute("""
                SET TRANSACTION ISOLATION LEVEL SERIALIZABLE
            """)

            if room_id is not None:
                cur.execute("""
                    SELECT Id
                    FROM dbo.PhongKham WITH (UPDLOCK, HOLDLOCK)
                    WHERE Id = ?
                """, room_id)

                if not cur.fetchone():
                    return fail("Không tìm thấy phòng khám.", 404)

            cur.execute("""
                SELECT COUNT(*)
                FROM dbo.PhongKham WITH (UPDLOCK, HOLDLOCK)
                WHERE (MaPhong = ? OR TenPhong = ?)
                  AND Id <> ?
            """, data["code"], data["name"], room_id or 0)

            if cur.fetchone()[0] > 0:
                return fail("Mã hoặc tên phòng đã tồn tại.", 409)

            if room_id is None:
                cur.execute("""
                    INSERT INTO dbo.PhongKham
                    (MaPhong, TenPhong, ViTri, MoTa, TrangThai)
                    VALUES (?, ?, ?, ?, ?)
                """,
                    data["code"],
                    data["name"],
                    data["location"],
                    data["description"],
                    data["active"]
                )

            else:
                if not data["active"]:
                    cur.execute("""
                        SELECT COUNT(*)
                        FROM dbo.BacSi WITH (UPDLOCK, HOLDLOCK)
                        WHERE PhongKhamId = ?
                    """, room_id)

                    if cur.fetchone()[0] > 0:
                        return fail(
                            "Phòng đang được phân công cho bác sĩ.",
                            409
                        )

                cur.execute("""
                    UPDATE dbo.PhongKham
                    SET MaPhong = ?,
                        TenPhong = ?,
                        ViTri = ?,
                        MoTa = ?,
                        TrangThai = ?
                    WHERE Id = ?
                """,
                    data["code"],
                    data["name"],
                    data["location"],
                    data["description"],
                    data["active"],
                    room_id
                )

                # Đồng bộ cột tên phòng cũ
                cur.execute("""
                    UPDATE dbo.BacSi
                    SET PhongKham = ?
                    WHERE PhongKhamId = ?
                """, data["name"], room_id)

            conn.commit()

            return jsonify(
                success=True,
                message="Lưu phòng khám thành công."
            )

        except pyodbc.IntegrityError:
            return fail("Dữ liệu phòng khám bị trùng.", 409)

        except Exception:
            app.logger.exception("Lỗi lưu phòng khám")
            return fail("Không thể lưu phòng khám.", 500)

        finally:
            conn.rollback()
            conn.close()

    @app.post("/api/rooms")
    @admin_required
    def create_room():
        return save_room()

    @app.put("/api/rooms/<int:room_id>")
    @admin_required
    def update_room(room_id):
        return save_room(room_id)

    @app.delete("/api/rooms/<int:room_id>")
    @admin_required
    def delete_room(room_id):
        if not valid_csrf():
            return fail("Phiên bảo mật không hợp lệ.", 403)

        conn = get_db_connection()

        try:
            cur = conn.cursor()

            cur.execute("""
                SET TRANSACTION ISOLATION LEVEL SERIALIZABLE
            """)

            cur.execute("""
                SELECT Id
                FROM dbo.PhongKham WITH (UPDLOCK, HOLDLOCK)
                WHERE Id = ?
            """, room_id)

            if not cur.fetchone():
                return fail("Không tìm thấy phòng khám.", 404)

            cur.execute("""
                SELECT COUNT(*)
                FROM dbo.BacSi WITH (UPDLOCK, HOLDLOCK)
                WHERE PhongKhamId = ?
            """, room_id)

            if cur.fetchone()[0] > 0:
                return fail(
                    "Không thể xóa phòng đang có bác sĩ.",
                    409
                )

            cur.execute("""
                DELETE FROM dbo.PhongKham
                WHERE Id = ?
            """, room_id)

            conn.commit()

            return jsonify(
                success=True,
                message="Xóa phòng khám thành công."
            )

        except pyodbc.IntegrityError:
            return fail("Phòng khám đang được sử dụng.", 409)

        except Exception:
            app.logger.exception("Lỗi xóa phòng khám")
            return fail("Không thể xóa phòng khám.", 500)

        finally:
            conn.rollback()
            conn.close()
