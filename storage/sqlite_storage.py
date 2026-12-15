"""
SQLite 存储 - 异步
"""
import json
import os
import sqlite3
from pathlib import Path
from typing import List, Optional

import aiosqlite
from loguru import logger

from models import NewsItem


class StorageWriteError(RuntimeError):
    """数据库写入失败（与“记录已存在”区分）。"""


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS news (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    source TEXT NOT NULL,
    source_name TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    publish_time REAL NOT NULL DEFAULT 0,
    fetch_time REAL NOT NULL DEFAULT 0,
    category TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL DEFAULT '',
    importance INTEGER NOT NULL DEFAULT 2,
    importance_reason TEXT NOT NULL DEFAULT '',
    importance_band TEXT NOT NULL DEFAULT '',
    info_weight REAL NOT NULL DEFAULT 0,
    info_weight_band TEXT NOT NULL DEFAULT '',
    info_weight_reason TEXT NOT NULL DEFAULT '',
    related_stocks TEXT NOT NULL DEFAULT '[]',
    tags TEXT NOT NULL DEFAULT '[]',
    is_breaking INTEGER NOT NULL DEFAULT 0,
    is_update INTEGER NOT NULL DEFAULT 0,
    content_hash TEXT NOT NULL DEFAULT '',
    raw_data TEXT NOT NULL DEFAULT '{}',
    folded_sources TEXT NOT NULL DEFAULT '[]',
    folded_count INTEGER NOT NULL DEFAULT 0,
    is_multi INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_news_publish_time ON news(publish_time);
CREATE INDEX IF NOT EXISTS idx_news_source ON news(source, source_id);
CREATE INDEX IF NOT EXISTS idx_news_content_hash ON news(content_hash);
CREATE INDEX IF NOT EXISTS idx_news_importance ON news(importance);
CREATE UNIQUE INDEX IF NOT EXISTS idx_news_unique ON news(source, source_id);
"""


class SQLiteStorage:
    """异步 SQLite 存储"""

    def __init__(self, db_path: str = "./data/news.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = None
        self._known_keys = None

    async def _db(self):
        """复用同一条连接。

        每次 save 都 aiosqlite.connect() 会新建线程 + 提交事务，实测 19ms/条，
        一次完整抓取 2000+ 次调用就是几十秒。这里只建一次连接，并用 WAL 让提交
        不再每次都 fsync。
        """
        if self._conn is None:
            conn = await aiosqlite.connect(self.db_path)
            await conn.execute("PRAGMA journal_mode=WAL")
            await conn.execute("PRAGMA synchronous=NORMAL")
            self._conn = conn
        return self._conn

    async def close(self):
        """关闭复用的连接（进程退出/测试结束时调用）。"""
        if self._conn is not None:
            try:
                await self._conn.close()
            finally:
                self._conn = None
                self._known_keys = None

    async def _existing_keys(self) -> set:
        """(source, source_id) 全集，懒加载一次。

        重复运行时 2000+ 条全都已在库里，逐条 INSERT OR IGNORE + commit 要
        0.5s；先在内存里判存在，命中就不碰数据库。
        """
        if self._known_keys is None:
            db = await self._db()
            async with db.execute("SELECT source, source_id FROM news") as cur:
                rows = await cur.fetchall()
            self._known_keys = {(row[0], row[1]) for row in rows}
        return self._known_keys

    async def init_db(self):
        """初始化数据库表（含旧库字段迁移）"""
        db = await self._db()
        await db.executescript(SCHEMA_SQL)

        # 兼容旧库：补充多平台折叠字段
        async with db.execute("PRAGMA table_info(news)") as cur:
            columns = {row[1] for row in await cur.fetchall()}
        migrations = {
            "folded_sources": "TEXT NOT NULL DEFAULT '[]'",
            "folded_count": "INTEGER NOT NULL DEFAULT 0",
            "is_multi": "INTEGER NOT NULL DEFAULT 0",
            "importance_reason": "TEXT NOT NULL DEFAULT ''",
            "importance_band": "TEXT NOT NULL DEFAULT ''",
            "info_weight": "REAL NOT NULL DEFAULT 0",
            "info_weight_band": "TEXT NOT NULL DEFAULT ''",
            "info_weight_reason": "TEXT NOT NULL DEFAULT ''",
        }
        for column, ddl in migrations.items():
            if column not in columns:
                await db.execute(f"ALTER TABLE news ADD COLUMN {column} {ddl}")
                logger.info(f"数据库迁移：新增字段 {column}")

        await db.commit()
        logger.info(f"数据库初始化完成: {self.db_path}")

    async def save(self, item: NewsItem) -> bool:
        """保存单条新闻，已存在则忽略（返回 False）"""
        known = await self._existing_keys()
        if (item.source, item.id) in known:
            return False
        sql = """
            INSERT OR IGNORE INTO news
            (source_id, source, source_name, title, content, url,
             publish_time, fetch_time, category, channel, importance, importance_reason,
             importance_band,
             info_weight, info_weight_band, info_weight_reason,
             related_stocks, tags, is_breaking, is_update, content_hash, raw_data, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            item.id,
            item.source,
            item.source_name,
            item.title,
            item.content,
            item.url,
            item.publish_time,
            item.fetch_time,
            item.category,
            item.channel,
            int(item.importance),
            str(item.importance_reason or ""),
            str(item.importance_band or ""),
            float(item.info_weight or 0),
            str(item.info_weight_band or ""),
            str(item.info_weight_reason or ""),
            json.dumps(item.related_stocks, ensure_ascii=False),
            json.dumps(item.tags, ensure_ascii=False),
            1 if item.is_breaking else 0,
            1 if item.is_update else 0,
            item.content_hash,
            json.dumps(item.raw_data, ensure_ascii=False),
            item.fetch_time,
        )
        try:
            db = await self._db()
            cur = await db.execute(sql, params)
            await db.commit()
            inserted = cur.rowcount > 0
            await cur.close()
            known.add((item.source, item.id))
            return inserted
        except Exception as e:
            logger.error(f"保存新闻失败 [{item.source}]: {e}")
            raise StorageWriteError(str(e)) from e

    async def save_batch(self, items: List[NewsItem]) -> int:
        """批量保存，返回新增条数"""
        if not items:
            return 0
        count = 0
        for item in items:
            if await self.save(item):
                count += 1
        return count

    async def update_fold(self, item: NewsItem) -> bool:
        """把折叠信息（重复来源列表 / 多平台标记）更新到已保存的报道行"""
        sql = """
            UPDATE news
            SET folded_sources = ?, folded_count = ?, is_multi = ?, importance_reason = ?
            WHERE source = ? AND source_id = ?
        """
        params = (
            json.dumps(item.folded_sources, ensure_ascii=False),
            int(item.folded_count),
            1 if item.is_multi_source else 0,
            str(item.importance_reason or ""),
            item.source,
            item.id,
        )
        try:
            db = await self._db()
            cur = await db.execute(sql, params)
            await db.commit()
            updated = cur.rowcount > 0
            await cur.close()
            return updated
        except Exception as e:
            logger.error(f"更新折叠信息失败 [{item.source}]: {e}")
            return False

    async def update_fold_batch(self, items: List[NewsItem]) -> int:
        """批量更新折叠信息：一次 executemany + 一次 commit。"""
        if not items:
            return 0
        sql = """
            UPDATE news
            SET folded_sources = ?, folded_count = ?, is_multi = ?, importance_reason = ?
            WHERE source = ? AND source_id = ?
        """
        params = [
            (
                json.dumps(item.folded_sources, ensure_ascii=False),
                int(item.folded_count),
                1 if item.is_multi_source else 0,
                str(item.importance_reason or ""),
                item.source,
                item.id,
            )
            for item in items
        ]
        try:
            db = await self._db()
            cur = await db.executemany(sql, params)
            await db.commit()
            count = cur.rowcount
            await cur.close()
            return count
        except Exception as e:
            logger.error(f"批量更新折叠信息失败: {e}")
            return 0

    async def update_information_weights(self, items: List[NewsItem]) -> int:
        """把 W rubric 结果（importance/档位/W 三字段）写回已入库记录。"""
        if not items:
            return 0
        sql = """
            UPDATE news
            SET importance = ?, importance_reason = ?, importance_band = ?,
                info_weight = ?, info_weight_band = ?, info_weight_reason = ?
            WHERE source = ? AND source_id = ?
        """
        params = [
            (int(i.importance or 0), str(i.importance_reason or ""),
             str(i.importance_band or ""), float(i.info_weight or 0),
             str(i.info_weight_band or ""),
             str(i.info_weight_reason or ""), i.source, i.id)
            for i in items
        ]
        try:
            db = await self._db()
            cur = await db.executemany(sql, params)
            await db.commit()
            count = cur.rowcount
            await cur.close()
            return count
        except Exception as e:
            logger.error(f"批量更新信息权重失败: {e}")
            return 0

    async def query_recent(self, hours: int = 24, limit: int = 100,
                           source: Optional[str] = None,
                           min_importance: int = 0) -> List[dict]:
        """查询最近 N 小时的新闻"""
        import time
        since = time.time() - hours * 3600

        sql = """
            SELECT source_id, source, source_name, title, content, url,
                   publish_time, fetch_time, category, channel, importance, importance_reason,
                   importance_band,
                   info_weight, info_weight_band, info_weight_reason,
                   related_stocks, tags, is_breaking, content_hash,
                   folded_sources, folded_count, is_multi
            FROM news
            WHERE publish_time > ? AND (importance >= ? OR importance_band = 'RED')
        """
        params = [since, min_importance]

        if source:
            sql += " AND source = ?"
            params.append(source)

        sql += " ORDER BY publish_time DESC LIMIT ?"
        params.append(limit)

        db = await self._db()
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute(sql, params) as cur:
                rows = await cur.fetchall()
                result = []
                for row in rows:
                    d = dict(row)
                    try:
                        d["related_stocks"] = json.loads(d.get("related_stocks") or "[]")
                    except (TypeError, ValueError):
                        d["related_stocks"] = []
                    try:
                        d["tags"] = json.loads(d.get("tags") or "[]")
                    except (TypeError, ValueError):
                        d["tags"] = []
                    try:
                        d["folded_sources"] = json.loads(d.get("folded_sources") or "[]")
                    except (TypeError, ValueError):
                        d["folded_sources"] = []
                    result.append(d)
                return result
        finally:
            db.row_factory = None

    def stats(self) -> dict:
        """统计信息（同步）"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cur = conn.execute("SELECT COUNT(*) FROM news")
                total = cur.fetchone()[0]
                cur = conn.execute(
                    "SELECT source, COUNT(*) FROM news GROUP BY source ORDER BY COUNT(*) DESC"
                )
                by_source = dict(cur.fetchall())
                return {"total": total, "by_source": by_source}
        except Exception:
            return {"total": 0, "by_source": {}}
