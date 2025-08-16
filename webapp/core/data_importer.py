# file: core/data_importer.py

import pandas as pd
from sqlalchemy.orm import Session
from .database_setup import CaBenh, DonViHanhChinh
from .database_utils import get_db_session
import traceback

# Cập nhật COLUMN_MAP để đọc thêm cột Ấp
COLUMN_MAP = {
    'Mã số': 'ma_so_benh_nhan',
    'Họ tên': 'ho_ten',
    'Ngày sinh': 'ngay_sinh',
    'Giới tính': 'gioi_tinh',
    'Nơi ở hiện nay': 'dia_chi_chi_tiet',
    'Xã': 'ten_xa',
    'Ấp': 'dia_chi_ap',
    'Ngày khởi phát': 'ngay_khoi_phat',
    'Ngày nhập viện/khám': 'ngay_nhap_vien',
    'Ngày ra viện/chuyển viện/tử vong': 'ngay_ra_vien',
    'Chẩn đoán chính': 'chan_doan_chinh',
    'Phân độ bệnh': 'phan_do_benh',
    'Tình trạng hiện nay': 'tinh_trang_hien_nay'
}

def import_data_from_excel(filepath: str, user_xa_id: int = None):
    """
    Đọc dữ liệu từ file Excel, kiểm tra và import các ca bệnh mới vào CSDL.
    Nếu user_xa_id là None (admin), sẽ chấp nhận dữ liệu từ nhiều xã.
    Nếu user_xa_id có giá trị, chỉ chấp nhận dữ liệu của xã đó.
    """
    try:
        df = pd.read_excel(filepath, dtype={'Mã số': str})
        required_cols_from_excel = list(COLUMN_MAP.keys())
        
        missing_cols = [col for col in required_cols_from_excel if col not in df.columns]
        if missing_cols:
            if 'Ấp' in missing_cols and len(missing_cols) == 1:
                df['Ấp'] = None
            else:
                 return {"success": False, "message": f"Lỗi: Các cột sau không tồn tại trong file Excel: {', '.join(missing_cols)}"}
            
        df = df[required_cols_from_excel]
        df.rename(columns=COLUMN_MAP, inplace=True)
    except Exception as e:
        return {"success": False, "message": f"Lỗi khi đọc file Excel: {e}"}

    df = df.astype(object).where(pd.notna(df), None)

    db_session = get_db_session()
    
    new_cases_count = 0
    skipped_cases_count = 0
    error_log = []
    
    existing_case_ids = {row[0] for row in db_session.query(CaBenh.ma_so_benh_nhan).all()}
    xa_map = {xa.ten_don_vi: xa.id for xa in db_session.query(DonViHanhChinh).filter_by(cap_don_vi='Xã').all()}

    for index, row in df.iterrows():
        ma_so = str(row.get('ma_so_benh_nhan') or '').strip()
        
        if not ma_so or ma_so in existing_case_ids:
            skipped_cases_count += 1
            continue
            
        ten_xa_trong_file = str(row.get('ten_xa') or '').strip()
        if not ten_xa_trong_file:
            error_log.append(f"Dòng {index+2}: Thiếu tên xã.")
            skipped_cases_count += 1
            continue
            
        xa_id_cua_ca_benh = xa_map.get(ten_xa_trong_file)
        if xa_id_cua_ca_benh is None:
            error_log.append(f"Dòng {index+2}: Tên xã '{ten_xa_trong_file}' không tồn tại trong hệ thống.")
            skipped_cases_count += 1
            continue
            
        # LOGIC PHÂN QUYỀN MỚI:
        # Nếu user_xa_id được cung cấp (không phải admin), thì kiểm tra
        if user_xa_id is not None and xa_id_cua_ca_benh != user_xa_id:
            error_log.append(f"Dòng {index+2}: Bạn chỉ có quyền import dữ liệu cho xã của mình.")
            skipped_cases_count += 1
            continue
        
        new_case = CaBenh(
            xa_id=xa_id_cua_ca_benh,
            ma_so_benh_nhan=ma_so,
            ho_ten=row.get('ho_ten'),
            dia_chi_ap=row.get('dia_chi_ap'),
            ngay_sinh=pd.to_datetime(row.get('ngay_sinh'), errors='coerce', dayfirst=True),
            ngay_khoi_phat=pd.to_datetime(row.get('ngay_khoi_phat'), errors='coerce', dayfirst=True),
            ngay_nhap_vien=pd.to_datetime(row.get('ngay_nhap_vien'), errors='coerce', dayfirst=True),
            ngay_ra_vien=pd.to_datetime(row.get('ngay_ra_vien'), errors='coerce', dayfirst=True),
            gioi_tinh=row.get('gioi_tinh'),
            dia_chi_chi_tiet=row.get('dia_chi_chi_tiet'),
            chan_doan_chinh=row.get('chan_doan_chinh'),
            phan_do_benh=row.get('phan_do_benh'),
            tinh_trang_hien_nay=row.get('tinh_trang_hien_nay')
        )
        
        db_session.add(new_case)
        existing_case_ids.add(ma_so)
        new_cases_count += 1

    try:
        db_session.commit()
    except Exception as e:
        db_session.rollback()
        traceback.print_exc()
        return {"success": False, "message": f"Lỗi khi lưu vào CSDL: {e}"}
    finally:
        db_session.close()

    message = f"Import thành công! Đã thêm {new_cases_count} ca bệnh mới. Bỏ qua {skipped_cases_count} ca."
    if error_log:
        message += "\nChi tiết các lỗi:\n" + "\n".join(f"- {log}" for log in error_log)

    return {
        "success": True,
        "message": message,
        "new_cases": new_cases_count,
        "skipped_cases": skipped_cases_count,
        "errors": error_log
    }