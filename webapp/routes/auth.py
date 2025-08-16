# file: routes/auth.py
from flask import Blueprint, render_template, request, flash, redirect, url_for, session
import hashlib
from sqlalchemy.orm import joinedload

# Tái sử dụng các module lõi của chúng ta
from webapp.core.database_utils import get_db_session
from webapp.core.database_setup import NguoiDung

# Tạo một Blueprint tên là 'auth'
auth_bp = Blueprint('auth', __name__)

def check_login(username, password):
    """Hàm kiểm tra đăng nhập (tái sử dụng và điều chỉnh một chút)"""
    if not username or not password:
        return None
    db = get_db_session()
    try:
        user = db.query(NguoiDung).options(joinedload(NguoiDung.don_vi)).filter_by(ten_dang_nhap=username).first()
        if user:
            hashed_password = hashlib.sha256(password.encode()).hexdigest()
            if hashed_password == user.mat_khau_hashed:
                return user
    finally:
        db.close()
    return None

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    # Nếu người dùng đã đăng nhập rồi mà cố vào trang login, đá về trang báo cáo
    if 'user_id' in session:
        return redirect(url_for('main.report_page'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = check_login(username, password)
        
        if user:
            # Đăng nhập thành công, lưu thông tin vào session
            session['user_id'] = user.id
            session['username'] = user.ten_dang_nhap
            session['role'] = user.quyen_han
            if user.don_vi:
                session['don_vi_id'] = user.don_vi_id
                session['don_vi_ten'] = user.don_vi.ten_don_vi
            
            flash('Đăng nhập thành công!', 'success')
            return redirect(url_for('main.report_page')) # Chuyển hướng đến trang báo cáo
        else:
            flash('Tên đăng nhập hoặc mật khẩu không chính xác.', 'danger')

    # Nếu là request GET hoặc đăng nhập thất bại, hiển thị lại trang login
    return render_template('login.html')

@auth_bp.route('/logout')
def logout():
    session.clear() # Xóa tất cả thông tin trong session
    flash('Bạn đã đăng xuất.', 'info')
    return redirect(url_for('auth.login'))