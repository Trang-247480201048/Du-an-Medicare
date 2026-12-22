
from datetime import date
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
import os

from flask import (
    request, jsonify, render_template, send_file
)

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer,
    Table, TableStyle
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


def empty_stats():
    return {
        "total": 0,
        "pending": 0,
        "confirmed": 0,
        "completed": 0,
        "cancelled": 0,
        "noshow": 0,
        "other": 0
    }


def add_status(stats, status):
    mapping = {
        "Chờ xác nhận": "pending",
        "Đã xác nhận": "confirmed",
        "Hoàn tất": "completed",
        "Đã hủy": "cancelled",
        "Không đến": "noshow"
    }

    stats["total"] += 1
    stats[mapping.get(status, "other")] += 1


def add_rates(stats):
    total = stats["total"]

    stats["cancel_rate"] = round(
        stats["cancelled"] * 100 / total, 2
    ) if total else 0

    stats["noshow_rate"] = round(
        stats["noshow"] * 100 / total, 2
    ) if total else 0

    return stats


def register_reports(app, get_db_connection, admin_required):

    def load_report():
        start = request.args.get("start", "").strip()
        end = request.args.get("end", "").strip()
        specialty = request.args.get("specialty", "").strip()
        doctor = request.args.get("doctor", "").strip()

        try:
            start_date = date.fromisoformat(start) if start else None
            end_date = date.fromisoformat(end) if end else None

            if start_date and end_date and start_date > end_date:
                raise ValueError()

            specialty_id = int(specialty) if specialty else None
            doctor_id = int(doctor) if doctor else None

            if specialty_id is not None and specialty_id <= 0:
                raise ValueError()

            if doctor_id is not None and doctor_id <= 0:
                raise ValueError()

        except ValueError:
            raise ValueError("Bộ lọc báo cáo không hợp lệ.")

        sql = """
            SELECT
                lh.BacSiId,
                COALESCE(
                    NULLIF(lh.BacSi, N''),
                    N'Chưa phân bác sĩ'
                ) AS TenBacSi,
                ck.Id AS ChuyenKhoaId,
                COALESCE(
                    ck.TenChuyenKhoa,
                    N'Chưa phân khoa'
                ) AS ChuyenKhoa,
                lh.TrangThai
            FROM dbo.LichHen lh
            LEFT JOIN dbo.BacSi bs
                ON lh.BacSiId = bs.Id
            LEFT JOIN dbo.ChuyenKhoa ck
                ON bs.ChuyenKhoaId = ck.Id
            WHERE 1 = 1
        """

        params = []

        if start_date:
            sql += " AND lh.NgayKham >= ?"
            params.append(start_date)

        if end_date:
            sql += " AND lh.NgayKham <= ?"
            params.append(end_date)

        if specialty_id is not None:
            sql += " AND ck.Id = ?"
            params.append(specialty_id)

        if doctor_id is not None:
            sql += " AND lh.BacSiId = ?"
            params.append(doctor_id)

        conn = get_db_connection()

        try:
            cur = conn.cursor()
            cur.execute(sql, params)
            rows = cur.fetchall()

            summary = empty_stats()
            by_specialty = defaultdict(empty_stats)
            by_doctor = defaultdict(empty_stats)

            for row in rows:
                status = (row.TrangThai or "").strip()

                add_status(summary, status)

                add_status(
                    by_specialty[row.ChuyenKhoa],
                    status
                )

                key = (
                    row.BacSiId,
                    row.TenBacSi,
                    row.ChuyenKhoa
                )

                add_status(by_doctor[key], status)

            specialties = [
                {
                    "name": name,
                    **add_rates(stats)
                }
                for name, stats in by_specialty.items()
            ]

            doctors = [
                {
                    "id": key[0],
                    "name": key[1],
                    "specialty": key[2],
                    **add_rates(stats)
                }
                for key, stats in by_doctor.items()
            ]

            specialties.sort(
                key=lambda x: x["total"], reverse=True
            )

            doctors.sort(
                key=lambda x: x["total"], reverse=True
            )

            return {
                "success": True,
                "summary": add_rates(summary),
                "specialties": specialties,
                "doctors": doctors,
                "filters": {
                    "start": start,
                    "end": end,
                    "specialty": specialty,
                    "doctor": doctor
                }
            }

        finally:
            conn.close()

    # Trang giao diện báo cáo
    @app.get("/bao-cao")
    @admin_required
    def reports_page():
        return render_template("bao-cao.html")

    # API lấy danh mục bộ lọc
    @app.get("/api/reports/options")
    @admin_required
    def report_options():
        conn = get_db_connection()

        try:
            cur = conn.cursor()

            cur.execute("""
                SELECT Id, TenChuyenKhoa
                FROM dbo.ChuyenKhoa
                ORDER BY TenChuyenKhoa
            """)

            specialties = [
                {"id": r[0], "name": r[1]}
                for r in cur.fetchall()
            ]

            cur.execute("""
                SELECT DISTINCT
                    lh.BacSiId,
                    lh.BacSi,
                    bs.ChuyenKhoaId
                FROM dbo.LichHen lh
                INNER JOIN dbo.BacSi bs
                    ON lh.BacSiId = bs.Id
                WHERE lh.BacSiId IS NOT NULL
                ORDER BY lh.BacSi
            """)

            doctors = [
                {
                    "id": r[0],
                    "name": r[1],
                    "specialty_id": r[2]
                }
                for r in cur.fetchall()
            ]

            return jsonify({
                "success": True,
                "specialties": specialties,
                "doctors": doctors
            })

        finally:
            conn.close()

    # API thống kê
    @app.get("/api/reports")
    @admin_required
    def report_data():
        try:
            return jsonify(load_report())

        except ValueError as e:
            return jsonify({
                "success": False,
                "message": str(e)
            }), 400

        except Exception:
            app.logger.exception("Lỗi báo cáo")

            return jsonify({
                "success": False,
                "message": "Không tải được báo cáo."
            }), 500

    # Xuất Excel
    @app.get("/api/reports/excel")
    @admin_required
    def report_excel():
        try:
            data = load_report()

            wb = Workbook()
            ws = wb.active
            ws.title = "Tong quan"

            summary = data["summary"]

            ws.append(["MEDICARE - BÁO CÁO THỐNG KÊ"])
            ws.merge_cells("A1:B1")

            ws.append(["Từ ngày", data["filters"]["start"] or "Tất cả"])
            ws.append(["Đến ngày", data["filters"]["end"] or "Tất cả"])
            ws.append(["Chỉ số", "Giá trị"])

            metrics = [
                ("Tổng lịch hẹn", summary["total"]),
                ("Chờ xác nhận", summary["pending"]),
                ("Đã xác nhận", summary["confirmed"]),
                ("Hoàn tất", summary["completed"]),
                ("Đã hủy", summary["cancelled"]),
                ("Không đến", summary["noshow"]),
                ("Trạng thái khác", summary["other"]),
                ("Tỷ lệ hủy", summary["cancel_rate"] / 100),
                ("Tỷ lệ không đến", summary["noshow_rate"] / 100)
            ]

            for item in metrics:
                ws.append(item)

            ws["B12"].number_format = "0.00%"
            ws["B13"].number_format = "0.00%"

            def safe_text(value):
                value = str(value or "")

                if value.startswith(("=", "+", "-", "@")):
                    return "'" + value

                return value

            def detail_sheet(name, records, is_doctor=False):
                sheet = wb.create_sheet(name)

                headers = ["Bác sĩ", "Chuyên khoa"] if is_doctor else [
                    "Chuyên khoa"
                ]

                headers += [
                    "Tổng lịch",
                    "Chờ xác nhận",
                    "Đã xác nhận",
                    "Hoàn tất",
                    "Đã hủy",
                    "Không đến",
                    "Khác",
                    "Tỷ lệ hủy",
                    "Tỷ lệ không đến"
                ]

                sheet.append(headers)

                for r in records:
                    values = [safe_text(r["name"])]

                    if is_doctor:
                        values.append(safe_text(r["specialty"]))

                    values += [
                        r["total"],
                        r["pending"],
                        r["confirmed"],
                        r["completed"],
                        r["cancelled"],
                        r["noshow"],
                        r["other"],
                        r["cancel_rate"] / 100,
                        r["noshow_rate"] / 100
                    ]

                    sheet.append(values)

                    for col in (
                        len(headers) - 1,
                        len(headers)
                    ):
                        sheet.cell(
                            sheet.max_row, col
                        ).number_format = "0.00%"

                sheet.freeze_panes = "A2"
                sheet.auto_filter.ref = sheet.dimensions

                return sheet

            detail_sheet(
                "Theo chuyen khoa",
                data["specialties"]
            )

            detail_sheet(
                "Theo bac si",
                data["doctors"],
                True
            )

            for sheet in wb.worksheets:
                header_row = 4 if sheet == ws else 1

                for cell in sheet[header_row]:
                    cell.fill = PatternFill(
                        "solid", fgColor="0F766E"
                    )
                    cell.font = Font(
                        bold=True, color="FFFFFF"
                    )
                    cell.alignment = Alignment(
                        horizontal="center",
                        vertical="center",
                        wrap_text=True
                    )

                sheet.row_dimensions[header_row].height = 32

                for column in sheet.columns:
                    col_index = column[0].column
                    max_length = max(
                        len(str(c.value or ""))
                        for c in column
                    )

                    sheet.column_dimensions[
                        get_column_letter(col_index)
                    ].width = min(max(max_length + 4, 14), 42)

            ws["A1"].font = Font(
                bold=True, size=16, color="0F766E"
            )

            output = BytesIO()
            wb.save(output)
            output.seek(0)

            return send_file(
                output,
                as_attachment=True,
                download_name="MediCare_BaoCao.xlsx",
                mimetype=(
                    "application/vnd.openxmlformats-"
                    "officedocument.spreadsheetml.sheet"
                )
            )

        except ValueError as e:
            return jsonify({
                "success": False,
                "message": str(e)
            }), 400

        except Exception:
            app.logger.exception("Lỗi xuất Excel")

            return jsonify({
                "success": False,
                "message": "Không xuất được Excel."
            }), 500

    # Xuất PDF tiếng Việt
    @app.get("/api/reports/pdf")
    @admin_required
    def report_pdf():
        try:
            data = load_report()

            font_dir = Path(
                os.environ.get("WINDIR", r"C:\Windows")
            ) / "Fonts"

            regular = font_dir / "arial.ttf"
            bold = font_dir / "arialbd.ttf"

            if not regular.exists() or not bold.exists():
                return jsonify({
                    "success": False,
                    "message": "Không tìm thấy font Arial tiếng Việt."
                }), 500

            pdfmetrics.registerFont(
                TTFont("MCArial", str(regular))
            )

            pdfmetrics.registerFont(
                TTFont("MCArialBold", str(bold))
            )

            output = BytesIO()

            doc = SimpleDocTemplate(
                output,
                pagesize=landscape(A4),
                rightMargin=30,
                leftMargin=30,
                topMargin=30,
                bottomMargin=30
            )

            title_style = ParagraphStyle(
                "MCTitle",
                fontName="MCArialBold",
                fontSize=20,
                leading=25,
                textColor=colors.HexColor("#0F766E")
            )

            normal = ParagraphStyle(
                "MCNormal",
                fontName="MCArial",
                fontSize=10,
                leading=15
            )

            heading = ParagraphStyle(
                "MCHeading",
                fontName="MCArialBold",
                fontSize=13,
                leading=19,
                textColor=colors.HexColor("#0F766E")
            )

            story = [
                Paragraph(
                    "MEDICARE - BÁO CÁO THỐNG KÊ",
                    title_style
                ),
                Spacer(1, 12),
                Paragraph(
                    "Từ ngày: " +
                    escape(data["filters"]["start"] or "Tất cả") +
                    " | Đến ngày: " +
                    escape(data["filters"]["end"] or "Tất cả"),
                    normal
                ),
                Spacer(1, 12)
            ]

            s = data["summary"]

            story.append(Paragraph(
                f"Tổng lịch hẹn: {s['total']} | "
                f"Hoàn tất: {s['completed']} | "
                f"Đã hủy: {s['cancelled']} | "
                f"Không đến: {s['noshow']}",
                normal
            ))

            story.append(Paragraph(
                f"Tỷ lệ hủy: {s['cancel_rate']:.2f}% | "
                f"Tỷ lệ không đến: {s['noshow_rate']:.2f}%",
                normal
            ))

            story.append(Paragraph(
                "Tỷ lệ được tính trên tổng lịch hẹn trong bộ lọc.",
                normal
            ))

            def append_table(title, records, is_doctor=False):
                story.append(Spacer(1, 18))
                story.append(Paragraph(title, heading))
                story.append(Spacer(1, 8))

                headers = ["Bác sĩ", "Chuyên khoa"] if is_doctor else [
                    "Chuyên khoa"
                ]

                headers += [
                    "Tổng", "Chờ XN", "Đã XN",
                    "Đã khám", "Hủy", "Không đến", "Khác"
                ]

                table_rows = [headers]

                for r in records:
                    row = [
                        Paragraph(escape(r["name"]), normal)
                    ]

                    if is_doctor:
                        row.append(Paragraph(
                            escape(r["specialty"]), normal
                        ))

                    row += [
                        r["total"],
                        r["pending"],
                        r["confirmed"],
                        r["completed"],
                        r["cancelled"],
                        r["noshow"],
                        r["other"]
                    ]

                    table_rows.append(row)

                widths = (
                    [155, 120] + [65] * 7
                    if is_doctor
                    else [200] + [70] * 7
                )

                table = Table(
                    table_rows,
                    colWidths=widths,
                    repeatRows=1
                )

                table.setStyle(TableStyle([
                    ("FONTNAME", (0, 0), (-1, -1), "MCArial"),
                    ("FONTNAME", (0, 0), (-1, 0), "MCArialBold"),
                    ("BACKGROUND", (0, 0), (-1, 0),
                     colors.HexColor("#0F766E")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 10),
                    ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4,
                     colors.HexColor("#DCE7E7")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                     [colors.white, colors.HexColor("#F1F7F7")])
                ]))

                story.append(table)

            append_table(
                "1. Thống kê theo chuyên khoa",
                data["specialties"]
            )

            append_table(
                "2. Thống kê theo bác sĩ",
                data["doctors"],
                True
            )

            doc.build(story)
            output.seek(0)

            return send_file(
                output,
                as_attachment=True,
                download_name="MediCare_BaoCao.pdf",
                mimetype="application/pdf"
            )

        except ValueError as e:
            return jsonify({
                "success": False,
                "message": str(e)
            }), 400

        except Exception:
            app.logger.exception("Lỗi xuất PDF")

            return jsonify({
                "success": False,
                "message": "Không xuất được PDF."
            }), 500
