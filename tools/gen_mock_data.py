"""生成测试用模拟数据：100+ 条记录，覆盖各种边界。

用法：python tools/gen_mock_data.py [输出路径]
"""
from __future__ import annotations

import random
import sys
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "tests" / "fixtures" / "mock_120.xlsx"

COMPANIES = [
    "星海智能", "云杉科技", "远光数据", "青禾机器人", "北辰云计算", "松间信息",
    "白露网络", "长风数据", "知微科技", "南栀智能", "清川信息", "拾光机器人",
]

POSITIONS = [
    "算法工程师", "算法工程师", "机器学习工程师", "后端开发", "前端开发",
    "产品经理", "数据分析", "测试开发", "嵌入式软件", "感知算法", "CV算法",
    "NLP算法", "大模型训练", "推荐算法", "系统架构", "硬件工程师", "HR实习生",
]

STATUSES = ["投递中", "投递中", "一面", "二面", "三面", "笔试", "发放offer", "被拒", "待入职"]
BAD_STATUSES = ["已投👇", "Waiting", "流程中"]


def build(count: int = 120) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "投递记录"
    sheet.append(["公司", "岗位", "流程", "投递日期", "状态更新日期", "招聘链接", "备注"])

    rng = random.Random(20261203)
    today = date.today()

    pairs = [(company, position) for company in COMPANIES for position in POSITIONS]
    rng.shuffle(pairs)
    rows = 0
    for index, (company, position) in enumerate(pairs[:count], start=1):
        status = rng.choice(STATUSES)
        if index == 7:
            status = BAD_STATUSES[0]
        if index == 29:
            status = BAD_STATUSES[1]

        applied = today - timedelta(days=rng.randint(0, 90))
        if rows % 11 == 0:
            applied_text = applied.strftime("%Y.%m.%d")
        elif rows % 13 == 0:
            applied_text = applied.strftime("%Y年%m月%d日")
        elif rows % 17 == 0:
            applied_text = ""
        else:
            applied_text = applied.strftime("%Y-%m-%d")

        update = ""
        if rows % 5 == 0:
            update = (applied + timedelta(days=rng.randint(0, 12))).strftime("%Y-%m-%d")
        elif rows % 7 == 0:
            update = "2026/13/45"

        link = ""
        if rows % 9 == 0:
            link = "https://www.example.com/careers?company=%d" % rows

        note = ""
        if rows % 6 == 0:
            note = "内推人：张三 / 每周三面试"
        if rows % 31 == 0:
            note = "这家公司有两个岗位，注意区分"

        sheet.append([company, position, status, applied_text, update, link, note])
        rows += 1

    sheet.append([])
    sheet.append([])
    for column, width in zip("ABCDEFG", (20, 26, 12, 14, 14, 36, 28)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"

    DEFAULT_OUT.parent.mkdir(parents=True, exist_ok=True)
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(out)
    return out


if __name__ == "__main__":
    path = build()
    print("模拟数据已生成：%s" % path)
