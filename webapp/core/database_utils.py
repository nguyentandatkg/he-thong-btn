# file: database_utils.py

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .database_setup import Base, DonViHanhChinh, NguoiDung
import hashlib # Để mã hóa mật khẩu

DATABASE_URL = 'sqlite:///app_database.db'

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db_session():
    """Tạo và trả về một phiên làm việc với CSDL."""
    return SessionLocal()

def create_initial_data():
    """Tạo dữ liệu phân cấp mẫu."""
    db = get_db_session()
    
    if db.query(DonViHanhChinh).count() > 0:
        print("Dữ liệu ban đầu đã tồn tại, bỏ qua.")
        db.close()
        return

    print("Đang tạo dữ liệu phân cấp mẫu...")
    
    # 1. Tạo cấp Tỉnh
    tinh_ag = DonViHanhChinh(ten_don_vi="Tỉnh An Giang", cap_don_vi="Tỉnh")
    db.add(tinh_ag)
    db.commit()

    # 2. Tạo cấp Khu vực (con của Tỉnh)
    kv_hon_dat = DonViHanhChinh(ten_don_vi="Khu vực Hòn Đất", cap_don_vi="Khu vực", parent_id=tinh_ag.id)
    kv_chau_thanh = DonViHanhChinh(ten_don_vi="Khu vực Châu Thành", cap_don_vi="Khu vực", parent_id=tinh_ag.id)
    db.add_all([kv_hon_dat, kv_chau_thanh])
    db.commit()

    # 3. Tạo cấp Xã (con của Khu vực)
    xa_hon_dat = DonViHanhChinh(ten_don_vi="Xã Hòn Đất", cap_don_vi="Xã", parent_id=kv_hon_dat.id)
    xa_binh_son = DonViHanhChinh(ten_don_vi="Xã Bình Sơn", cap_don_vi="Xã", parent_id=kv_hon_dat.id)
    xa_can_dang = DonViHanhChinh(ten_don_vi="Xã Cần Đăng", cap_don_vi="Xã", parent_id=kv_chau_thanh.id)
    db.add_all([xa_hon_dat, xa_binh_son, xa_can_dang])
    db.commit()
    
    # 4. Tạo cấp Ấp (con của Xã)
    ap_hoa_thuan = DonViHanhChinh(ten_don_vi="Ấp Hòa Thuận", cap_don_vi="Ấp", parent_id=xa_hon_dat.id)
    ap_tan_long = DonViHanhChinh(ten_don_vi="Ấp Tân Long", cap_don_vi="Ấp", parent_id=xa_hon_dat.id)
    db.add_all([ap_hoa_thuan, ap_tan_long])
    db.commit()

    # 5. Tạo tài khoản mẫu cho các cấp
    password_hashed = hashlib.sha256("123456".encode()).hexdigest()
    
    tk_admin = NguoiDung(ten_dang_nhap="admin", mat_khau_hashed=password_hashed, quyen_han="admin")
    tk_tinh = NguoiDung(ten_dang_nhap="tinh_user", mat_khau_hashed=password_hashed, quyen_han="tinh", don_vi_id=tinh_ag.id)
    tk_khuvuc = NguoiDung(ten_dang_nhap="khuvuc_hondat_user", mat_khau_hashed=password_hashed, quyen_han="khuvuc", don_vi_id=kv_hon_dat.id)
    tk_xa = NguoiDung(ten_dang_nhap="xa_hondat_user", mat_khau_hashed=password_hashed, quyen_han="xa", don_vi_id=xa_hon_dat.id)
    
    db.add_all([tk_admin, tk_tinh, tk_khuvuc, tk_xa])
    db.commit()
    
    print("Tạo dữ liệu phân cấp mẫu thành công!")
    db.close()
if __name__ == "__main__":
    # Chạy file này một lần duy nhất để khởi tạo dữ liệu
    Base.metadata.create_all(engine) # Đảm bảo bảng đã tồn tại
    create_initial_data()