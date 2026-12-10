"""数据访问层：各表读写，全部走单连接与显式事务。"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from ..config import DEFAULTS
from ..domain.models import Application, ParsedRecord
from .database import Database


def iso(value: Optional[date]) -> Optional[str]:
    return value.isoformat() if value else None


def parse_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_iso() -> str:
    return date.today().isoformat()


_APP_FIELDS = (
    "id", "uid", "company", "company_norm", "position", "position_norm",
    "status_code", "status_raw", "status_valid", "applied_date",
    "status_start_date", "status_date_known", "row_index", "excel_link",
    "note", "first_seen_at", "last_synced_at", "is_present",
)


def _row_to_app(row: sqlite3.Row) -> Application:
    data = dict(row)
    return Application(
        id=data["id"],
        uid=data["uid"],
        company=data["company"] or "",
        company_norm=data["company_norm"] or "",
        position=data["position"] or "",
        position_norm=data["position_norm"] or "",
        status_code=data["status_code"] or "applied",
        status_raw=data["status_raw"] or "",
        status_label=data.get("status_label") or "",
        status_category=data.get("status_category") or "other",
        status_valid=bool(data["status_valid"]),
        applied_date=parse_date(data["applied_date"]),
        status_start_date=parse_date(data["status_start_date"]),
        status_date_known=bool(data["status_date_known"]),
        row_index=data["row_index"] or 0,
        excel_link=data["excel_link"] or "",
        note=data["note"] or "",
        first_seen_at=data["first_seen_at"] or "",
        last_synced_at=data["last_synced_at"] or "",
        is_present=bool(data["is_present"]),
        created_at=data.get("created_at") or "",
        updated_at=data.get("updated_at") or "",
    )


class ApplicationRepo:
    def __init__(self, db: Database):
        self.db = db

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.conn

    def load_all(self, include_removed: bool = True) -> List[Application]:
        sql = "SELECT * FROM applications"
        if not include_removed:
            sql += " WHERE is_present = 1"
        sql += " ORDER BY id"
        return [_row_to_app(row) for row in self.conn.execute(sql)]

    def get(self, uid: str) -> Optional[Application]:
        row = self.conn.execute(
            "SELECT * FROM applications WHERE uid = ?", (uid,)
        ).fetchone()
        return _row_to_app(row) if row else None

    def insert(
        self,
        record: ParsedRecord,
        start: Optional[date],
        known: bool,
        now: str,
    ) -> int:
        from ..domain import status as st

        cur = self.conn.execute(
            """INSERT INTO applications
               (uid, company, company_norm, position, position_norm,
                status_code, status_raw, status_label, status_category, status_valid,
                applied_date, status_start_date, status_date_known, row_index, excel_link,
                note, first_seen_at, last_synced_at, is_present, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)""",
            (
                record.uid, record.company, record.company_norm,
                record.position, record.position_norm, record.status_code,
                record.status_raw, st.display_label(record.status_code, record.status_raw),
                record.status_category or st.category_of(record.status_raw, record.status_code),
                1 if record.status_valid else 0,
                iso(record.applied_date), iso(start), 1 if known else 0,
                record.row_index, record.excel_link, record.note,
                now, now, now, now,
            ),
        )
        return int(cur.lastrowid)

    def update(
        self,
        app_id: int,
        record: ParsedRecord,
        start: Optional[date],
        known: bool,
        now: str,
    ) -> None:
        from ..domain import status as st

        self.conn.execute(
            """UPDATE applications SET
                 company = ?, company_norm = ?, position = ?, position_norm = ?,
                 status_code = ?, status_raw = ?, status_label = ?, status_category = ?,
                 status_valid = ?,
                 applied_date = ?, status_start_date = ?, status_date_known = ?,
                 row_index = ?, excel_link = ?, note = ?,
                 last_synced_at = ?, updated_at = datetime('now', 'localtime'), is_present = 1
               WHERE id = ?""",
            (
                record.company, record.company_norm, record.position,
                record.position_norm, record.status_code, record.status_raw,
                st.display_label(record.status_code, record.status_raw),
                record.status_category or st.category_of(record.status_raw, record.status_code),
                1 if record.status_valid else 0, iso(record.applied_date),
                iso(start), 1 if known else 0, record.row_index,
                record.excel_link, record.note, now, app_id,
            ),
        )

    def save_manual(
        self,
        app_id: int,
        company: str,
        company_norm: str,
        position: str,
        position_norm: str,
        status_code: str,
        status_label: str,
        status_category: str,
        applied_date: Optional[date],
        last_update_date: Optional[date],
        note: str,
        now: str,
    ) -> None:
        """挂件内编辑保存（显示名与类别由表单决定）。"""
        self.conn.execute(
            """UPDATE applications SET
                 company = ?, company_norm = ?, position = ?, position_norm = ?,
                 status_code = ?, status_raw = ?, status_label = ?, status_category = ?,
                 status_valid = 1,
                 applied_date = ?, status_start_date = ?, status_date_known = 1,
                 last_synced_at = ?, updated_at = datetime('now', 'localtime'), is_present = 1
               WHERE id = ?""",
            (
                company, company_norm, position, position_norm,
                status_code, status_label, status_label, status_category,
                iso(applied_date), iso(last_update_date), now, app_id,
            ),
        )

    def set_note(self, app_id: int, note: str) -> None:
        self.conn.execute("UPDATE applications SET note = ? WHERE id = ?", (note, app_id))

    def delete(self, app_id: int) -> None:
        """硬删除（历史随外键级联）；调用前应已做数据库备份。"""
        self.conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))

    def insert_manual(
        self,
        uid: str,
        company: str,
        company_norm: str,
        position: str,
        position_norm: str,
        status_code: str,
        status_label: str,
        status_category: str,
        applied_date: Optional[date],
        last_update_date: Optional[date],
        note: str,
        now: str,
    ) -> int:
        cur = self.conn.execute(
            """INSERT INTO applications
               (uid, company, company_norm, position, position_norm,
                status_code, status_raw, status_label, status_category, status_valid,
                applied_date, status_start_date, status_date_known, row_index, excel_link,
                note, first_seen_at, last_synced_at, is_present, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,1,?,?,1,0,'',?,?,?,1,?,?)""",
            (
                uid, company, company_norm, position, position_norm,
                status_code, status_label, status_label, status_category,
                iso(applied_date), iso(last_update_date), note, now, now, now, now,
            ),
        )
        return int(cur.lastrowid)

    def set_start(self, app_id: int, start: Optional[date], known: bool) -> None:
        self.conn.execute(
            "UPDATE applications SET status_start_date = ?, status_date_known = ? WHERE id = ?",
            (iso(start), 1 if known else 0, app_id),
        )

    def mark_absent(self, uids: Iterable[str], now: str) -> int:
        uids = [u for u in uids if u]
        if not uids:
            return 0
        changed = 0
        for start in range(0, len(uids), 400):
            chunk = uids[start:start + 400]
            placeholders = ",".join("?" for _ in chunk)
            cur = self.conn.execute(
                "UPDATE applications SET is_present = 0, last_synced_at = ? "
                "WHERE is_present = 1 AND uid IN (%s)" % placeholders,
                [now] + chunk,
            )
            changed += cur.rowcount or 0
        return changed

    def set_present(self, app_id: int) -> None:
        self.conn.execute("UPDATE applications SET is_present = 1 WHERE id = ?", (app_id,))


class HistoryRepo:
    def __init__(self, db: Database):
        self.db = db

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.conn

    def open_segment(
        self,
        application_id: int,
        status_code: str,
        started_at: date,
        confidence: str = "exact",
        source: str = "excel",
        status_label: str = "",
    ) -> int:
        cur = self.conn.execute(
            """INSERT INTO status_history
               (application_id, status_code, status_label, started_at, ended_at,
                source, confidence, created_at)
               VALUES (?,?,?,?,NULL,?,?,?)""",
            (
                application_id, status_code, status_label,
                started_at.isoformat(), source, confidence, now_iso(),
            ),
        )
        return int(cur.lastrowid)

    def set_open_start(self, application_id: int, started_at: date) -> None:
        """校正当前状态段的起点（用户补录日期 / Excel 提供更晚日期）。"""
        self.conn.execute(
            "UPDATE status_history SET started_at = ?, confidence = 'exact' "
            "WHERE application_id = ? AND ended_at IS NULL",
            (started_at.isoformat(), application_id),
        )

    def close_open(self, application_id: int, ended_at: date) -> None:
        self.conn.execute(
            "UPDATE status_history SET ended_at = ? "
            "WHERE application_id = ? AND ended_at IS NULL",
            (ended_at.isoformat(), application_id),
        )

    def list_for(self, application_id: int) -> List[Dict[str, object]]:
        rows = self.conn.execute(
            "SELECT * FROM status_history WHERE application_id = ? ORDER BY started_at, id",
            (application_id,),
        )
        return [dict(row) for row in rows]

    def open_segment_for(self, application_id: int) -> Optional[Dict[str, object]]:
        row = self.conn.execute(
            "SELECT * FROM status_history WHERE application_id = ? AND ended_at IS NULL "
            "ORDER BY id DESC LIMIT 1",
            (application_id,),
        ).fetchone()
        return dict(row) if row else None


class OverrideRepo:
    """用户手动补录的日期等字段，优先于 Excel 推导，且不被同步覆盖。"""

    FIELDS = ("applied_date", "status_start_date", "link_url")

    def __init__(self, db: Database):
        self.db = db

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.conn

    def get(self, application_id: int) -> Dict[str, str]:
        rows = self.conn.execute(
            "SELECT field, value FROM field_overrides WHERE application_id = ?",
            (application_id,),
        )
        return {row["field"]: row["value"] or "" for row in rows}

    def set(self, application_id: int, field: str, value: Optional[str]) -> None:
        with self.db.lock:
            if value:
                self.conn.execute(
                    "INSERT INTO field_overrides (application_id, field, value, updated_at) "
                    "VALUES (?,?,?,?) ON CONFLICT(application_id, field) "
                    "DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                    (application_id, field, value, now_iso()),
                )
            else:
                self.conn.execute(
                    "DELETE FROM field_overrides WHERE application_id = ? AND field = ?",
                    (application_id, field),
                )
            self.conn.commit()

    def clear(self, application_id: int) -> None:
        self.conn.execute(
            "DELETE FROM field_overrides WHERE application_id = ?", (application_id,)
        )


class LinkRepo:
    def __init__(self, db: Database):
        self.db = db

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.conn

    def get(self, company_norm: str) -> Optional[Dict[str, object]]:
        row = self.conn.execute(
            "SELECT * FROM link_cache WHERE company_norm = ?", (company_norm,)
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        try:
            data["candidates"] = json.loads(data.get("candidates_json") or "[]")
        except ValueError:
            data["candidates"] = []
        return data

    def load_all(self) -> Dict[str, Dict[str, object]]:
        result = {}
        for row in self.conn.execute("SELECT * FROM link_cache"):
            data = dict(row)
            try:
                data["candidates"] = json.loads(data.get("candidates_json") or "[]")
            except ValueError:
                data["candidates"] = []
            result[data["company_norm"]] = data
        return result

    def upsert(
        self,
        company_norm: str,
        company: str,
        url: str,
        page_type: str = "",
        source: str = "search",
        status: str = "verified",
        score: int = 0,
        http_status: Optional[int] = None,
        candidates: Optional[Sequence[Dict[str, object]]] = None,
    ) -> None:
        stamp = now_iso()
        self.conn.execute(
            """INSERT INTO link_cache
               (company_norm, company, url, page_type, source, status, score,
                http_status, verified_at, last_checked_at, fail_count, candidates_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,0,?)
               ON CONFLICT(company_norm) DO UPDATE SET
                 company = excluded.company, url = excluded.url,
                 page_type = excluded.page_type, source = excluded.source,
                 status = excluded.status, score = excluded.score,
                 http_status = excluded.http_status,
                 verified_at = CASE WHEN excluded.status = 'verified' THEN excluded.verified_at ELSE link_cache.verified_at END,
                 last_checked_at = excluded.last_checked_at,
                 fail_count = CASE WHEN excluded.status = 'verified' THEN 0 ELSE link_cache.fail_count END,
                 candidates_json = excluded.candidates_json""",
            (
                company_norm, company, url, page_type, source, status, score,
                http_status,
                stamp if status == "verified" else None,
                stamp,
                json.dumps(list(candidates or []), ensure_ascii=False),
            ),
        )

    def mark_checked(
        self,
        company_norm: str,
        http_status: Optional[int],
        status: Optional[str] = None,
        fail_increment: bool = False,
    ) -> None:
        sql = (
            "UPDATE link_cache SET last_checked_at = ?, http_status = ?, "
            "fail_count = fail_count + ? "
        )
        params: List[object] = [now_iso(), http_status, 1 if fail_increment else 0]
        if status:
            sql += ", status = ? "
            params.append(status)
        sql += "WHERE company_norm = ?"
        params.append(company_norm)
        self.conn.execute(sql, params)

    def delete(self, company_norm: str) -> None:
        self.conn.execute("DELETE FROM link_cache WHERE company_norm = ?", (company_norm,))

    def candidates(self) -> List[Tuple[str, str]]:
        rows = self.conn.execute(
            "SELECT company_norm, company FROM link_cache ORDER BY company"
        )
        return [(row["company_norm"], row["company"]) for row in rows]

    def log_probe(
        self, company_norm: str, url: str, kind: str, http_status: Optional[int], result: str
    ) -> None:
        self.conn.execute(
            "INSERT INTO link_probe_log (company_norm, url, kind, http_status, result, at) "
            "VALUES (?,?,?,?,?,?)",
            (company_norm, url, kind, http_status, result, now_iso()),
        )


class SettingsRepo:
    def __init__(self, db: Database):
        self.db = db
        self._cache: Optional[Dict[str, str]] = None

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.conn

    def _load(self) -> Dict[str, str]:
        if self._cache is None:
            self._cache = {
                row["key"]: row["value"] for row in self.conn.execute("SELECT key, value FROM settings")
            }
        return self._cache

    def get(self, key: str, default: Optional[str] = None):
        raw = self._load().get(key)
        if raw is None:
            raw = DEFAULTS.get(key)
            return raw if default is None else (raw if raw is not None else default)
        return raw

    def get_int(self, key: str, default: int = 0) -> int:
        try:
            return int(self.get(key, default))
        except (TypeError, ValueError):
            return default

    def get_bool(self, key: str, default: bool = False) -> bool:
        value = self.get(key)
        if value is None:
            return default
        return str(value).strip().lower() in ("1", "true", "yes", "on")

    def set(self, key: str, value: object) -> None:
        if isinstance(value, bool):
            text = "1" if value else "0"
        else:
            text = "" if value is None else str(value)
        with self.db.lock:
            self.conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, text),
            )
            self.conn.commit()
        if self._cache is None:
            self._cache = {}
        self._cache[key] = text

    def set_many(self, values: Dict[str, object]) -> None:
        for key, value in values.items():
            self.set(key, value)


class CustomStatusRepo:
    """用户自定义状态：记住名称与类别，下次可直接选。"""

    def __init__(self, db: Database):
        self.db = db

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.conn

    def list(self) -> List[Dict[str, object]]:
        rows = self.conn.execute(
            "SELECT * FROM custom_statuses ORDER BY use_count DESC, last_used_at DESC, label"
        )
        return [dict(row) for row in rows]

    def remember(self, label: str, category: str) -> None:
        label = (label or "").strip()
        if not label:
            return
        stamp = now_iso()
        self.conn.execute(
            """INSERT INTO custom_statuses (label, category, created_at, last_used_at, use_count)
               VALUES (?,?,?,?,1)
               ON CONFLICT(label) DO UPDATE SET
                 category = excluded.category,
                 last_used_at = excluded.last_used_at,
                 use_count = custom_statuses.use_count + 1""",
            (label, category, stamp, stamp),
        )
        self.conn.commit()

    def category_of(self, label: str) -> Optional[str]:
        row = self.conn.execute(
            "SELECT category FROM custom_statuses WHERE label = ?", (label,)
        ).fetchone()
        return str(row["category"]) if row else None


class SyncLogRepo:
    def __init__(self, db: Database):
        self.db = db

    def add(
        self,
        kind: str,
        started_at: str,
        finished_at: str,
        rows_total: int,
        rows_changed: int,
        ok: bool,
        message: str = "",
    ) -> None:
        self.db.conn.execute(
            "INSERT INTO sync_log (kind, started_at, finished_at, rows_total, rows_changed, ok, message) "
            "VALUES (?,?,?,?,?,?,?)",
            (kind, started_at, finished_at, rows_total, rows_changed, 1 if ok else 0, message),
        )
        self.db.conn.commit()

    def last(self) -> Optional[Dict[str, object]]:
        row = self.db.conn.execute(
            "SELECT * FROM sync_log ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

