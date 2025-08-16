# file: core/dashboard_utils.py

import pandas as pd
import plotly
import plotly.express as px
import json
from sqlalchemy import func
from datetime import datetime, timedelta, date
from .database_utils import get_db_session
from .database_setup import CaBenh
from .admin_utils import get_all_child_xa_ids


def get_weekly_case_counts(user_don_vi):
    """
    Truy vấn CSDL và tổng hợp số ca bệnh theo tuần.
    Áp dụng phân quyền dựa trên user_don_vi.
    """
    db = get_db_session()
    try:
        xa_ids_to_query = get_all_child_xa_ids(user_don_vi)
        if not xa_ids_to_query:
            return pd.DataFrame()

        # func.strftime('%Y-%W', CaBenh.ngay_khoi_phat) sẽ nhóm các ngày thành chuỗi "Năm-SốTuần"
        # Ví dụ: '2025-32'
        query = db.query(
            func.strftime('%Y-%W', CaBenh.ngay_khoi_phat).label('year_week'),
            func.count(CaBenh.id).label('case_count')
        ).filter(
            CaBenh.xa_id.in_(xa_ids_to_query),
            CaBenh.ngay_khoi_phat.isnot(None)
        ).group_by('year_week').order_by('year_week')
        
        df = pd.read_sql(query.statement, query.session.bind)
        return df
    finally:
        db.close()

def create_cases_by_week_chart(user_don_vi):
    """
    Tạo biểu đồ đường hiển thị số ca mắc theo tuần.
    """
    df = get_weekly_case_counts(user_don_vi)
    
    if df.empty:
        # Tạo biểu đồ trống với thông báo
        fig = px.line(title=f"Chưa có dữ liệu ca bệnh cho {user_don_vi.ten_don_vi}")
        fig.update_layout(xaxis_title="Tuần", yaxis_title="Số ca mắc")
    else:
        # Xử lý lại dữ liệu một chút để hiển thị đẹp hơn
        df[['year', 'week']] = df['year_week'].str.split('-', expand=True)
        df['week_display'] = "Tuần " + df['week'] + " - " + df['year']

        # Tạo biểu đồ
        fig = px.line(
            df, 
            x='week_display', 
            y='case_count',
            title=f'Số ca mắc mới theo tuần tại {user_don_vi.ten_don_vi}',
            labels={'week_display': 'Tuần', 'case_count': 'Số ca mắc mới'},
            markers=True # Thêm chấm tròn cho mỗi điểm dữ liệu
        )
        
        # Tùy chỉnh giao diện biểu đồ
        fig.update_layout(
            xaxis_title="Thời gian",
            yaxis_title="Số ca mắc",
            font=dict(family="Arial, sans-serif", size=12),
            hovermode="x unified"
        )
        fig.update_traces(hovertemplate='<b>%{x}</b><br>Số ca: %{y}<extra></extra>')

    # Chuyển biểu đồ thành chuỗi JSON để gửi sang frontend
    graph_json = json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder)
    return graph_json

def get_top_diseases(user_don_vi, start_date, end_date):
    """
    Truy vấn CSDL, tổng hợp và trả về top các bệnh có số ca mắc cao nhất
    trong một khoảng thời gian.
    """
    db = get_db_session()
    try:
        xa_ids_to_query = get_all_child_xa_ids(user_don_vi)
        if not xa_ids_to_query:
            return pd.DataFrame()

        query = db.query(
            CaBenh.chan_doan_chinh,
            func.count(CaBenh.id).label('so_ca_mac')
        ).filter(
            CaBenh.xa_id.in_(xa_ids_to_query),
            CaBenh.ngay_khoi_phat >= start_date,
            CaBenh.ngay_khoi_phat <= end_date
        ).group_by(CaBenh.chan_doan_chinh).order_by(func.count(CaBenh.id).desc())
        
        df = pd.read_sql(query.statement, query.session.bind)
        return df
    finally:
        db.close()

def create_top_diseases_chart(df: pd.DataFrame, time_range_text: str):
    """
    Tạo biểu đồ cột từ DataFrame top bệnh.
    """
    if df.empty:
        fig = px.bar(title=f"Chưa có dữ liệu ca bệnh trong {time_range_text}")
    else:
        # Lấy top 5 hoặc tất cả nếu có ít hơn 5
        top_df = df.head(5)
        fig = px.bar(
            top_df,
            x='chan_doan_chinh',
            y='so_ca_mac',
            title=f'Top 5 Bệnh mắc cao nhất ({time_range_text})',
            labels={'chan_doan_chinh': 'Tên bệnh', 'so_ca_mac': 'Số ca mắc'},
            text_auto=True # Hiển thị số liệu trên cột
        )
        fig.update_layout(
            xaxis_title=None,
            yaxis_title="Số ca mắc",
            font=dict(family="Arial, sans-serif", size=12)
        )
    
    return json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder)

def create_disease_pie_chart(df: pd.DataFrame, time_range_text: str):
    """
    Tạo biểu đồ tròn từ DataFrame top bệnh.
    """
    if df.empty:
        fig = px.pie(title=f"Chưa có dữ liệu ca bệnh trong {time_range_text}")
    else:
        fig = px.pie(
            df,
            names='chan_doan_chinh',
            values='so_ca_mac',
            title=f'Cơ cấu Bệnh truyền nhiễm ({time_range_text})',
            hole=.3 # Tạo lỗ ở giữa (Donut chart)
        )
        fig.update_traces(textposition='inside', textinfo='percent+label')

    return json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder)