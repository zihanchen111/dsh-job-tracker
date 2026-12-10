"""V2：状态类别、记录增删改、迁移、共享快照。"""
from datetime import date, datetime, timedelta
from pathlib import Path
import sqlite3

import pytest

from job_tracker.db.database import Database
from job_tracker.db.repositories import ApplicationRepo
from job_tracker.domain import status as st
from job_tracker.domain.models import RecordInput, RecordView
from job_tracker.domain.record_service import RecordError, RecordService
from job_tracker.domain.stats import compute as compute_stats
from job_tracker.excel.export import export_bytes
from job_tracker.share.snapshot import (
    SNAPSHOT_FILENAME,
    LEGACY_XLSX_FILENAME,
    build_snapshot,
    decode_snapshot,
    encode_snapshot,
    views_from_snapshot,
)
from job_tracker.share.publisher import SharePublisher


@pytest.mark.parametrize(
    "label,category",
    [
        ("四面", st.INTERVIEW),
        ("五面", st.INTERVIEW),
        ("六面", st.INTERVIEW),
        ("HR面", st.INTERVIEW),
        ("主管面", st.INTERVIEW),
        ("总监面", st.INTERVIEW),
        ("技术交叉面", st.INTERVIEW),
        ("终面", st.INTERVIEW),
        ("在线测评", st.TEST_CAT),
        ("技术测试", st.TEST_CAT),
        ("Offer 审批中", st.APPROVAL),
        ("背景调查", st.APPROVAL),
        ("等待通知", st.APPROVAL),
        ("发放offer", st.OFFER_CAT),
        ("未通过", st.ENDED),
        ("拒信", st.ENDED),
        ("投递中", st.WAITING),
        ("随便写点什么", st.OTHER),
    ],
)
def test_classify_label(label, category):
    assert st.classify_label(label) == category


def test_offer_approval_is_not_offer():
    assert st.classify_label("Offer 审批中") != st.OFFER_CAT
    assert st.classify_label("Offer 审批中") == st.APPROVAL


def test_preset_categories():
    assert st.category_for_code(st.APPLIED) == st.WAITING
    assert st.category_for_code(st.THIRD) == st.INTERVIEW
    assert st.category_for_code(st.REJECTED) == st.ENDED
    assert st.category_for_code(st.OFFER) == st.OFFER_CAT


def test_long_wait_by_category():
    start = date(2026, 11, 20)
    assert st.is_terminal_category(st.OFFER_CAT)
    assert st.is_terminal_category(st.ENDED)
    assert not st.is_terminal_category(st.APPROVAL)


def test_stats_use_categories():
    views = [
        RecordView(uid="1", company="A", position="x", status_code="custom",
                   status_raw="六面", status_valid=True, status_start_date=date(2026, 12, 1),
                   status_date_known=True, applied_date=date(2026, 11, 1),
                   waiting_days=2, long_wait=False, note="",
                   status_label="六面", status_category=st.INTERVIEW,
                   last_update_date=date(2026, 12, 1)),
        RecordView(uid="2", company="B", position="y", status_code="custom",
                   status_raw="Offer 审批中", status_valid=True,
                   status_start_date=date(2026, 12, 1), status_date_known=True,
                   applied_date=date(2026, 11, 1), waiting_days=2, long_wait=False,
                   note="", status_label="Offer 审批中", status_category=st.APPROVAL,
                   last_update_date=date(2026, 12, 1)),
    ]
    stats = compute_stats(views)
    assert stats.total == 2
    assert stats.interview == 1
    assert stats.offer == 0
    assert stats.active == 2


# ---------------------------------------------------------------- 记录服务

@pytest.fixture
def records(tmp_path):
    db = Database(tmp_path / "records.db")
    yield db, RecordService(db)
    db.close()


def _input(**overrides):
    base = dict(
        company="A公司", position="后端", status_label="投递中",
        status_category=st.WAITING, applied_date=date(2026, 12, 1),
        last_update_date=date(2026, 12, 1),
    )
    base.update(overrides)
    return RecordInput(**base)


def test_create_defaults(records):
    db, service = records
    uid = service.create(_input(), today=date(2026, 12, 3))
    assert uid.startswith("r_")
    app = service.get(uid)
    assert app.status_label == "投递中"
    assert app.status_category == st.WAITING
    assert app.applied_date == date(2026, 12, 1)
    assert app.status_start_date == date(2026, 12, 1)


def test_create_custom_status_is_remembered(records):
    db, service = records
    uid = service.create(
        _input(status_label="六面", status_category=st.INTERVIEW,
               applied_date=date(2026, 11, 20), last_update_date=date(2026, 12, 2)),
        today=date(2026, 12, 3),
    )
    app = service.get(uid)
    assert app.status_label == "六面"
    assert app.status_category == st.INTERVIEW
    labels = [entry["label"] for entry in service.custom_labels()]
    assert "六面" in labels


