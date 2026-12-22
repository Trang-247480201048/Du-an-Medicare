from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app, abort
from huy_lich_common import lock_booking, token, valid_token, fail
from email_gia_lap import ghi_email_gia_lap

def notify(cur,uid,appointment_id,subject,body,kind,event):
    if uid is None: return False
    return ghi_email_gia_lap(cur,tai_khoan_id=uid,lich_hen_id=appointment_id,tieu_de=subject,noi_dung=body,loai=kind,ma_su_kien=event)

def direct_cancel(get_connection,code):
    from flask import jsonify
    if not valid_token('admin_cancel_csrf',request.headers.get('X-Cancel-CSRF','')):
        return fail('Hãy mở Quản lý lịch hẹn để hủy và nhập lý do.',403)
    data=request.get_json(silent=True) or {}
    reason=data.get('reason','') if isinstance(data,dict) else ''
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=1000: return fail('Vui lòng nhập lý do hủy (tối đa 1000 ký tự).',400)
    try:
        if not code.startswith('LH-'): raise ValueError()
        aid=int(code[3:])
    except ValueError: return fail('Mã lịch không hợp lệ.',400)
    conn=get_connection()
    try:
        cur=conn.cursor(); row=lock_booking(cur,aid)
        if not row: return fail('Không tìm thấy lịch.',404)
        if not row[1]: return fail('Lịch đã qua giờ, tiếp nhận hoặc không còn đủ điều kiện hủy.')
        cur.execute("SELECT Id FROM dbo.YeuCauHuyLich WHERE LichHenId=? AND TrangThai=N'PENDING'",(aid,))
        if cur.fetchone(): return fail('Lịch có yêu cầu hủy đang chờ. Hãy xử lý ở mục Yêu cầu hủy lịch.')
        cur.execute("UPDATE dbo.LichHen SET TrangThai=N'Đã hủy', LyDoHuy=?,NgayHuy=SYSDATETIME(),NguoiHuy=? WHERE Id=?",(reason.strip(),session.get('admin_username','admin'),aid))
        # Lưu lịch sử hủy trực tiếp đối với lịch có chủ sở hữu.
        if row[0] is not None:
            cur.execute("INSERT INTO dbo.YeuCauHuyLich(LichHenId,TaiKhoanId,LyDo,TrangThai,LyDoXuLy,NguoiXuLy,NgayXuLy) VALUES (?,?,N'Admin hủy trực tiếp',N'APPROVED',?,?,SYSDATETIME())",(aid,row[0],reason.strip(),session.get('admin_username','admin')))
        mailed=notify(cur,row[0],aid,'Lịch khám đã được Admin hủy',f'Lịch LH-{aid:06d} đã bị hủy. Lý do: {reason.strip()}','ADMIN_HUY',f'direct-cancel:{aid}')
        conn.commit(); return jsonify(success=True,status='Đã hủy',message='Đã hủy lịch.'+(' Đã lưu email giả lập.' if mailed else ' Không có email/chủ sở hữu hợp lệ.'))
    except Exception:
        conn.rollback(); current_app.logger.exception('Lỗi hủy trực tiếp'); return fail('Không thể hủy lịch.',500)
    finally: conn.close()

def register_admin_cancel(app,get_connection,admin_required):
    bp=Blueprint('admin_cancel',__name__)
    @app.context_processor
    def cancellation_context():
        if not session.get('admin_logged_in'): return {}
        conn=None
        try:
            conn=get_connection(); cur=conn.cursor(); cur.execute("SELECT COUNT(*) FROM dbo.YeuCauHuyLich WHERE TrangThai=N'PENDING'"); count=cur.fetchone()[0]
        except Exception: count=None
        finally:
            if conn: conn.close()
        return {'cancel_count':count,'cancel_csrf':token('admin_cancel_csrf')}
    @bp.get('/yeu-cau-huy-lich')
    @admin_required
    def index():
        conn=get_connection()
        try:
            cur=conn.cursor(); cur.execute("""SELECT y.Id,y.LichHenId,lh.HoTen,lh.BacSi,lh.NgayKham,lh.GioKham,y.LyDo,y.TrangThai,y.NgayTao,y.LyDoXuLy,lh.TrangThai
            FROM dbo.YeuCauHuyLich y JOIN dbo.LichHen lh ON lh.Id=y.LichHenId
            ORDER BY CASE WHEN y.TrangThai=N'PENDING' THEN 0 ELSE 1 END,y.Id DESC""")
            rows=cur.fetchall()
        finally: conn.close()
        return render_template('yeu-cau-huy-lich.html',rows=rows,today=__import__('datetime').date.today().strftime('%d/%m/%Y'),admin_username=session.get('admin_username','admin'))
    @bp.post('/yeu-cau-huy-lich/<int:rid>/xu-ly')
    @admin_required
    def decide(rid):
        if not valid_token('admin_cancel_csrf',request.form.get('csrf_token','')): abort(403)
        decision=request.form.get('decision'); reason=request.form.get('reason','').strip()
        if decision not in ('APPROVED','REJECTED') or not 1<=len(reason)<=1000:
            flash('Nhập lý do xử lý hợp lệ.','error'); return redirect(url_for('admin_cancel.index'))
        conn=get_connection()
        try:
            cur=conn.cursor(); cur.execute('SELECT LichHenId FROM dbo.YeuCauHuyLich WHERE Id=?',(rid,)); first=cur.fetchone()
            if not first: raise ValueError('Không tìm thấy yêu cầu.')
            aid=first[0]; booking=lock_booking(cur,aid)
            cur.execute('SELECT TaiKhoanId,TrangThai FROM dbo.YeuCauHuyLich WITH (UPDLOCK,HOLDLOCK) WHERE Id=?',(rid,)); row=cur.fetchone()
            if not booking or not row or row[1]!='PENDING' or booking[0]!=row[0]: raise ValueError('Yêu cầu đã được xử lý hoặc không hợp lệ.')
            if decision=='APPROVED':
                if not booking[1]: raise ValueError('Lịch không còn đủ điều kiện hủy. Hãy từ chối yêu cầu và ghi lý do.')
                cur.execute("UPDATE dbo.LichHen SET TrangThai=N'Đã hủy', LyDoHuy=?,NgayHuy=SYSDATETIME(),NguoiHuy=? WHERE Id=?",(reason.strip(),session.get('admin_username','admin'),aid))
            cur.execute('UPDATE dbo.YeuCauHuyLich SET TrangThai=?,LyDoXuLy=?,NguoiXuLy=?,NgayXuLy=SYSDATETIME() WHERE Id=?',(decision,reason,session.get('admin_username','admin'),rid))
            subject='Yêu cầu hủy lịch đã được phê duyệt' if decision=='APPROVED' else 'Yêu cầu hủy lịch bị từ chối'
            body=f'{subject}. Mã lịch LH-{aid:06d}. Lý do xử lý: {reason}.'+(' Lịch đã hủy.' if decision=='APPROVED' else ' Trạng thái lịch khám được giữ nguyên.')
            mailed=notify(cur,row[0],aid,subject,body,'KET_QUA_HUY',f'cancel-result:{rid}')
            conn.commit(); flash('Đã xử lý yêu cầu.'+(' Đã lưu email giả lập.' if mailed else ' Tài khoản không có email hợp lệ.'),'success')
        except ValueError as e: conn.rollback(); flash(str(e),'error')
        except Exception: conn.rollback(); current_app.logger.exception('Lỗi xử lý hủy'); flash('Không thể xử lý yêu cầu.','error')
        finally: conn.close()
        return redirect(url_for('admin_cancel.index'))
    app.register_blueprint(bp)
