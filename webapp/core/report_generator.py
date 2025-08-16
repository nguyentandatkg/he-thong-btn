# file: report_generator.py (phiên bản cập nhật font Times New Roman, cỡ chữ 13)

import pandas as pd
import io
from sqlalchemy.orm import Session, joinedload
from .database_setup import CaBenh, DonViHanhChinh, O_Dich
from .week_calendar import WeekCalendar
from .admin_utils import get_all_child_xa_ids

def generate_benh_truyen_nhiem_report(db_session: Session, calendar: WeekCalendar, week_number: int, user_don_vi: DonViHanhChinh, filepath: str):
    """
    Tạo báo cáo BTN, lưu vào file và trả về DataFrame xem trước.
    """
    week_details = calendar.get_week_details(week_number)
    if week_details is None: raise ValueError(f"Không tìm thấy tuần {week_number}.")
    start_of_year_dt, end_of_week_dt = calendar.get_ytd_range(week_number)
    start_of_week_dt = week_details['ngay_bat_dau']

    reporting_units = []; group_by_col = None
    if user_don_vi.cap_don_vi == 'Xã':
        reporting_units = sorted([c for c in user_don_vi.children if c.cap_don_vi == 'Ấp'], key=lambda x: x.ten_don_vi); group_by_col = 'dia_chi_ap'
    elif user_don_vi.cap_don_vi == 'Khu vực':
        reporting_units = sorted([c for c in user_don_vi.children if c.cap_don_vi == 'Xã'], key=lambda x: x.ten_don_vi); group_by_col = 'xa_id'
    elif user_don_vi.cap_don_vi == 'Tỉnh':
        reporting_units = db_session.query(DonViHanhChinh).filter(DonViHanhChinh.cap_don_vi == 'Xã').order_by(DonViHanhChinh.ten_don_vi).all(); group_by_col = 'xa_id'
    
    xa_ids_to_query = get_all_child_xa_ids(user_don_vi)
    if not xa_ids_to_query: return pd.DataFrame() # Trả về DF rỗng

    query = db_session.query(CaBenh).options(joinedload(CaBenh.don_vi).joinedload(DonViHanhChinh.parent)).filter(CaBenh.xa_id.in_(xa_ids_to_query),CaBenh.ngay_khoi_phat <= end_of_week_dt.date())
    data_list = [{'ngay_khoi_phat': c.ngay_khoi_phat, 'chan_doan_chinh': c.chan_doan_chinh, 'tinh_trang_hien_nay': c.tinh_trang_hien_nay, 'xa_id': c.xa_id, 'dia_chi_ap': c.dia_chi_ap, 'khu_vuc_id': c.don_vi.parent.id if c.don_vi and c.don_vi.parent else None, 'ngay_import': c.ngay_import} for c in query.all()]
    df_raw = pd.DataFrame(data_list)
    
    if not df_raw.empty:
        df_raw['ngay_khoi_phat'] = pd.to_datetime(df_raw.get('ngay_khoi_phat'), errors='coerce')
        df_raw['ngay_import'] = pd.to_datetime(df_raw.get('ngay_import'), errors='coerce')
    else:
        df_raw = pd.DataFrame(columns=['ngay_khoi_phat', 'chan_doan_chinh', 'tinh_trang_hien_nay', 'xa_id', 'dia_chi_ap', 'khu_vuc_id', 'ngay_import'])

    list_benh = ['Tả', 'Thương hàn', 'Sốt xuất huyết Dengue', 'Viêm não Vi rút', 'Tay - chân - miệng', 'Viêm màng não do Não mô cầu', 'Sởi', 'Viêm gan cấp tính', 'Đậu mùa khỉ', 'BTN nguy hiểm mới']
    results = {}; totals = {benh: {'mac_ts': 0, 'chet_ts': 0, 'mac_bs': 0, 'chet_bs': 0, 'mac_cd': 0, 'chet_cd': 0} for benh in list_benh}

    for unit in reporting_units:
        unit_id_or_name = unit.id if group_by_col in ['xa_id', 'khu_vuc_id'] else unit.ten_don_vi
        df_unit_raw = df_raw[df_raw[group_by_col] == unit_id_or_name] if not df_raw.empty else pd.DataFrame()
        unit_results = {}
        for benh in list_benh:
            df_benh_raw = df_unit_raw[df_unit_raw['chan_doan_chinh'] == benh]
            if df_benh_raw.empty:
                unit_results[benh] = {'mac_ts': 0, 'chet_ts': 0, 'mac_bs': 0, 'chet_bs': 0, 'mac_cd': 0, 'chet_cd': 0}; continue
            df_benh_cd = df_benh_raw; mac_cd=len(df_benh_cd); chet_cd=len(df_benh_cd[df_benh_cd['tinh_trang_hien_nay']=='Tử vong'])
            df_benh_ts = df_benh_cd[(df_benh_cd['ngay_khoi_phat'] >= start_of_week_dt)]; mac_ts=len(df_benh_ts); chet_ts=len(df_benh_ts[df_benh_ts['tinh_trang_hien_nay']=='Tử vong'])
            df_benh_import_trongtuan = df_benh_raw[(df_benh_raw['ngay_import'] >= start_of_week_dt) & (df_benh_raw['ngay_import'] <= end_of_week_dt.replace(hour=23, minute=59, second=59))]
            df_benh_bosung = df_benh_import_trongtuan[df_benh_import_trongtuan['ngay_khoi_phat'] < start_of_week_dt]; mac_bs=len(df_benh_bosung); chet_bs=len(df_benh_bosung[df_benh_bosung['tinh_trang_hien_nay']=='Tử vong'])
            unit_results[benh] = {'mac_ts': mac_ts, 'chet_ts': chet_ts, 'mac_bs': mac_bs, 'chet_bs': chet_bs, 'mac_cd': mac_cd, 'chet_cd': chet_cd}
            totals[benh]['mac_ts']+=mac_ts; totals[benh]['chet_ts']+=chet_ts; totals[benh]['mac_bs']+=mac_bs; totals[benh]['chet_bs']+=chet_bs; totals[benh]['mac_cd']+=mac_cd; totals[benh]['chet_cd']+=chet_cd
        results[unit.id] = unit_results
    
    preview_list = []
    for unit in reporting_units:
        unit_res = results.get(unit.id, {}); res_ts = {'Địa phương': unit.ten_don_vi, 'Loại dịch': 'Trong tuần (TS)'}; res_bs = {'Địa phương': '', 'Loại dịch': 'Bổ sung (BS)'}; res_cd = {'Địa phương': '', 'Loại dịch': 'Cộng dồn (CD)'}
        for benh in list_benh:
            benh_res = unit_res.get(benh, {}); res_ts[f'{benh}-Mắc'] = benh_res.get('mac_ts', 0); res_ts[f'{benh}-Chết'] = benh_res.get('chet_ts', 0); res_bs[f'{benh}-Mắc'] = benh_res.get('mac_bs', 0); res_bs[f'{benh}-Chết'] = benh_res.get('chet_bs', 0); res_cd[f'{benh}-Mắc'] = benh_res.get('mac_cd', 0); res_cd[f'{benh}-Chết'] = benh_res.get('chet_cd', 0)
        preview_list.extend([res_ts, res_bs, res_cd])
    total_ts = {'Địa phương': 'TỔNG CỘNG', 'Loại dịch': 'Trong tuần (TS)'}; total_bs = {'Địa phương': '', 'Loại dịch': 'Bổ sung (BS)'}; total_cd = {'Địa phương': '', 'Loại dịch': 'Cộng dồn (CD)'}
    for benh in list_benh:
        total_ts[f'{benh}-Mắc'] = totals[benh]['mac_ts']; total_ts[f'{benh}-Chết'] = totals[benh]['chet_ts']; total_bs[f'{benh}-Mắc'] = totals[benh]['mac_bs']; total_bs[f'{benh}-Chết'] = totals[benh]['chet_bs']; total_cd[f'{benh}-Mắc'] = totals[benh]['mac_cd']; total_cd[f'{benh}-Chết'] = totals[benh]['chet_cd']
    preview_list.extend([total_ts, total_bs, total_cd])
    preview_df = pd.DataFrame(preview_list)

    with pd.ExcelWriter(filepath, engine='xlsxwriter') as writer:

    # --- VẼ FILE EXCEL ---
        workbook = writer.book; worksheet = writer.book.add_worksheet('BaoCaoBTN_PhanCap')
        
        base_font = {'font_name': 'Times New Roman', 'font_size': 13}; f_title=workbook.add_format({**base_font, 'bold': True, 'font_size': 14, 'align': 'center', 'valign': 'vcenter'}); f_header=workbook.add_format({**base_font, 'bold': True, 'text_wrap': True, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'fg_color': '#DDEBF7'}); f_cell=workbook.add_format({**base_font, 'align': 'center', 'border': 1}); f_row_header=workbook.add_format({**base_font, 'bold': True, 'align': 'left', 'valign': 'vcenter', 'border': 1}); f_org_header = workbook.add_format({**base_font, 'bold': True, 'align': 'center'}); f_italic = workbook.add_format({**base_font, 'italic': True, 'align': 'center'}); f_align_left = workbook.add_format({**base_font, 'align': 'left'}); f_tieungu = workbook.add_format({**base_font, 'bold': True, 'align': 'center'}); f_bottom_border = workbook.add_format({'bottom': 1});
        so_hieu_map = {'Tỉnh': '/BC-KSBT', 'Khu vực': '/BC-TTYT', 'Xã': '/BC-TYT'}; so_hieu_bc = so_hieu_map.get(user_don_vi.cap_don_vi, '/BC')
        worksheet.merge_range('A1:G1', 'SỞ Y TẾ AN GIANG', f_org_header); worksheet.merge_range('A2:G2', user_don_vi.ten_don_vi.upper(), f_org_header); worksheet.merge_range('A3:G3', '', f_bottom_border); worksheet.write('A4', 'Số:', f_align_left); worksheet.merge_range('B4:G4', so_hieu_bc, f_align_left);
        worksheet.merge_range('I1:P1', 'CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM', f_org_header); worksheet.merge_range('I2:P2', 'Độc lập - Tự do - Hạnh phúc', f_tieungu); worksheet.merge_range('I3:P3', '', f_bottom_border);
        worksheet.merge_range('A6:P6', 'BÁO CÁO BỆNH TRUYỀN NHIỄM', f_title); worksheet.merge_range('A7:P7', f"Tuần {week_number} ({start_of_week_dt.strftime('%d/%m/%Y')} - {end_of_week_dt.strftime('%d/%m/%Y')})", f_italic);
        
        header_start_row = 9
        worksheet.merge_range(header_start_row, 0, header_start_row + 1, 0, 'Địa phương', f_header); worksheet.merge_range(header_start_row, 1, header_start_row + 1, 1, 'Loại dịch', f_header);
        start_col = 2
        for benh in list_benh:
            worksheet.set_column(start_col, start_col + 1, 10); worksheet.merge_range(header_start_row, start_col, header_start_row, start_col + 1, benh, f_header); worksheet.write(header_start_row + 1, start_col, 'M', f_header); worksheet.write(header_start_row + 1, start_col + 1, 'C', f_header); start_col += 2
        worksheet.set_column('A:A', 22); worksheet.set_column('B:B', 11); worksheet.set_row(header_start_row + 1, 50);
        
        data_start_row = header_start_row + 2; current_row = data_start_row
        for unit in reporting_units:
            worksheet.merge_range(current_row, 0, current_row + 2, 0, unit.ten_don_vi, f_row_header);
            worksheet.write(current_row, 1, 'TS', f_cell); worksheet.write(current_row + 1, 1, 'BS', f_cell); worksheet.write(current_row + 2, 1, 'CD', f_cell);
            unit_result = results.get(unit.id, {}); start_col = 2
            for benh in list_benh:
                benh_result = unit_result.get(benh, {}); 
                worksheet.write(current_row, start_col, benh_result.get('mac_ts', 0), f_cell); worksheet.write(current_row, start_col + 1, benh_result.get('chet_ts', 0), f_cell);
                worksheet.write(current_row + 1, start_col, benh_result.get('mac_bs', 0), f_cell); worksheet.write(current_row + 1, start_col + 1, benh_result.get('chet_bs', 0), f_cell);
                worksheet.write(current_row + 2, start_col, benh_result.get('mac_cd', 0), f_cell); worksheet.write(current_row + 2, start_col + 1, benh_result.get('chet_cd', 0), f_cell);
                start_col += 2
            current_row += 3
        
        total_row = current_row
        worksheet.merge_range(total_row, 0, total_row + 2, 0, 'TỔNG CỘNG', f_header); worksheet.write(total_row, 1, 'TS', f_header); worksheet.write(total_row + 1, 1, 'BS', f_header); worksheet.write(total_row + 2, 1, 'CD', f_header);
        start_col = 2
        for benh in list_benh:
            worksheet.write(total_row, start_col, totals[benh]['mac_ts'], f_header); worksheet.write(total_row, start_col + 1, totals[benh]['chet_ts'], f_header);
            worksheet.write(total_row + 1, start_col, totals[benh]['mac_bs'], f_header); worksheet.write(total_row + 1, start_col + 1, totals[benh]['chet_bs'], f_header);
            worksheet.write(total_row + 2, start_col, totals[benh]['mac_cd'], f_header); worksheet.write(total_row + 2, start_col + 1, totals[benh]['chet_cd'], f_header);
            start_col += 2
        
        sign_start_row = total_row + 4
        worksheet.merge_range(sign_start_row, 9, sign_start_row, 15, f"{user_don_vi.ten_don_vi}, ngày {end_of_week_dt.day} tháng {end_of_week_dt.month} năm {end_of_week_dt.year}", f_italic); worksheet.merge_range(sign_start_row + 1, 9, sign_start_row + 1, 15, 'NGƯỜI LẬP BIỂU', f_org_header);

    return preview_df

