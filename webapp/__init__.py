# file: webapp/__init__.py
from flask import Flask, session, redirect, url_for
import os

def create_app():
    """Application Factory Function"""
    # Khởi tạo app với instance_relative_config=True để Flask biết về thư mục 'instance'
    app = Flask(__name__, instance_relative_config=True)
    
    # --- PHẦN THÊM MỚI / SỬA ĐỔI ---
    # Cấu hình
    app.config.from_mapping(
        # Đặt secret key cố định để session hoạt động ổn định
        SECRET_KEY='Ngocnhat922@',
        DATABASE=os.path.join(app.instance_path, '..', 'app_database.db'),
    )

    # Đảm bảo thư mục instance tồn tại
    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass # Bỏ qua nếu thư mục đã tồn tại

    # Tạo và cấu hình thư mục để lưu các file báo cáo đã tạo
    app.config['REPORT_FOLDER'] = os.path.join(app.instance_path, 'reports')
    os.makedirs(app.config['REPORT_FOLDER'], exist_ok=True)
    # --- KẾT THÚC PHẦN THÊM MỚI / SỬA ĐỔI ---

    # Đăng ký Blueprints
    with app.app_context():
        from .routes import auth, main, admin
        app.register_blueprint(auth.auth_bp)
        app.register_blueprint(main.main_bp)
        app.register_blueprint(admin.admin_bp)

    # Route gốc
    @app.route('/')
    def index():
        if 'user_id' in session:
            return redirect(url_for('main.report_page'))
        return redirect(url_for('auth.login'))

    return app