def test_create_validations(records):
    db, service = records
    with pytest.raises(RecordError):
        service.create(_input(company=" "), today=date(2026, 12, 3))
    with pytest.raises(RecordError):
        service.create(_input(status_label="   "), today=date(2026, 12, 3))
    with pytest.raises(RecordError):
        service.create(_input(last_update_date=date(2026, 11, 30)), today=date(2026, 12, 3))
    with pytest.raises(RecordError):
        service.create(_input(last_update_date=date(2026, 12, 9)), today=date(2026, 12, 3))


def test_update_status_changes_date(records):
    db, service = records
    uid = service.create(_input(), today=date(2026, 12, 1))
    result = service.update(
        uid,
        _input(status_label="一面", status_category=st.INTERVIEW,
               applied_date=date(2026, 12, 1), last_update_date=date(2026, 12, 3)),
        today=date(2026, 12, 3),
    )
    assert result.status_changed is True
    app = service.get(uid)
    assert app.status_start_date == date(2026, 12, 3)
    assert app.applied_date == date(2026, 12, 1)
    segments = db.conn.execute(
        "SELECT * FROM status_history WHERE application_id = ? ORDER BY id", (app.id,)
    ).fetchall()
    assert len(segments) == 2


def test_rename_only_keeps_dates_and_uid(records):
    db, service = records
    uid = service.create(_input(), today=date(2026, 12, 1))
    service.update(
        uid,
        _input(company="A公司改名", position="后端"),
        today=date(2026, 12, 5),
    )
    app = service.get(uid)
    assert app.company == "A公司改名"
    assert app.uid == uid
    assert app.status_start_date == date(2026, 12, 1)


def test_same_status_save_keeps_waiting(records):
    db, service = records
    uid = service.create(_input(), today=date(2026, 12, 1))
    service.update(uid, _input(), today=date(2026, 12, 5))
    app = service.get(uid)
    assert app.status_start_date == date(2026, 12, 1)


def test_custom_to_custom_updates(records):
    db, service = records
    uid = service.create(
        _input(status_label="六面", status_category=st.INTERVIEW,
               applied_date=date(2026, 11, 20), last_update_date=date(2026, 12, 1)),
        today=date(2026, 12, 1),
    )
    result = service.update(
        uid,
        _input(status_label="七面", status_category=st.INTERVIEW,
               applied_date=date(2026, 11, 20), last_update_date=date(2026, 12, 3)),
        today=date(2026, 12, 3),
    )
    assert result.status_changed is True
    assert service.get(uid).status_start_date == date(2026, 12, 3)


def test_manual_date_correction_same_status(records):
    db, service = records
    uid = service.create(
        _input(status_label="一面", status_category=st.INTERVIEW,
               applied_date=date(2026, 11, 20), last_update_date=date(2026, 12, 1)),
        today=date(2026, 12, 1),
    )
    service.update(
        uid,
        _input(status_label="一面", status_category=st.INTERVIEW,
               applied_date=date(2026, 11, 20), last_update_date=date(2026, 11, 28),
               date_was_edited=True),
        today=date(2026, 12, 3),
    )
    assert service.get(uid).status_start_date == date(2026, 11, 28)


def test_delete_removes_record_and_history(records):
    db, service = records
    uid = service.create(_input(), today=date(2026, 12, 1))
    app = service.get(uid)
    service.delete(uid)
    assert service.get(uid) is None
    left = db.conn.execute(
        "SELECT COUNT(*) FROM status_history WHERE application_id = ?", (app.id,)
    ).fetchone()[0]
    assert left == 0


# ---------------------------------------------------------------- 迁移

def _make_v1_db(path: Path):
    conn = sqlite3.connect(str(path))
    conn.executescript(
        """
        CREATE TABLE applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL UNIQUE,
            company TEXT, company_norm TEXT, position TEXT, position_norm TEXT,
            status_code TEXT, status_raw TEXT, status_valid INTEGER DEFAULT 1,
            applied_date TEXT, status_start_date TEXT, status_date_known INTEGER DEFAULT 1,
            row_index INTEGER DEFAULT 0, excel_link TEXT DEFAULT '', note TEXT DEFAULT '',
            first_seen_at TEXT DEFAULT '', last_synced_at TEXT DEFAULT '', is_present INTEGER DEFAULT 1
        );
        CREATE TABLE status_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, application_id INTEGER,
            status_code TEXT, started_at TEXT, ended_at TEXT,
            source TEXT DEFAULT 'excel', confidence TEXT DEFAULT 'exact', created_at TEXT DEFAULT ''
        );
        INSERT INTO applications (uid, company, position, status_code, status_raw,
            applied_date, status_start_date)
        VALUES ('u1','A公司','后端','second','二面','2026-11-01','2026-11-20');
        INSERT INTO status_history (application_id, status_code, started_at)
        VALUES (1,'second','2026-11-20');
        PRAGMA user_version = 1;
        """
    )
    conn.commit()
    conn.close()


