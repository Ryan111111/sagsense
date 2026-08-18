from __future__ import annotations

from datetime import datetime


def format_saggar_date(date: datetime) -> str:
    return date.strftime("%Y%m%d")


def build_saggar_id(industrial_pc_id: str, date: datetime, sequence: int) -> str:
    """钵体编码：{工况机编号}-{YYYYMMDD}-{序号}，序号每日 00:00 起从 001 重新计数。"""
    if sequence < 1:
        raise ValueError(f"saggar sequence must be >= 1, got {sequence}")
    return f"{industrial_pc_id}-{format_saggar_date(date)}-{sequence:03d}"


def parse_saggar_id(saggar_id: str) -> tuple[str, str, int]:
    """解析钵体编码，返回 (工况机编号, YYYYMMDD, 序号)。"""
    prefix, date_str, seq_str = saggar_id.rsplit("-", 2)
    if len(date_str) != 8 or not date_str.isdigit() or not seq_str.isdigit():
        raise ValueError(f"invalid saggar_id: {saggar_id}")
    return prefix, date_str, int(seq_str)


def saggar_id_matches_date(saggar_id: str, date: datetime | str) -> bool:
    """判断钵体编码是否属于指定日期（datetime 或 YYYY-MM-DD / YYYYMMDD）。"""
    if isinstance(date, datetime):
        target = format_saggar_date(date)
    else:
        target = date.replace("-", "")
    try:
        _, date_str, _ = parse_saggar_id(saggar_id)
    except ValueError:
        return False
    return date_str == target

