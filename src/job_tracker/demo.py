"""示例数据：与正式数据完全隔离，使用独立 demo.db。"""
from __future__ import annotations

from datetime import date, timedelta
from typing import List, Tuple

from .db.database import Database
from .db.repositories import ApplicationRepo
from .domain.models import RecordInput
from .domain.record_service import RecordService
from .domain import status as st

DEMO_RECORDS: List[Tuple[str, str, str, str, int, int]] = [
    # 公司, 岗位, 状态名, 类别, 投递距今天数, 最新流程距今天数
    ("星海智能", "算法工程师", "二面", st.INTERVIEW, 26, 4),
    ("云杉科技", "后端开发", "投递中", st.WAITING, 9, 9),
    ("极光数据", "数据分析", "笔试", st.TEST_CAT, 18, 7),
    ("远山网络", "前端开发", "HR 面", st.INTERVIEW, 32, 12),
    ("青禾机器人", "嵌入式软件", "Offer审批中", st.APPROVAL, 40, 3),
    ("北辰云计算", "产品经理", "未通过", st.ENDED, 45, 20),
    ("松间信息", "测试开发", "发放offer", st.OFFER_CAT, 50, 2),
]


def ensure_demo_data(db: Database) -> None:
    """只在 demo.db 为空时写入虚构数据。"""
    if ApplicationRepo(db).load_all(include_removed=True):
        return
    service = RecordService(db)
    today = date.today()
    for company, position, label, category, applied_ago, updated_ago in DEMO_RECORDS:
        applied = today - timedelta(days=applied_ago)
        updated = today - timedelta(days=updated_ago)
        service.create(
            RecordInput(
                company=company,
                position=position,
                status_label=label,
                status_category=category,
                applied_date=applied,
                last_update_date=updated,
                note="示例数据，可随时退出示例模式",
            ),
            today=today,
        )
