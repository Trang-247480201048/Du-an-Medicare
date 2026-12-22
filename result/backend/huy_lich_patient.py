from flask import Blueprint, jsonify, request, session, current_app
from huy_lich_common import lock_booking, token, valid_token, fail
from email_gia_lap import ghi_email_gia_lap

def register_patient_cancel(app, get_connection):
    bp=Blueprint('patient_cancel',__name__)

    @bp.after_request
    def no_cache(response):
        response.headers['Cache-Control']='no-store'
        return response

    def account(cur):
        uid=session.get('user_id')
        if not uid: return None
        cur.execute("SELECT Id FROM dbo.TaiKhoanNguoiDung WHERE Id=? AND TrangThai=N'Hoạt động'",(uid,))
        row=cur.fetchone()
        return row[0] if row else None

    @bp.get('/api/cancel-requests')
    def list_requests():
        conn=get_connection()
        try:
            cur=conn.cursor(); uid=account(cur)
            if not uid: return fail('Vui lòng đăng nhập.',401)
            cur.execute("SELECT Id,LichHenId,TrangThai,LyDo,LyDoXuLy FROM dbo.YeuCauHuyLich WHERE TaiKhoanId=? ORDER BY Id DESC",(uid,))
            rows=cur.fetchall()
            return jsonify(success=True,csrf=token('patient_cancel_csrf'),requests=[dict(id=r[0],appointment_id=r[1],status=r[2],reason=r[3],resolution=r[4]) for r in rows])
        finally: conn.close()

    @bp.post('/api/cancel-requests/<int:appointment_id>')
    def create_request(appointment_id):
        if not valid_token('patient_cancel_csrf',request.headers.get('X-Cancel-CSRF','')): return fail('Phiên bảo mật không hợp lệ.',403)
        data=request.get_json(silent=True) or {}
        reason=data.get('reason','') if isinstance(data,dict) else ''
        if not isinstance(reason,str) or not 1<=len(reason.strip())<=1000: return fail('Nhập lý do từ 1 đến 1000 ký tự.',400)
        conn=get_connection()
        try:
            cur=conn.cursor(); uid=account(cur)
            if not uid: return fail('Vui lòng đăng nhập.',401)
            row=lock_booking(cur,appointment_id)
            if not row or row[0]!=uid: return fail('Không tìm thấy lịch thuộc tài khoản của bạn.',404)
            if not row[1]: return fail('Lịch đã qua giờ, đã tiếp nhận hoặc không còn đủ điều kiện hủy.')
            cur.execute("SELECT Id FROM dbo.YeuCauHuyLich WHERE LichHenId=? AND TrangThai=N'PENDING'",(appointment_id,))
            if cur.fetchone(): return fail('Lịch đang chờ duyệt hủy.')
            cur.execute("INSERT INTO dbo.YeuCauHuyLich(LichHenId,TaiKhoanId,LyDo) OUTPUT INSERTED.Id VALUES (?,?,?)",(appointment_id,uid,reason.strip()))
            rid=cur.fetchone()[0]
            mailed=ghi_email_gia_lap(cur,tai_khoan_id=uid,lich_hen_id=appointment_id,tieu_de='Đã tiếp nhận yêu cầu hủy lịch',noi_dung=f'Yêu cầu hủy lịch LH-{appointment_id:06d} đang chờ Admin xử lý. Lịch vẫn có hiệu lực cho đến khi được duyệt.',loai='YEU_CAU_HUY',ma_su_kien=f'cancel-request:{rid}')
            conn.commit()
            return jsonify(success=True,message='Đã gửi yêu cầu hủy.',email_saved=mailed),201
        except Exception:
            conn.rollback(); current_app.logger.exception('Lỗi gửi yêu cầu hủy'); return fail('Không thể lưu yêu cầu hủy.',500)
        finally: conn.close()

    @bp.get('/api/my-notifications')
    def inbox():
        conn=get_connection()
        try:
            cur=conn.cursor(); uid=account(cur)
            if not uid: return fail('Vui lòng đăng nhập.',401)
            cur.execute("SELECT TOP (100) Id,TieuDe,NoiDung,NgayTao,DaDoc,EmailNguoiNhan FROM dbo.ThongBaoEmailGiaLap WHERE TaiKhoanId=? ORDER BY Id DESC",(uid,))
            rows=cur.fetchall()
            cur.execute("SELECT COUNT(*) FROM dbo.ThongBaoEmailGiaLap WHERE TaiKhoanId=? AND DaDoc=0",(uid,))
            count=cur.fetchone()[0]
            return jsonify(success=True,unread=count,csrf=token('patient_cancel_csrf'),messages=[dict(id=r[0],subject=r[1],body=r[2],date=r[3].isoformat(),read=bool(r[4]),email=r[5]) for r in rows])
        finally: conn.close()

    @bp.post('/api/my-notifications/<int:message_id>/read')
    def mark_read(message_id):
        if not valid_token('patient_cancel_csrf',request.headers.get('X-Cancel-CSRF','')): return fail('Phiên bảo mật không hợp lệ.',403)
        conn=get_connection()
        try:
            cur=conn.cursor(); uid=account(cur)
            if not uid: return fail('Vui lòng đăng nhập.',401)
            cur.execute('UPDATE dbo.ThongBaoEmailGiaLap SET DaDoc=1 WHERE Id=? AND TaiKhoanId=?',(message_id,uid))
            if not cur.rowcount: return fail('Không tìm thấy thông báo.',404)
            conn.commit(); return jsonify(success=True)
        finally: conn.close()
    app.register_blueprint(bp)