# --- HÀM BÁO CÁO SXH (ĐÃ CẬP NHẬT FONT) ---
def generate_sxh_report(db_session: Session, calendar: WeekCalendar, week_number: int, user_don_vi: DonViHanhChinh, filepath: str):
    # ... (Phần lấy dữ liệu và tính toán giữ nguyên không đổi)
    week_details = calendar.get_week_details(week_number)
    if week_details is None:
        raise ValueError(f"Không tìm thấy tuần {week_number}.")
    start_of_year_dt, end_of_week_dt = calendar.get_ytd_range(week_number)
    start_of_week_dt = week_details['ngay_bat_dau']

    reporting_units = []
    group_by_col = None
    if user_don_vi.cap_don_vi == 'Xã':
        reporting_units = sorted([c for c in user_don_vi.children if c.cap_don_vi == 'Ấp'], key=lambda x: x.ten_don_vi)
        group_by_col = 'dia_chi_ap'
    elif user_don_vi.cap_don_vi == 'Khu vực':
        reporting_units = sorted([c for c in user_don_vi.children if c.cap_don_vi == 'Xã'], key=lambda x: x.ten_don_vi)
        group_by_col = 'xa_id'
    elif user_don_vi.cap_don_vi == 'Tỉnh':
        reporting_units = db_session.query(DonViHanhChinh).filter(
            DonViHanhChinh.cap_don_vi == 'Xã'
        ).order_by(DonViHanhChinh.ten_don_vi).all()
        group_by_col = 'xa_id'

    xa_ids_to_query = get_all_child_xa_ids(user_don_vi)
    if not xa_ids_to_query:
        return io.BytesIO()

    query = db_session.query(CaBenh).options(
        joinedload(CaBenh.don_vi).joinedload(DonViHanhChinh.parent)
    ).filter(
        CaBenh.xa_id.in_(xa_ids_to_query),
        CaBenh.chan_doan_chinh.like('%Sốt xuất huyết%'),
        CaBenh.ngay_khoi_phat >= start_of_year_dt.date(),
        CaBenh.ngay_khoi_phat <= end_of_week_dt.date()
    )

    data_list = [{
        'ngay_khoi_phat': c.ngay_khoi_phat,
        'ngay_sinh': c.ngay_sinh,
        'phan_do_benh': c.phan_do_benh,
        'tinh_trang_hien_nay': c.tinh_trang_hien_nay,
        'xa_id': c.xa_id,
        'dia_chi_ap': c.dia_chi_ap,
        'khu_vuc_id': c.don_vi.parent.id if c.don_vi and c.don_vi.parent else None
    } for c in query.all()]

    df_raw = pd.DataFrame(data_list)
    if df_raw.empty:
        df_raw = pd.DataFrame(columns=['ngay_khoi_phat', 'ngay_sinh', 'phan_do_benh',
                                       'tinh_trang_hien_nay', 'xa_id', 'dia_chi_ap', 'khu_vuc_id', 'tuoi'])
    else:
        df_raw['ngay_khoi_phat'] = pd.to_datetime(df_raw['ngay_khoi_phat'], errors='coerce')
        df_raw['ngay_sinh'] = pd.to_datetime(df_raw['ngay_sinh'], errors='coerce')
        df_raw.dropna(subset=['ngay_khoi_phat', 'ngay_sinh'], inplace=True)
        df_raw['tuoi'] = (df_raw['ngay_khoi_phat'] - df_raw['ngay_sinh']).dt.days / 365.25

    df_week = df_raw[df_raw['ngay_khoi_phat'] >= start_of_week_dt].copy() if not df_raw.empty else df_raw.copy()

    results = {}
    for unit in reporting_units:
        unit_id_or_name = unit.id if group_by_col in ['xa_id', 'khu_vuc_id'] else unit.ten_don_vi
        df_unit_raw = df_raw[df_raw[group_by_col] == unit_id_or_name] if not df_raw.empty else pd.DataFrame(columns=df_raw.columns)
        df_unit_week = df_week[df_week[group_by_col] == unit_id_or_name] if not df_week.empty else pd.DataFrame(columns=df_week.columns)

        df_canhbao_cd = df_unit_raw[df_unit_raw['phan_do_benh'] != 'SXH Dengue nặng']
        df_canhbao_tuan = df_unit_week[df_unit_week['phan_do_benh'] != 'SXH Dengue nặng']

        mac_cb_tuan = len(df_canhbao_tuan)
        mac_cb_tuan_15t = len(df_canhbao_tuan[df_canhbao_tuan['tuoi'] <= 15]) if not df_canhbao_tuan.empty else 0
        mac_cb_cd = len(df_canhbao_cd)

        df_nang_cd = df_unit_raw[df_unit_raw['phan_do_benh'] == 'SXH Dengue nặng']
        df_nang_tuan = df_unit_week[df_unit_week['phan_do_benh'] == 'SXH Dengue nặng']

        mac_nang_tuan = len(df_nang_tuan)
        mac_nang_tuan_15t = len(df_nang_tuan[df_nang_tuan['tuoi'] <= 15]) if not df_nang_tuan.empty else 0
        mac_nang_cd = len(df_nang_cd)

        tong_mac_tuan = mac_cb_tuan + mac_nang_tuan
        tong_mac_cd = mac_cb_cd + mac_nang_cd

        chet_tuan = len(df_unit_week[df_unit_week['tinh_trang_hien_nay'] == 'Tử vong'])
        chet_tuan_15t = len(df_unit_week[(df_unit_week['tinh_trang_hien_nay'] == 'Tử vong') & (df_unit_week['tuoi'] <= 15)]) if not df_unit_week.empty else 0
        chet_cd = len(df_unit_raw[df_unit_raw['tinh_trang_hien_nay'] == 'Tử vong'])

        results[unit.id] = {
            'ten_don_vi': unit.ten_don_vi,
            'mac_cb_tuan': mac_cb_tuan,
            'mac_cb_tuan_15t': mac_cb_tuan_15t,
            'mac_cb_cd': mac_cb_cd,
            'mac_nang_tuan': mac_nang_tuan,
            'mac_nang_tuan_15t': mac_nang_tuan_15t,
            'mac_nang_cd': mac_nang_cd,
            'tong_mac_tuan': tong_mac_tuan,
            'tong_mac_cd': tong_mac_cd,
            'chet_tuan': chet_tuan,
            'chet_tuan_15t': chet_tuan_15t,
            'chet_cd': chet_cd
        }

        with pd.ExcelWriter(filepath, engine='xlsxwriter') as writer:
          workbook = writer.book;
          worksheet = writer.book.add_worksheet('BaoCaoSXH')

        # --- Định nghĩa các định dạng với Font mới ---
        base_font = {'font_name': 'Times New Roman', 'font_size': 13}
        f_title = workbook.add_format({**base_font, 'bold': True, 'font_size': 12, 'align': 'center', 'valign': 'vcenter'})
        f_header = workbook.add_format({**base_font, 'bold': True, 'text_wrap': True, 'align': 'center', 'valign': 'vcenter', 'border': 1})
        f_cell = workbook.add_format({**base_font, 'align': 'center', 'border': 1})
        f_cell_w = workbook.add_format({**base_font, 'align': 'left', 'border': 1})
        f_org_header = workbook.add_format({**base_font, 'bold': True, 'align': 'center'})
        f_org_header_1 = workbook.add_format({**base_font, 'align': 'center'})
        f_italic = workbook.add_format({**base_font, 'italic': True, 'align': 'center'})
        f_align_left_noi_nhan = workbook.add_format({**base_font, 'bold': True, 'italic': True, 'align': 'left'})
        f_tieungu = workbook.add_format({**base_font, 'bold': True, 'align': 'center'})

        so_hieu_map = {'Tỉnh': 'Số    /BC-KSBT', 'Khu vực': 'Số    /BC-TTYT', 'Xã': 'Số    /BC-TYT'}
        so_hieu_bc = so_hieu_map.get(user_don_vi.cap_don_vi, '/BC')

        # --- TẠO DATAFRAME ĐỂ XEM TRƯỚC ---
        preview_data = []
        for unit in reporting_units:
            res = results.get(unit.id, {})
            preview_data.append({
                'Địa phương': unit.ten_don_vi,
                'CB Tuần': res.get('mac_cb_tuan', 0),
                'CB ≤15T': res.get('mac_cb_tuan_15t', 0),
                'CB C.dồn': res.get('mac_cb_cd', 0),
                'Nặng Tuần': res.get('mac_nang_tuan', 0),
                'Nặng ≤15T': res.get('mac_nang_tuan_15t', 0),
                'Nặng C.dồn': res.get('mac_nang_cd', 0),
                'Tổng Mắc': res.get('tong_mac_tuan', 0),
                'Mắc C.dồn': res.get('tong_mac_cd', 0),
                'Chết Tuần': res.get('chet_tuan', 0),
                'Chết ≤15T': res.get('chet_tuan_15t', 0),
                'Chết C.dồn': res.get('chet_cd', 0),
            })
        preview_df = pd.DataFrame(preview_data)

        if not preview_df.empty:
            total_row_df = preview_df.drop(columns=['Địa phương']).sum().to_frame().T
            total_row_df['Địa phương'] = 'TỔNG CỘNG'
            preview_df = pd.concat([preview_df, total_row_df], ignore_index=True)

        # --- Phần vẽ báo cáo ---
        worksheet.merge_range('A1:E1', 'SỞ Y TẾ AN GIANG', f_org_header_1)
        worksheet.merge_range('A2:E2', user_don_vi.ten_don_vi.upper(), f_org_header)
        worksheet.merge_range('A4:E4', so_hieu_bc, f_org_header_1)
        worksheet.merge_range('G1:L1', 'CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM', f_org_header)
        worksheet.merge_range('G2:L2', 'Độc lập - Tự do - Hạnh phúc', f_tieungu)
        worksheet.merge_range('A6:L6', 'BÁO CÁO SỐ LIỆU MẮC CHẾT SỐT XUẤT HUYẾT DENGUE', f_title)
        worksheet.merge_range('A7:L7', f"Tuần {week_number} năm {calendar.year}", f_title)
        worksheet.merge_range('A8:L8', f"Từ ngày {start_of_week_dt.strftime('%d/%m/%Y')} đến ngày {end_of_week_dt.strftime('%d/%m/%Y')}", f_italic)

        header_start_row = 9
        worksheet.set_row(9, 50)
        worksheet.set_column('A:A', 25)

        worksheet.merge_range(header_start_row, 0, header_start_row + 1, 0, 'Địa phương', f_header)
        worksheet.merge_range(header_start_row, 1, header_start_row, 3, 'SXH Dengue và SXH Dengue có dấu hiệu cảnh báo', f_header)
        worksheet.write(header_start_row + 1, 1, 'Tổng', f_header)
        worksheet.write(header_start_row + 1, 2, '≤15T', f_header)
        worksheet.write(header_start_row + 1, 3, 'Cộng dồn', f_header)

        worksheet.merge_range(header_start_row, 4, header_start_row, 6, 'SXH Dengue nặng', f_header)
        worksheet.write(header_start_row + 1, 4, 'Tổng', f_header)
        worksheet.write(header_start_row + 1, 5, '≤15T', f_header)
        worksheet.write(header_start_row + 1, 6, 'Cộng dồn', f_header)

        worksheet.merge_range(header_start_row, 7, header_start_row + 1, 7, 'Tổng cộng mắc', f_header)
        worksheet.merge_range(header_start_row, 8, header_start_row + 1, 8, 'Cộng dồn mắc', f_header)

        worksheet.merge_range(header_start_row, 9, header_start_row, 11, 'SỐ CHẾT', f_header)
        worksheet.write(header_start_row + 1, 9, 'Tổng', f_header)
        worksheet.write(header_start_row + 1, 10, '≤15T', f_header)
        worksheet.write(header_start_row + 1, 11, 'Cộng dồn', f_header)

        # --- Đổ dữ liệu ---
        data_start_row = header_start_row + 2
        for i, unit in enumerate(reporting_units):
            current_row = data_start_row + i
            unit_result = results.get(unit.id, {})
            worksheet.write(current_row, 0, unit.ten_don_vi, f_cell_w)
            worksheet.write(current_row, 1, unit_result.get('mac_cb_tuan', 0), f_cell)
            worksheet.write(current_row, 2, unit_result.get('mac_cb_tuan_15t', 0), f_cell)
            worksheet.write(current_row, 3, unit_result.get('mac_cb_cd', 0), f_cell)
            worksheet.write(current_row, 4, unit_result.get('mac_nang_tuan', 0), f_cell)
            worksheet.write(current_row, 5, unit_result.get('mac_nang_tuan_15t', 0), f_cell)
            worksheet.write(current_row, 6, unit_result.get('mac_nang_cd', 0), f_cell)
            worksheet.write(current_row, 7, unit_result.get('tong_mac_tuan', 0), f_cell)
            worksheet.write(current_row, 8, unit_result.get('tong_mac_cd', 0), f_cell)
            worksheet.write(current_row, 9, unit_result.get('chet_tuan', 0), f_cell)
            worksheet.write(current_row, 10, unit_result.get('chet_tuan_15t', 0), f_cell)
            worksheet.write(current_row, 11, unit_result.get('chet_cd', 0), f_cell)

        # --- Tổng cộng ---
        total_row = data_start_row + len(reporting_units)
        worksheet.write(total_row, 0, "TỔNG CỘNG", f_header)
        for col_idx in range(1, 12):
            start_cell = f'{chr(65 + col_idx)}{data_start_row + 1}'
            end_cell = f'{chr(65 + col_idx)}{total_row}'
            formula = f'=SUM({start_cell}:{end_cell})'
            worksheet.write_formula(total_row, col_idx, formula, f_header)

        # --- Chữ ký ---
        sign_start_row = total_row + 2
        worksheet.merge_range(sign_start_row, 6, sign_start_row, 11,
                              f"{user_don_vi.ten_don_vi}, ngày {end_of_week_dt.day} tháng {end_of_week_dt.month} năm {end_of_week_dt.year}", f_italic)
        worksheet.merge_range(sign_start_row + 1, 6, sign_start_row + 1, 11, 'GIÁM ĐỐC', f_org_header)
        worksheet.merge_range(sign_start_row + 1, 0, sign_start_row + 1, 3, 'NGƯỜI BÁO CÁO', f_org_header)
        worksheet.merge_range(sign_start_row + 7, 0, sign_start_row + 7, 3, 'Nơi nhận:', f_align_left_noi_nhan)

    return preview_df

