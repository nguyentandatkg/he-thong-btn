#file: routes/main.py

from flask import Blueprint, render_template, session, redirect, url_for, request, flash, send_file
from datetime import datetime, timedelta, date
import io
import traceback
from sqlalchemy.orm import joinedload
from math import ceil

from webapp.core.database_utils import get_db_session
from webapp.core.database_setup import DonViHanhChinh, CaBenh, O_Dich
from webapp.core.week_calendar import WeekCalendar
from webapp.core.report_generator import generate_benh_truyen_nhiem_report, generate_sxh_report, generate_odich_sxh_report
from webapp.core.data_importer import import_data_from_excel
from webapp.core.dashboard_utils import create_cases_by_week_chart, get_top_diseases, create_top_diseases_chart, create_disease_pie_chart
from webapp.core.admin_utils import get_cases_by_user_scope, update_case, delete_case, add_new_case
from webapp.core.admin_utils import get_odich_by_user_scope, add_new_odich, delete_odich, get_odich_by_id, update_odich
from webapp.core.admin_utils import get_all_child_xa_ids, get_all_don_vi, get_unassigned_cases, link_cases_to_odich, unlink_case_from_odich


main_bp = Blueprint('main', __name__)

@main_bp.before_request
def require_login():
    if 'user_id' not in session:
        flash('Vui lòng đăng nhập để truy cập trang này.', 'warning')
        return redirect(url_for('auth.login'))

@main_bp.route('/')
def home_page():
    # Chuyển hướng đến dashboard hoặc trang báo cáo tùy ý
    return redirect(url_for('main.dashboard_page'))

@main_bp.route('/dashboard')
def dashboard_page():
    db = get_db_session()
    try:
        # Lấy đơn vị của người dùng để áp dụng phân quyền
        if session.get('role') == 'admin':
            user_don_vi = db.query(DonViHanhChinh).filter_by(cap_don_vi='Tỉnh').first()
        else:
            # Dùng .get() an toàn hơn
            user_don_vi = db.query(DonViHanhChinh).get(session.get('don_vi_id'))

        if not user_don_vi:
                flash("Lỗi: Không tìm thấy thông tin đơn vị của bạn.", "danger")
                return redirect(url_for('auth.login')) # Chuyển về trang đăng nhập nếu có lỗi

        # Xử lý bộ lọc thời gian cho top bệnh
        time_range = request.args.get('time_range', '30d') # Mặc định là 30 ngày
        end_date = date.today()
        if time_range == '7d':
            start_date = end_date - timedelta(days=6)
            time_range_text = "7 ngày qua"
        elif time_range == 'this_year':
            start_date = date(end_date.year, 1, 1)
            time_range_text = f"Năm {end_date.year}"
        else: # Mặc định là '30d'
            start_date = end_date - timedelta(days=29)
            time_range_text = "30 ngày qua"

        # Lấy dữ liệu 1 lần
        top_diseases_df = get_top_diseases(user_don_vi, start_date, end_date)

        # Tạo các biểu đồ
        cases_by_week_chart_json = create_cases_by_week_chart(user_don_vi)
        top_diseases_chart_json = create_top_diseases_chart(top_diseases_df, time_range_text)
        disease_pie_chart_json = create_disease_pie_chart(top_diseases_df, time_range_text)

    finally:
        db.close()

    return render_template('dashboard.html', 
                           title='Bảng điều khiển',
                           cases_by_week_chart_json=cases_by_week_chart_json,
                           top_diseases_chart_json=top_diseases_chart_json,
                           disease_pie_chart_json=disease_pie_chart_json,
                           top_diseases_data=top_diseases_df.to_dict('records'),
                           active_time_range=time_range
                          )
#--- CÁC ROUTE BÁO CÁO VÀ IMPORT