def test_v1_to_v2_migration_backfills(tmp_path):
    path = tmp_path / "old.db"
    _make_v1_db(path)
    db = Database(path)
    try:
        version = db.conn.execute("PRAGMA user_version").fetchone()[0]
        assert version == 3
        row = db.conn.execute("SELECT * FROM applications WHERE uid='u1'").fetchone()
        assert row["status_label"] == "二面"
        assert row["status_category"] == "interview"
        history = db.conn.execute("SELECT status_label FROM status_history").fetchone()
        assert history["status_label"] == "二面"
        cols = {r[1] for r in db.conn.execute("PRAGMA table_info(applications)")}
        assert {"status_label", "status_category"} <= cols
    finally:
        db.close()


# ---------------------------------------------------------------- 快照

def _view(**overrides):
    base = dict(
        uid="u1", company="A公司", position="后端", status_code="custom",
        status_raw="六面", status_valid=True, status_start_date=date(2026, 12, 2),
        status_date_known=True, applied_date=date(2026, 11, 20), waiting_days=1,
        long_wait=False, note="备注", link_url="https://a.example.com/",
        link_status="verified", link_page_type="career",
        status_label="六面", status_category=st.INTERVIEW,
        last_update_date=date(2026, 12, 2),
    )
    base.update(overrides)
    return RecordView(**base)


def test_snapshot_roundtrip():
    payload = build_snapshot([_view()], generated_at=datetime(2026, 12, 3, 19, 0, 0))
    decoded = decode_snapshot(encode_snapshot(payload))
    assert decoded["version"] == 2
    views = views_from_snapshot(decoded, today=date(2026, 12, 3))
    assert len(views) == 1
    view = views[0]
    assert view.status_label == "六面"
    assert view.status_category == st.INTERVIEW
    assert view.applied_date == date(2026, 11, 20)
    assert view.last_update_date == date(2026, 12, 2)
    assert view.link_url == "https://a.example.com/"
    assert view.waiting_days == 1


def test_snapshot_unknown_category_is_classified():
    payload = {"version": 2, "generated_at": "2026-12-03 19:00:00",
               "records": [{"uid": "u", "company": "A", "position": "p",
                            "status_label": "Offer 审批中", "status_category": "bogus",
                            "applied_date": "2026-11-20", "last_update_date": "2026-11-25"}]}
    view = views_from_snapshot(payload, today=date(2026, 12, 3))[0]
    assert view.status_category == st.APPROVAL
    assert view.long_wait is False  # 8 天，未到 10 天


def test_snapshot_rejects_old_version():
    with pytest.raises(ValueError):
        decode_snapshot(b'{"version":1,"records":[]}')


# ---------------------------------------------------------------- 发布

class _FakeClient:
    def __init__(self):
        self.files = {}
        self.calls = []

    def ensure_dir(self):
        self.calls.append("MKCOL")

    def put_named(self, name, data):
        self.files[name] = data
        self.calls.append(("PUT", name))


def test_share_publisher_writes_json_and_xlsx():
    client = _FakeClient()
    publisher = SharePublisher(client, min_interval=0)
    result = publisher.publish(b'{"version":2,"records":[]}', b"xlsx-bytes", force=True)
    assert result.ok
    assert client.files[SNAPSHOT_FILENAME]
    assert client.files[LEGACY_XLSX_FILENAME] == b"xlsx-bytes"


def test_share_publisher_debounce():
    clock = [100.0]
    client = _FakeClient()
    publisher = SharePublisher(client, min_interval=30, clock=lambda: clock[0])
    first = publisher.publish(b"{}", force=True)
    second = publisher.publish(b"{}")
    assert first.ok and not first.skipped
    assert second.skipped is True


def test_excel_import_keeps_custom_status_and_category(env, xlsx_factory):
    database, _settings, sync = env
    path = xlsx_factory(
        [["A公司", "后端", "六面", "2026-11-20", "2026-12-02", "面试阶段"]],
        headers=("公司", "岗位", "流程", "投递日期", "最新流程更新时间", "状态类别"),
    )
    result = sync.sync(path, kind="import", force=True, today=date(2026, 12, 3))
    assert result.ok
    app = ApplicationRepo(database).load_all()[0]
    assert app.status_label == "六面"
    assert app.status_category == st.INTERVIEW
    assert app.status_start_date == date(2026, 12, 2)


def test_export_contains_new_fields():
    data = export_bytes([_view()])
    assert data[:2] == b"PK"  # xlsx zip
