# file: routes/admin.py
from flask import Blueprint, render_template, session, redirect, url_for, request, flash
import pandas as pd
from math import ceil # Thêm import này

from webapp.core.database_utils import get_db_session
from webapp.core.database_setup import DonViHanhChinh

# Tái sử dụng các hàm helper đã có
from webapp.core.admin_utils import get_all_don_vi, add_new_don_vi, get_don_vi_by_id, update_don_vi, delete_don_vi, get_users_list, add_new_user, get_user_by_id, update_user, reset_user_password, delete_user

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

@admin_bp.before_request
def require_admin_login():
    if session.get('role') != 'admin':
        flash('Bạn không có quyền truy cập khu vực quản trị.', 'danger')
        return redirect(url_for('main.report_page'))

@admin_bp.route('/')
def dashboard():
    """Trang chính của khu vực quản trị."""
    return render_template('admin/dashboard.html', title='Bảng điều khiển Admin')

# --- ROUTES QUẢN LÝ ĐƠN VỊ ---
@admin_bp.route('/don_vi', methods=['GET', 'POST'])
def manage_don_vi():
    """Trang quản lý Đơn vị Hành chính."""
    if request.method == 'POST':
        ten_don_vi = request.form.get('ten_don_vi')
        cap_don_vi = request.form.get('cap_don_vi')
        parent_id = request.form.get('parent_id')
        parent_id = int(parent_id) if parent_id and parent_id.isdigit() else None

        result = add_new_don_vi(ten_don_vi, cap_don_vi, parent_id)
        if result['success']:
            flash(result['message'], 'success')
        else:
            flash(result['message'], 'danger')
        return redirect(url_for('admin.manage_don_vi'))

    # Xử lý cho GET request
    page = request.args.get('page', 1, type=int)
    cap_don_vi_filter = request.args.get('cap_don_vi', 'Tất cả')
    filters = {'cap_don_vi': cap_don_vi_filter}
    
    don_vi_paginated, total_items = get_all_don_vi(page=page, per_page=20, filters=filters)
    
    pagination = { 'page': page, 'per_page': 20, 'total_items': total_items, 'total_pages': ceil(total_items / 20) }
    
    full_don_vi_list, _ = get_all_don_vi(page=1, per_page=10000, filters={'cap_don_vi': 'Tất cả'})
    don_vi_data_for_js = [dv.to_dict() for dv in full_don_vi_list]

    return render_template('admin/don_vi.html', 
                           title='Quản lý Đơn vị', 
                           don_vi_list=don_vi_paginated,
                           full_don_vi_list=full_don_vi_list,
                           don_vi_data_for_js=don_vi_data_for_js,
                           pagination=pagination,
                           filters=filters)

@admin_bp.route('/don_vi/edit/<int:don_vi_id>', methods=['GET', 'POST'])
def edit_don_vi(don_vi_id):
    """Trang sửa thông tin một đơn vị."""
    unit = get_don_vi_by_id(don_vi_id)
    if not unit:
        flash("Không tìm thấy đơn vị.", "danger")
        return redirect(url_for('admin.manage_don_vi'))

    if request.method == 'POST':
        data = {
            'ten_don_vi': request.form.get('ten_don_vi'),
            'parent_id': int(request.form.get('parent_id')) if request.form.get('parent_id') else None
        }
        result = update_don_vi(don_vi_id, data)
        if result['success']:
            flash(result['message'], 'success')
        else:
            flash(result['message'], 'danger')
        return redirect(url_for('admin.manage_don_vi'))

    full_don_vi_list, _ = get_all_don_vi(page=1, per_page=10000)
    don_vi_data_for_js = [dv.to_dict() for dv in full_don_vi_list]
    
    return render_template('admin/edit_don_vi.html', 
                           title='Sửa Đơn vị', 
                           unit=unit, 
                           all_units_js=don_vi_data_for_js)


@admin_bp.route('/don_vi/delete/<int:don_vi_id>', methods=['POST'])
def delete_don_vi_action(don_vi_id):
    """Xử lý hành động xóa một đơn vị."""
    result = delete_don_vi(don_vi_id)
    if result['success']:
        flash(result['message'], 'success')
    else:
        flash(result['message'], 'danger')
    return redirect(url_for('admin.manage_don_vi'))


# --- ROUTES QUẢN LÝ NGƯỜI DÙNG ---
@admin_bp.route('/users', methods=['GET', 'POST'])
def manage_users():
    if request.method == 'POST':
        ten_dang_nhap = request.form.get('ten_dang_nhap')
        mat_khau = request.form.get('mat_khau')
        don_vi_id = int(request.form.get('don_vi_id'))
        db = get_db_session()
        don_vi = db.query(DonViHanhChinh).get(don_vi_id)
        db.close()
        quyen_han_map = {'Tỉnh': 'tinh', 'Khu vực': 'khuvuc', 'Xã': 'xa'}
        quyen_han = quyen_han_map.get(don_vi.cap_don_vi, 'xa')
        result = add_new_user(ten_dang_nhap, mat_khau, quyen_han, don_vi_id)
        if result['success']: flash(result['message'], 'success')
        else: flash(result['message'], 'danger')
        return redirect(url_for('admin.manage_users'))

    page = request.args.get('page', 1, type=int)
    users_paginated, total_items = get_users_list(page=page, per_page=20)
    pagination = { 'page': page, 'per_page': 20, 'total_items': total_items, 'total_pages': ceil(total_items / 20) }
    don_vi_list_for_dropdown, _ = get_all_don_vi(page=1, per_page=10000)

    return render_template('admin/users.html', 
                           title='Quản lý Người dùng', 
                           users_list=users_paginated,
                           don_vi_list=don_vi_list_for_dropdown,
                           pagination=pagination,
                           filters={})

@admin_bp.route('/users/edit/<int:user_id>', methods=['GET', 'POST'])
def edit_user(user_id):
    user = get_user_by_id(user_id)
    if not user:
        flash("Không tìm thấy người dùng.", "danger")
        return redirect(url_for('admin.manage_users'))

    if request.method == 'POST':
        if 'reset_password' in request.form:
            new_password = request.form.get('new_password')
            result = reset_user_password(user_id, new_password)
        else:
            don_vi_id = int(request.form.get('don_vi_id'))
            db = get_db_session()
            don_vi = db.query(DonViHanhChinh).get(don_vi_id)
            db.close()
            quyen_han_map = {'Tỉnh': 'tinh', 'Khu vực': 'khuvuc', 'Xã': 'xa'}
            quyen_han = quyen_han_map.get(don_vi.cap_don_vi, 'xa')
            data = {'don_vi_id': don_vi_id, 'quyen_han': quyen_han}
            result = update_user(user_id, data)
        
        if result['success']: flash(result['message'], 'success')
        else: flash(result['message'], 'danger')
        return redirect(url_for('admin.manage_users'))

    don_vi_list, _ = get_all_don_vi(page=1, per_page=10000)
    return render_template('admin/edit_user.html', title='Sửa Người dùng', user=user, don_vi_list=don_vi_list)

@admin_bp.route('/users/delete/<int:user_id>', methods=['POST'])
def delete_user_action(user_id):
    if user_id == session.get('user_id'):
        flash("Bạn không thể tự xóa chính mình.", "warning")
        return redirect(url_for('admin.manage_users'))
        
    result = delete_user(user_id)
    if result['success']: flash(result['message'], 'success')
    else: flash(result['message'], 'danger')
    return redirect(url_for('admin.manage_users'))