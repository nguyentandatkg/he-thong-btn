# file: core/database_setup.py

from sqlalchemy import create_engine, Column, Integer, String, Date, DateTime, ForeignKey, Text, Boolean
from sqlalchemy.orm import relationship, sessionmaker
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()

class DonViHanhChinh(Base):
    __tablename__ = 'don_vi_hanh_chinh'
    id = Column(Integer, primary_key=True)
    ten_don_vi = Column(String(250), nullable=False)
    cap_don_vi = Column(String(50), nullable=False, index=True)
    parent_id = Column(Integer, ForeignKey('don_vi_hanh_chinh.id'))
    children = relationship("DonViHanhChinh", back_populates="parent", cascade="all, delete-orphan")
    parent = relationship("DonViHanhChinh", back_populates="children", remote_side=[id])
    nguoi_dung = relationship("NguoiDung", back_populates="don_vi")
    ca_benh = relationship("CaBenh", back_populates="don_vi")
    def to_dict(self):
        """Chuyển đổi đối tượng sang dictionary để dùng trong JSON."""
        return {
            'id': self.id, 
            'ten_don_vi': self.ten_don_vi, 
            'cap_don_vi': self.cap_don_vi,
            'parent_id': self.parent_id
        }

class NguoiDung(Base):
    __tablename__ = 'nguoi_dung'
    id = Column(Integer, primary_key=True)
    ten_dang_nhap = Column(String(100), nullable=False, unique=True)
    mat_khau_hashed = Column(String(250), nullable=False)
    quyen_han = Column(String(50), default='xa') 
    don_vi_id = Column(Integer, ForeignKey('don_vi_hanh_chinh.id'))
    don_vi = relationship("DonViHanhChinh", back_populates="nguoi_dung")

class O_Dich(Base):
    """Bảng lưu thông tin về các ổ dịch - Đã mở rộng theo nghiệp vụ"""
    __tablename__ = 'o_dich'
    
    id = Column(Integer, primary_key=True)
    loai_benh = Column(String(50), nullable=False, index=True) # 'SXH', 'TCM'
    ngay_phat_hien = Column(Date, nullable=False, index=True)
    ngay_xu_ly = Column(Date, index=True)
    dia_diem_xu_ly = Column(Text)
    
    xa_id = Column(Integer, ForeignKey('don_vi_hanh_chinh.id'), nullable=False)
    don_vi = relationship("DonViHanhChinh")
    ca_benh_lien_quan = relationship("CaBenh", back_populates="o_dich")

    # --- CÁC TRƯỜNG DÀNH RIÊNG CHO TAY CHÂN MIỆNG ---
    noi_phat_hien_tcm = Column(String(50), nullable=True) # 'Trường học' hoặc 'Cộng đồng'

    # --- CÁC TRƯỜNG DÀNH RIÊNG CHO SỐT XUẤT HUYẾT ---
    tieu_chi_2ca_7ngay = Column(Boolean, default=False)
    tieu_chi_sxh_nang = Column(Boolean, default=False)
    tieu_chi_xet_nghiem = Column(Boolean, default=False)
    tieu_chi_tu_vong = Column(Boolean, default=False)
    loai_xet_nghiem_sxh = Column(String(100), nullable=True)

class CaBenh(Base):
    __tablename__ = 'ca_benh'
    id = Column(Integer, primary_key=True)
    ma_so_benh_nhan = Column(String(100), unique=True, nullable=False, index=True)
    ho_ten = Column(String(250))
    ngay_sinh = Column(Date)
    gioi_tinh = Column(String(10))
    dia_chi_chi_tiet = Column(Text)
    dia_chi_ap = Column(String(250))
    ngay_khoi_phat = Column(Date, index=True)
    ngay_nhap_vien = Column(Date)
    ngay_ra_vien = Column(Date)
    chan_doan_chinh = Column(String(250))
    phan_do_benh = Column(String(250))
    tinh_trang_hien_nay = Column(String(100))
    ngay_import = Column(DateTime, default=datetime.utcnow)
    xa_id = Column(Integer, ForeignKey('don_vi_hanh_chinh.id'), nullable=False)
    don_vi = relationship("DonViHanhChinh", back_populates="ca_benh")
    o_dich_id = Column(Integer, ForeignKey('o_dich.id'), nullable=True)
    o_dich = relationship("O_Dich", back_populates="ca_benh_lien_quan")

def create_db():
    engine = create_engine('sqlite:///app_database.db')
    print("Đang tạo/cập nhật các bảng trong CSDL...")
    Base.metadata.create_all(engine)
    print("Tạo/Cập nhật CSDL và các bảng thành công!")

if __name__ == "__main__":
    create_db()