# HÀM TẠO Ổ DỊCH
def generate_odich_sxh_report(db_session: Session, calendar: WeekCalendar, week_number: int, user_don_vi: DonViHanhChinh, filepath: str):
    """Tạo báo cáo hoạt động phòng chống SXHD (báo cáo ổ dịch)."""
    # 1. Lấy thông tin tuần
    week_details = calendar.get_week_details(week_number)
    if week_details is None: raise ValueError(f"Không tìm thấy tuần {week_number}.")
    start_of_year_dt, end_of_week_dt = calendar.get_ytd_range(week_number)
    start_of_week_dt = week_details['ngay_bat_dau']

    # 2. Xác định phạm vi báo cáo (các xã)
    xa_ids_to_query = get_all_child_xa_ids(user_don_vi)
    if not xa_ids_to_query: return io.BytesIO(), pd.DataFrame()
    
    xa_units = db_session.query(DonViHanhChinh).filter(DonViHanhChinh.id.in_(xa_ids_to_query)).order_by(DonViHanhChinh.ten_don_vi).all()

    # 3. Lấy toàn bộ dữ liệu ổ dịch SXHD từ đầu năm
    query = db_session.query(O_Dich).filter(
        O_Dich.xa_id.in_(xa_ids_to_query),
        O_Dich.loai_benh == 'SXH',
        O_Dich.ngay_phat_hien <= end_of_week_dt.date()
    )
    df_raw = pd.read_sql(query.statement, query.session.bind)
    
    if not df_raw.empty:
        df_raw['ngay_phat_hien'] = pd.to_datetime(df_raw['ngay_phat_hien'], errors='coerce')
        df_raw['ngay_xu_ly'] = pd.to_datetime(df_raw['ngay_xu_ly'], errors='coerce')

    # 4. Tính toán số liệu cho từng xã
    results = []
    for xa in xa_units:
        df_xa = df_raw[df_raw['xa_id'] == xa.id] if not df_raw.empty else pd.DataFrame()
        df_tuan = df_xa[df_xa['ngay_phat_hien'] >= start_of_week_dt] if not df_xa.empty else pd.DataFrame()
        phat_hien_tuan = len(df_tuan)
        xu_ly_tuan = len(df_tuan.dropna(subset=['ngay_xu_ly'])) if not df_tuan.empty else 0
        phat_hien_cd = len(df_xa)
        xu_ly_cd = len(df_xa.dropna(subset=['ngay_xu_ly'])) if not df_xa.empty else 0

        results.append({
            'STT': len(results) + 1,
            'Địa Phương': xa.ten_don_vi,
            'Phát hiện': phat_hien_tuan,
            'Xử lý': xu_ly_tuan,
            'Phát hiện C.dồn': phat_hien_cd,
            'Xử lý C.dồn': xu_ly_cd,
            'Địa điểm xử lý': ''
        })

    # 5. Tạo DataFrame tổng hợp và dòng tổng cộng
    preview_df = pd.DataFrame(results)
    if not preview_df.empty:
        total_row = preview_df.drop(columns=['STT', 'Địa Phương', 'Địa điểm xử lý']).sum().to_dict()
        total_row['Địa Phương'] = 'Tổng cộng'
        total_df = pd.DataFrame([total_row])
        preview_df = pd.concat([preview_df, total_df], ignore_index=True)
    
    # --- BƯỚC SỬA LỖI QUAN TRỌNG ---
    # Thay thế tất cả các giá trị NaN bằng 0 trước khi ghi ra Excel
    # fillna(0) chỉ hoạt động trên các cột số, nên nó an toàn cho các cột text.
    df_to_write = preview_df.fillna(0)
    
    # 6. Vẽ file Excel
    output_buffer = io.BytesIO()
    with pd.ExcelWriter(output_buffer, engine='xlsxwriter') as writer:
        workbook = writer.book
        worksheet = workbook.add_worksheet('BaoCaoOD_SXH')
        
        base_font = {'font_name': 'Times New Roman', 'font_size': 13}
        f_title = workbook.add_format({**base_font, 'bold': True, 'align': 'center'})
        f_header = workbook.add_format({**base_font, 'bold': True, 'text_wrap': True, 'align': 'center', 'border': 1})
        f_cell = workbook.add_format({**base_font, 'align': 'center', 'border': 1})
        
        worksheet.merge_range('A5:G5', 'BÁO CÁO HOẠT ĐỘNG PHÒNG CHỐNG SỐT XUẤT HUYẾT DENGUE', f_title)
        
        worksheet.merge_range('A10:A11', 'STT', f_header)
        worksheet.merge_range('B10:B11', 'Địa Phương', f_header)
        worksheet.merge_range('C10:D10', 'Số OD', f_header)
        worksheet.write('C11', 'Phát hiện', f_header)
        worksheet.write('D11', 'Xử lý', f_header)
        worksheet.merge_range('E10:F10', 'Số OD cộng dồn', f_header)
        worksheet.write('E11', 'Phát hiện', f_header)
        worksheet.write('F11', 'Xử lý', f_header)
        worksheet.merge_range('G10:G11', 'Địa điểm xử lý', f_header)
        
        # Đổ dữ liệu từ DataFrame đã được làm sạch
        if not df_to_write.empty:
            for row_num, row_data in df_to_write.iterrows():
                # Dùng STT từ DataFrame để đảm bảo tính nhất quán
                stt_value = row_data['STT'] if pd.notna(row_data['STT']) else ''
                worksheet.write(row_num + 11, 0, stt_value, f_cell)
                worksheet.write_row(row_num + 11, 1, row_data.values[1:], f_cell)

        last_row = 11 + len(df_to_write) + 2
        worksheet.write(last_row, 0, 'Ghi chú: “OD”: ổ dịch; “SXHD”: Sốt xuất huyết Dengue')
        
    return preview_df