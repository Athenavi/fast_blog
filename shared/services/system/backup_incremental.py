"""备份服务的增量与差异部分：表级变更检测、恢复链。

本文件是 :class:`BackupService` 的一个 mixin 片段 —— 方法通过 ``self`` 读写编排类上的
共享状态（``self.backup_dir`` / ``self.*_backup_dir`` / ``self.config``）。
"""
import json
import os
from datetime import datetime
from typing import Any
from shared.logging import default_logger as logger


class IncrementalBackupMixin:
    """备份服务的增量与差异部分：表级变更检测、恢复链。"""


    async def table_fingerprints(
        self, db_config: dict[str, str] = None, tables: list[str] = None
    ) -> dict[str, str]:
        """算出每张表"最近被写过"的事务号上界（``MAX(xmin)``）

        增量 / 差异备份靠它判断"哪些表变了"：

        - 比 ``COUNT(*)`` 可靠：改一行内容（行数不变）也能测出来；
        - 比 ``pg_stat_user_tables`` 的计数器可靠：不依赖统计收集器、不受重启影响；
        - 代价是每表一次顺序扫描（自建站点规模完全可接受；超大表请用显式 ``tables`` 缩小范围）。
        """
        db_config = db_config or self.get_db_config()
        fingerprints: dict[str, str] = {}
        conn = await self._connect(db_config)
        try:
            # 表名无法参数化、只能拼进 SQL，因此**始终**先取 information_schema 的真实表名当白名单：
            # 显式传入的 tables 必须命中它，否则拒绝执行。
            # （此前是直接把请求参数拼进 FROM "{table}"，带 backup:create 权限即可注入表名。）
            rows = await conn.fetch(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_type = 'BASE TABLE'
                ORDER BY table_name
                """
            )
            known = {row['table_name'] for row in rows}
            if tables:
                unknown = [t for t in tables if t not in known]
                if unknown:
                    raise ValueError(
                        "未知表名（已拒绝执行）：" + ", ".join(sorted(unknown)[:10])
                    )
                selected = [t for t in tables if t in known]
            else:
                selected = sorted(known)
            for table in selected:
                value = await conn.fetchval(
                    f'SELECT COALESCE(MAX(xmin::text::bigint), 0) FROM "{table}"'
                )
                fingerprints[table] = str(value)
        finally:
            await conn.close()
        return fingerprints


    def _pick_base_backup(self, base_path: str = None) -> dict[str, Any] | None:
        """挑基准备份：优先入参，否则取最近一次带表指纹的数据库全量备份"""
        if base_path:
            resolved = self.resolve_backup_path(base_path)
            if not resolved:
                return None
            return self._load_metadata(resolved)
        for backup in self.list_backups(backup_type='database'):
            if backup.get('table_fingerprints'):
                return backup
        return None


    # ==================== 增量 / 差异备份 ====================
    async def create_incremental_backup(
        self,
        base_path: str = None,
        tables: list[str] = None,
        differential: bool = False,
    ) -> dict[str, Any]:
        """创建增量 / 差异备份（**自基准以来发生变化的表的完整数据快照**）

        - **增量**（``differential=False``）：以给定的（默认最近）基准为准，只导出变化表的数据；
        - **差异**（``differential=True``）：同样相对基准，但基准固定为最近一次数据库全量备份，
          便于把多个差异备份并行挂在同一个全量上。

        数据用 ``pg_dump -F c --data-only --table=...`` 导出（结构与基准一致，不需要重复导 DDL）。
        恢复要用 :meth:`restore_backup_chain`：先恢复基准全量，再按顺序覆盖这些表。
        """
        db_config = self.get_db_config()
        base = self._pick_base_backup(base_path)
        if not base:
            return {
                'success': False,
                'error': '没有可用的基准备份：请先做一次数据库全量备份（增量/差异备份相对它计算变化）',
            }
        base_fingerprints = base.get('table_fingerprints') or {}
        if not base_fingerprints:
            return {
                'success': False,
                'error': (
                    f"基准备份 {base.get('filename')} 没有记录表指纹，无法做变化检测；"
                    "请重新做一次数据库全量备份后再建增量"
                ),
            }

        current = await self.table_fingerprints(db_config, tables)
        changed = sorted(
            table
            for table, value in current.items()
            if base_fingerprints.get(table) != value
        )
        if not changed:
            return {
                'success': True,
                'skipped': True,
                'message': '没有检测到数据变化，跳过增量备份',
                'changed_tables': [],
            }

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        kind = 'differential' if differential else 'incremental'
        filename = f"{kind}_{timestamp}.dump"
        backup_path = os.path.join(self.incremental_backup_dir, filename)

        env = os.environ.copy()
        if db_config['password']:
            env['PGPASSWORD'] = db_config['password']
        cmd = [
            'pg_dump',
            '-h', db_config['host'],
            '-p', db_config['port'],
            '-U', db_config['user'],
            '-F', 'c',
            '--data-only',
            '-f', backup_path,
            *[f'--table={table}' for table in changed],
            db_config['database'],
        ]
        try:
            await self._run_subprocess(cmd, env=env, timeout=600)
        except Exception as exc:
            logger.error(f"{kind} backup failed: {exc}")
            return {'success': False, 'error': str(exc)}

        size = os.path.getsize(backup_path)
        metadata = {
            'type': kind,
            'backup_type': kind,
            'filename': filename,
            'path': backup_path,
            'size': size,
            'size_human': self._format_size(size),
            'created_at': datetime.now().isoformat(),
            'database': db_config['database'],
            'base_backup': base.get('filename'),
            'base_path': base.get('path'),
            'tables': changed,
            'table_fingerprints': {table: current[table] for table in changed},
            'base_fingerprints': {
                table: base_fingerprints.get(table) for table in changed
            },
            'checksum': self._sha256_file(backup_path),
            'verify_status': 'unverified',
            'status': 'completed',
        }
        self._save_metadata(backup_path, metadata)
        logger.info(f"{kind} backup completed: {backup_path} ({len(changed)} tables)")

        return {
            'success': True,
            'backup_path': backup_path,
            'changed_tables': changed,
            'metadata': metadata,
        }


    def build_restore_chain(self, backup_path: str) -> list[dict[str, Any]]:
        """由某个增量 / 差异备份回溯出完整恢复链（基准 → ... → 目标），按时间升序"""
        resolved = self.resolve_backup_path(backup_path)
        if not resolved:
            return []
        target = self._load_metadata(resolved)
        if not target:
            return []

        chain: list[dict[str, Any]] = []
        cursor = target
        seen = set()
        while cursor:
            filename = cursor.get('filename') or cursor.get('path')
            if not filename or filename in seen:
                break
            seen.add(filename)
            chain.append(cursor)
            base_path = cursor.get('base_path') or cursor.get('base_backup')
            cursor = self._load_metadata(base_path) if base_path else None
        chain.reverse()
        return chain


    async def restore_backup_chain(
        self, backup_path: str, *, truncate: bool = True
    ) -> dict[str, Any]:
        """按恢复链还原：基准全量 → 依次覆盖每个增量 / 差异备份里的表

        ``truncate=True``（默认）会先清空增量覆盖的表（``TRUNCATE ... CASCADE``）再灌数据 ——
        不清空直接 ``pg_restore --data-only`` 会变成"追加"，产生重复行。
        """
        chain = self.build_restore_chain(backup_path)
        if not chain:
            return {'success': False, 'error': f'无法解析恢复链：{backup_path}'}

        applied: list[str] = []
        for index, entry in enumerate(chain):
            if index == 0:
                result = await self.restore_database(entry.get('path') or entry.get('backup_dir'))
            else:
                result = await self._apply_incremental(entry, truncate=truncate)
            if not result.get('success'):
                return {
                    'success': False,
                    'error': f"恢复链在第 {index + 1} 步失败（{entry.get('filename')}）：{result.get('error')}",
                    'applied': applied,
                }
            applied.append(entry.get('filename') or '')

        return {
            'success': True,
            'message': f'已按链恢复 {len(applied)} 个备份',
            'chain': applied,
        }


    async def _apply_incremental(self, entry: dict[str, Any], *, truncate: bool) -> dict[str, Any]:
        """把单个增量 / 差异备份应用到已恢复的基准库上"""
        path = entry.get('path')
        tables = list(entry.get('tables') or [])
        if not path or not os.path.exists(path):
            return {'success': False, 'error': f"增量备份文件不存在：{path}"}
        if not tables:
            return {'success': False, 'error': f"增量备份 {entry.get('filename')} 未记录表清单"}

        db_config = self.get_db_config()
        env = os.environ.copy()
        if db_config['password']:
            env['PGPASSWORD'] = db_config['password']

        try:
            if truncate:
                conn = await self._connect(db_config)
                try:
                    quoted = ', '.join(f'"{table}"' for table in tables)
                    await conn.execute(f'TRUNCATE TABLE {quoted} CASCADE')
                finally:
                    await conn.close()

            cmd = [
                'pg_restore',
                '-h', db_config['host'],
                '-p', db_config['port'],
                '-U', db_config['user'],
                '-d', db_config['database'],
                '--no-owner',
                '--no-privileges',
                '--data-only',
                *[f'--table={table}' for table in tables],
                path,
            ]
            await self._run_subprocess(cmd, env=env, timeout=600)
        except Exception as exc:
            logger.error(f"Apply {entry.get('type')} backup failed: {exc}")
            return {'success': False, 'error': str(exc)}
        return {'success': True, 'tables': tables}


    def _load_full_metadata(self, directory: str) -> dict[str, Any] | None:
        metadata_path = os.path.join(directory, 'metadata.json')
        if not os.path.exists(metadata_path):
            return None
        with open(metadata_path, encoding='utf-8') as f:
            return json.load(f)