@main_bp.route('/report', methods=['GET', 'POST'])
def report_page():
    db = get_db_session()
    try:
        if session.get('role') == 'admin':
            user_don_vi = db.query(DonViHanhChinh).filter_by(cap_don_vi='Tỉnh').first()
            if not user_don_vi:
                flash("Lỗi: Không tìm thấy đơn vị cấp Tỉnh trong CSDL.", "danger")
                return render_template('report.html', title='Lỗi')
        else:
            user_don_vi = db.query(DonViHanhChinh).options(
                joinedload(DonViHanhChinh.children).joinedload(DonViHanhChinh.children)
            ).get(session['don_vi_id'])

        if request.method == 'POST':
                year = int(request.form.get('year'))
                week_number = int(request.form.get('week_number'))
                report_template = request.form.get('report_template')

                report_bytes, preview_df = None, None
                file_name = "BaoCao.xlsx"

                if report_template == "Báo cáo Bệnh truyền nhiễm tổng hợp":
                    file_name = f"BaoCao_BTN_{user_don_vi.ten_don_vi}_{year}_Tuan{week_number}.xlsx"
                    report_bytes, preview_df = generate_benh_truyen_nhiem_report(db, WeekCalendar(year), week_number, user_don_vi)
                elif report_template == "Báo cáo Sốt Xuất Huyết":
                    file_name = f"BaoCao_SXH_{user_don_vi.ten_don_vi}_{year}_Tuan{week_number}.xlsx"
                    report_bytes, preview_df = generate_sxh_report(db, WeekCalendar(year), week_number, user_don_vi)

                if report_bytes:
                    return send_file(io.BytesIO(report_bytes), mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', as_attachment=True, download_name=file_name)
                else:
                     flash('Không thể tạo báo cáo, có thể không có dữ liệu.', 'warning')
    except Exception as e:
        flash(f'Đã có lỗi xảy ra khi tạo báo cáo: {e}', 'danger')
        traceback.print_exc()
    finally:
        db.close()

    current_year = datetime.now().year
    current_week = datetime.now().isocalendar()[1]
    return render_template('report.html', title='Tạo Báo cáo', current_year=current_year, selected_year=current_year, selected_week=current_week)

@main_bp.route('/import', methods=['GET', 'POST'])
def import_page():
    if session.get('role') not in ['admin', 'xa']:
        flash('Bạn không có quyền truy cập chức năng này.', 'warning')
        return redirect(url_for('main.report_page'))

    if request.method == 'POST':
        if 'excel_file' not in request.files or not request.files['excel_file'].filename:
            flash('Không có file nào được chọn.', 'danger'); return redirect(request.url)
        
        file = request.files['excel_file']
        
        if file and file.filename.endswith('.xlsx'):
            try:
                user_xa_id_to_pass = None
                if session.get('role') == 'xa': user_xa_id_to_pass = session['don_vi_id']
                result = import_data_from_excel(filepath=file, user_xa_id=user_xa_id_to_pass)
                if result['success']: flash(result['message'], 'success')
                else: flash(result['message'], 'danger')
            except Exception as e:
                flash(f'Đã có lỗi không xác định xảy ra: {e}', 'danger')
            return redirect(url_for('main.import_page'))
        else:
            flash('Chỉ chấp nhận file định dạng .xlsx', 'warning'); return redirect(request.url)
            
    return render_template('import.html', title='Import Dữ liệu')
#--- CÁC ROUTE QUẢN LÝ CA BỆNH ---

@main_bp.route('/cases', methods=['GET'])
def cases_page():
    db = get_db_session()
    try:
        if session.get('role') == 'admin':
            user_don_vi = db.query(DonViHanhChinh).filter_by(cap_don_vi='Tỉnh').first()
        else:
            user_don_vi = db.query(DonViHanhChinh).get(session['don_vi_id'])

        if not user_don_vi:
                flash("Lỗi: Không tìm thấy thông tin đơn vị của bạn.", "danger")
                return redirect(url_for('auth.login'))

        # Lấy số trang và các tham số lọc từ URL
        page = request.args.get('page', 1, type=int)
        PER_PAGE = 20

        start_date_str = request.args.get('start_date', '')
        end_date_str = request.args.get('end_date', '')
        chan_doan = request.args.get('chan_doan', '')
        ho_ten = request.args.get('ho_ten', '')
        dia_chi_ap = request.args.get('dia_chi_ap', '')
        khu_vuc_id = request.args.get('khu_vuc_id', type=int)
        xa_id = request.args.get('xa_id', type=int)
        
        # Tạo dictionary filters để truyền đi
        filters = {
            'start_date': datetime.strptime(start_date_str, '%Y-%m-%d').date() if start_date_str else None,
            'end_date': datetime.strptime(end_date_str, '%Y-%m-%d').date() if end_date_str else None,
            'chan_doan': chan_doan,
            'ho_ten': ho_ten,
            'dia_chi_ap': dia_chi_ap,
            'khu_vuc_id': khu_vuc_id,
            'xa_id': xa_id
        }
        
        cases_paginated, total_cases = get_cases_by_user_scope(user_don_vi, filters, page=page, per_page=PER_PAGE)
        
        pagination = {
            'page': page,
            'per_page': PER_PAGE,
            'total_items': total_cases,
            'total_pages': ceil(total_cases / PER_PAGE)
        }

        # Lấy danh sách khu vực và xã để điền vào dropdown lọc
        khu_vuc_list = db.query(DonViHanhChinh).filter(DonViHanhChinh.cap_don_vi == 'Khu vực').order_by(DonViHanhChinh.ten_don_vi).all()
        xa_list = db.query(DonViHanhChinh).filter(DonViHanhChinh.cap_don_vi == 'Xã').order_by(DonViHanhChinh.ten_don_vi).all()

    finally:
        db.close()

    # Tạo lại dictionary filters với giá trị chuỗi ban đầu để truyền cho pagination macro
    filters_for_pagination = {
        'start_date': start_date_str, 'end_date': end_date_str, 'chan_doan': chan_doan,
        'ho_ten': ho_ten, 'dia_chi_ap': dia_chi_ap, 'khu_vuc_id': khu_vuc_id, 'xa_id': xa_id
    }

    return render_template('cases.html', 
                           title='Quản lý Ca bệnh', 
                           cases=cases_paginated, 
                           pagination=pagination,
                           filters=filters_for_pagination, # Dùng filters đã lọc giá trị None
                           khu_vuc_list=khu_vuc_list,
                           xa_list=xa_list
                          )

@main_bp.route('/cases/new', methods=['GET', 'POST'])
def new_case_page():
    # Phân quyền: Chỉ admin và user xã mới được thêm mới
    if session.get('role') not in ['admin', 'xa']:
        flash("Bạn không có quyền thêm mới ca bệnh.", "warning")
        return redirect(url_for('main.cases_page'))

    db = get_db_session()
    try:
        if request.method == 'POST':
            # Admin có thể chọn xã, user xã thì xã được gán tự động
            if session.get('role') == 'admin':
                xa_id = int(request.form.get('xa_id'))
            else:
                xa_id = session.get('don_vi_id')
            
            o_dich_id_str = request.form.get('o_dich_id')
            
            case_data = {
                "ma_so_benh_nhan": request.form.get('ma_so_benh_nhan'),
                "ho_ten": request.form.get('ho_ten'),
                "ngay_sinh": datetime.strptime(request.form.get('ngay_sinh'), '%Y-%m-%d').date() if request.form.get('ngay_sinh') else None,
                "gioi_tinh": request.form.get('gioi_tinh'),
                "dia_chi_ap": request.form.get('dia_chi_ap'),
                "ngay_khoi_phat": datetime.strptime(request.form.get('ngay_khoi_phat'), '%Y-%m-%d').date(),
                "chan_doan_chinh": request.form.get('chan_doan_chinh'),
                "phan_do_benh": request.form.get('phan_do_benh'),
                "tinh_trang_hien_nay": request.form.get('tinh_trang_hien_nay'),
                "xa_id": xa_id,
                "o_dich_id": int(o_dich_id_str) if o_dich_id_str and o_dich_id_str.isdigit() else None
            }

            result = add_new_case(case_data)
            if result['success']:
                flash(result['message'], 'success')
                return redirect(url_for('main.cases_page'))
            else:
                flash(result['message'], 'danger')
        
        # Lấy danh sách cần thiết cho các dropdown trong form
        all_don_vi_list, _ = get_all_don_vi(page=1, per_page=10000)
        
        # Chuẩn bị dữ liệu cho JavaScript
        xa_list_js = [dv.to_dict() for dv in all_don_vi_list if dv.cap_don_vi == 'Xã']
        ap_list_js = [dv.to_dict() for dv in all_don_vi_list if dv.cap_don_vi == 'Ấp']
        
        # Lấy tất cả ổ dịch để lọc bằng JS
        all_odich = db.query(O_Dich).all()
        odich_list_js = [{'id': od.id, 'loai_benh': od.loai_benh, 'xa_id': od.xa_id, 'display': f"Ổ dịch {od.loai_benh} ngày {od.ngay_phat_hien.strftime('%d/%m/%Y')}"} for od in all_odich]

    finally:
        db.close()
        
    return render_template('new_case.html', 
                           title='Thêm Ca bệnh mới', 
                           xa_list_js=xa_list_js, 
                           ap_list_js=ap_list_js,
                           odich_list_js=odich_list_js)

@main_bp.route('/cases/edit/<int:case_id>', methods=['GET', 'POST'])
def edit_case_page(case_id):
    db = get_db_session()
    try:
        case = db.query(CaBenh).options(joinedload(CaBenh.don_vi).joinedload(DonViHanhChinh.children)).filter_by(id=case_id).first()
        is_admin = session.get('role') == 'admin'
        user_can_edit = (is_admin or (case and case.xa_id == session.get('don_vi_id')))
        if not user_can_edit:
            flash('Không tìm thấy ca bệnh hoặc bạn không có quyền truy cập.', 'danger'); return redirect(url_for('main.cases_page'))

        if request.method == 'POST':
            o_dich_id = request.form.get('o_dich_id')
            new_data = { 'ho_ten': request.form.get('ho_ten'), 'ngay_sinh': datetime.strptime(request.form.get('ngay_sinh'), '%Y-%m-%d').date() if request.form.get('ngay_sinh') else None, 'dia_chi_ap': request.form.get('dia_chi_ap'), 'ngay_khoi_phat': datetime.strptime(request.form.get('ngay_khoi_phat'), '%Y-%m-%d').date() if request.form.get('ngay_khoi_phat') else None, 'chan_doan_chinh': request.form.get('chan_doan_chinh'), 'tinh_trang_hien_nay': request.form.get('tinh_trang_hien_nay'), 'o_dich_id': int(o_dich_id) if o_dich_id and o_dich_id.isdigit() else None }
            result = update_case(case_id, new_data)
            if result['success']: flash(result['message'], 'success')
            else: flash(result['message'], 'danger')
            return redirect(url_for('main.cases_page'))
        
        ap_list = [u.ten_don_vi for u in case.don_vi.children if u.cap_don_vi == 'Ấp']
        loai_benh_map = {'Sốt xuất huyết Dengue': 'SXH', 'Tay - chân - miệng': 'TCM'}
        loai_benh_od = loai_benh_map.get(case.chan_doan_chinh)
        odich_list = []
        if loai_benh_od: odich_list = db.query(O_Dich).filter_by(xa_id=case.xa_id, loai_benh=loai_benh_od).order_by(O_Dich.ngay_phat_hien.desc()).all()
    finally:
        db.close()
    return render_template('edit_case.html', title='Sửa Ca bệnh', case=case, ap_list=ap_list, odich_list=odich_list)

@main_bp.route('/cases/delete/<int:case_id>', methods=['POST'])
def delete_case_action(case_id):
    db = get_db_session()
    case = db.query(CaBenh).filter_by(id=case_id).first()
    is_admin = session.get('role') == 'admin'
    user_can_delete = (is_admin or (case and case.xa_id == session.get('don_vi_id')))
    db.close()

    if not user_can_delete:
        flash('Không tìm thấy ca bệnh hoặc bạn không có quyền truy cập.', 'danger'); return redirect(url_for('main.cases_page'))

    result = delete_case(case_id)
    if result['success']: flash(result['message'], 'success')
    else: flash(result['message'], 'danger')
    return redirect(url_for('main.cases_page'))

@main_bp.route('/cases/view/<int:case_id>', methods=['GET'])
def view_case_page(case_id):
    """Hiển thị thông tin chi tiết của một ca bệnh."""
    db = get_db_session()
    try:
        # Tải sẵn các thông tin liên quan để hiển thị
        case = db.query(CaBenh).options(
            joinedload(CaBenh.don_vi),
            joinedload(CaBenh.o_dich)
        ).filter_by(id=case_id).first()

        if not case:
                flash("Không tìm thấy ca bệnh.", "danger")
                return redirect(url_for('main.cases_page'))

        # Phân quyền xem: user phải thuộc cấp cha của xã chứa ca bệnh
        # Hoặc là admin
        user_can_view = False
        if session.get('role') == 'admin':
            user_can_view = True
        else:
            user_don_vi = db.query(DonViHanhChinh).get(session['don_vi_id'])
            # Lấy danh sách các xã con mà user có quyền xem
            xa_ids_in_scope = get_all_child_xa_ids(user_don_vi)
            if case.xa_id in xa_ids_in_scope:
                user_can_view = True
        
        if not user_can_view:
            flash("Bạn không có quyền xem thông tin ca bệnh này.", "warning")
            return redirect(url_for('main.cases_page'))
            
    finally:
        db.close()
        
    return render_template('view_case.html', title='Chi tiết Ca bệnh', case=case)
#--- CÁC ROUTE QUẢN LÝ Ổ DỊCH (ĐÃ TÁI CẤU TRÚC) ---

@main_bp.route('/odich', methods=['GET']) # Bỏ POST
def manage_odich_page():
    if session.get('role') not in ['admin', 'xa', 'khuvuc', 'tinh']: # Mở rộng quyền xem
        flash('Bạn không có quyền truy cập chức năng này.', 'warning'); return redirect(url_for('main.report_page'))

    db = get_db_session()
    try:
        # Xử lý cho GET
        if session.get('role') == 'admin':
            user_don_vi = db.query(DonViHanhChinh).filter_by(cap_don_vi='Tỉnh').first()
        else:
            user_don_vi = db.query(DonViHanhChinh).get(session['don_vi_id'])
        
        page = request.args.get('page', 1, type=int)
        PER_PAGE = 20
        odich_paginated, total_items = get_odich_by_user_scope(user_don_vi, page=page, per_page=PER_PAGE)
        pagination = {'page': page, 'per_page': PER_PAGE, 'total_items': total_items, 'total_pages': ceil(total_items / PER_PAGE)}
        
    finally:
        db.close()

    return render_template('odich.html', 
                           title='Quản lý Ổ dịch', 
                           odich_list=odich_paginated, 
                           pagination=pagination,
                           filters={})

@main_bp.route('/odich/new', methods=['GET', 'POST'])
def new_odich_page():
    # Phân quyền: chỉ admin và user xã
    if session.get('role') not in ['admin', 'xa']:
        flash("Bạn không có quyền tạo ổ dịch.", "warning")
        return redirect(url_for('main.manage_odich_page'))

    db = get_db_session()
    try:
        if request.method == 'POST':
            # Logic xử lý thêm mới (tương tự như POST trong manage_odich_page cũ)
            xa_id_to_add = request.form.get('xa_id') if session.get('role') == 'admin' else session['don_vi_id']
            data = {
                'loai_benh': request.form.get('loai_benh'),
                'ngay_phat_hien': datetime.strptime(request.form.get('ngay_phat_hien'), '%Y-%m-%d').date(),
                'ngay_xu_ly': datetime.strptime(request.form.get('ngay_xu_ly'), '%Y-%m-%d').date() if request.form.get('ngay_xu_ly') else None,
                'dia_diem_xu_ly': request.form.get('dia_diem_xu_ly'),
                'xa_id': xa_id_to_add
            }
            result = add_new_odich(data)
            if result['success']:
                flash(result['message'], 'success')
                return redirect(url_for('main.manage_odich_page'))
            else:
                flash(result['message'], 'danger')
        
        # Lấy danh sách xã cho admin chọn
        all_xa_list = db.query(DonViHanhChinh).filter_by(cap_don_vi='Xã').order_by(DonViHanhChinh.ten_don_vi).all() if session.get('role') == 'admin' else None

    finally:
        db.close()
        
    return render_template('new_odich.html', 
                           title='Khai báo Ổ dịch mới', 
                           all_xa_list=all_xa_list,
                           prefill_data={}, # Truyền dictionary rỗng
                           date=date # Truyền đối tượng date để template có thể gọi .today()
                          )

@main_bp.route('/odich/view/<int:odich_id>', methods=['GET', 'POST'])
def view_odich_page(odich_id):
    db = get_db_session()
    try:
        odich = get_odich_by_id(odich_id)
        if not odich:
            flash("Không tìm thấy ổ dịch.", "danger"); return redirect(url_for('main.manage_odich_page'))

        is_admin = session.get('role') == 'admin'
        user_can_access = (is_admin or (session.get('role') == 'xa' and odich.xa_id == session.get('don_vi_id')))
        if not user_can_access:
            flash("Bạn không có quyền xem ổ dịch này.", "warning"); return redirect(url_for('main.manage_odich_page'))

        if request.method == 'POST': # Xử lý sửa thông tin ổ dịch
            data = {'loai_benh': request.form.get('loai_benh'), 'ngay_phat_hien': datetime.strptime(request.form.get('ngay_phat_hien'), '%Y-%m-%d').date(), 'ngay_xu_ly': datetime.strptime(request.form.get('ngay_xu_ly'), '%Y-%m-%d').date() if request.form.get('ngay_xu_ly') else None, 'dia_diem_xu_ly': request.form.get('dia_diem_xu_ly')}
            result = update_odich(odich_id, data)
            if result['success']: flash(result['message'], 'success')
            else: flash(result['message'], 'danger')
            return redirect(url_for('main.view_odich_page', odich_id=odich_id))
        
        moc_ngay = odich.ngay_phat_hien
        ngay_bat_dau = moc_ngay - timedelta(days=7)
        ngay_ket_thuc = moc_ngay + timedelta(days=7)

        unassigned_cases = get_unassigned_cases(
            xa_id=odich.xa_id, 
            loai_benh=odich.loai_benh,
            start_date=ngay_bat_dau,
            end_date=ngay_ket_thuc
        )
    finally:
        db.close()
    return render_template('view_odich.html', title='Chi tiết Ổ dịch', odich=odich, unassigned_cases=unassigned_cases)

@main_bp.route('/odich/link_cases/<int:odich_id>', methods=['POST'])
def link_cases_to_odich_action(odich_id):
    case_ids = request.form.getlist('case_ids')
    if not case_ids:
        flash("Chưa chọn ca bệnh nào để thêm.", "warning")
    else:
        case_ids = [int(cid) for cid in case_ids]
        result = link_cases_to_odich(odich_id, case_ids)
        if result['success']: flash(result['message'], 'success')
        else: flash(result['message'], 'danger')
    return redirect(url_for('main.view_odich_page', odich_id=odich_id))

@main_bp.route('/odich/unlink_case/<int:case_id>', methods=['POST'])
def unlink_case_from_odich_action(case_id):
    # Cần biết odich_id để redirect lại
    db = get_db_session()
    case = db.query(CaBenh).get(case_id)
    odich_id = case.o_dich_id if case else None
    db.close()

    result = unlink_case_from_odich(case_id)
    if result['success']: flash(result['message'], 'success')
    else: flash(result['message'], 'danger')

    if odich_id:
        return redirect(url_for('main.view_odich_page', odich_id=odich_id))
    return redirect(url_for('main.manage_odich_page'))

@main_bp.route('/odich/delete/<int:odich_id>', methods=['POST'])
def delete_odich_action(odich_id):
    result = delete_odich(odich_id, session.get('role'), session.get('don_vi_id'))
    if result['success']: flash(result['message'], 'success')
    else: flash(result['message'], 'danger')
    return redirect(url_for('main.manage_odich_page'))

@main_bp.route('/odich/new/from_case/<int:case_id>', methods=['GET', 'POST'])
def new_odich_from_case(case_id):
    # Phân quyền: chỉ admin và user xã
    if session.get('role') not in ['admin', 'xa']:
        flash("Bạn không có quyền tạo ổ dịch.", "warning")
        return redirect(url_for('main.cases_page'))


    db = get_db_session()
    try:
        case = db.query(CaBenh).get(case_id)
        if not case:
            flash("Không tìm thấy ca bệnh chỉ điểm.", "danger")
            return redirect(url_for('main.cases_page'))

        # Kiểm tra quyền thao tác trên ca bệnh này
        user_can_create = (session.get('role') == 'admin' or (session.get('role') == 'xa' and case.xa_id == session.get('don_vi_id')))
        if not user_can_create:
            flash("Bạn không có quyền thao tác trên ca bệnh này.", "warning")
            return redirect(url_for('main.view_case_page', case_id=case_id))
        
        # Xử lý khi người dùng submit form
        if request.method == 'POST':
            data = {
                'loai_benh': request.form.get('loai_benh'),
                'ngay_phat_hien': datetime.strptime(request.form.get('ngay_phat_hien'), '%Y-%m-%d').date(),
                'ngay_xu_ly': datetime.strptime(request.form.get('ngay_xu_ly'), '%Y-%m-%d').date() if request.form.get('ngay_xu_ly') else None,
                'dia_diem_xu_ly': request.form.get('dia_diem_xu_ly'),
                'xa_id': case.xa_id # Lấy xã từ ca bệnh
            }
            # Gọi hàm add_new_odich nhưng cần nó trả về ID của ổ dịch mới
            # Chúng ta sẽ cập nhật hàm add_new_odich sau
            result = add_new_odich(data) 
            
            if result.get('success'):
                flash(result['message'], 'success')
                new_odich_id = result.get('new_id')
                # Tự động liên kết ca bệnh chỉ điểm vào ổ dịch mới
                link_result = link_cases_to_odich(new_odich_id, [case.id])
                if link_result['success']:
                    flash("Đã tự động liên kết ca bệnh chỉ điểm vào ổ dịch.", "info")

                # Chuyển hướng đến trang chi tiết ổ dịch mới
                return redirect(url_for('main.view_odich_page', odich_id=new_odich_id))
            else:
                flash(result['message'], 'danger')
        
        # Chuẩn bị dữ liệu điền sẵn cho form (GET request)
        loai_benh_map = {'Sốt xuất huyết Dengue': 'SXH', 'Tay - chân - miệng': 'TCM'}
        prefill_data = {
        'loai_benh': loai_benh_map.get(case.chan_doan_chinh, ''),
        'ngay_phat_hien': date.today(), # Mặc định là ngày hôm nay
        'xa_ten': case.don_vi.ten_don_vi
        }

    finally:
        db.close()

    return render_template('new_odich.html', title='Tạo Ổ dịch từ Ca bệnh', case=case, prefill_data=prefill_data)

@main_bp.route('/profile/change-password', methods=['GET', 'POST'])
def change_password_page():
    if request.method == 'POST':
        old_pass = request.form.get('old_password')
        new_pass = request.form.get('new_password')
        # Thêm logic kiểm tra new_pass có đủ mạnh không
        result = change_password(session['user_id'], old_pass, new_pass)
        if result['success']: flash(result['message'], 'success')
        else: flash(result['message'], 'danger')
        return redirect(url_for('main.change_password_page'))
    return render_template('profile/change_password.html', title='Đổi mật khẩu')