"""备份服务的管理部分：列举、删除、清理、调度、统计、路径解析、校验。

本文件是 :class:`BackupService` 的一个 mixin 片段 —— 方法通过 ``self`` 读写编排类上的
共享状态（``self.backup_dir`` / ``self.*_backup_dir`` / ``self.config``）。
"""
import json
import os
import shutil
from datetime import datetime, timedelta
from typing import Any
from shared.logging import default_logger as logger


class BackupManageMixin:
    """备份服务的管理部分：列举、删除、清理、调度、统计、路径解析、校验。"""


    def list_backups(self, backup_type: str = None, limit: int = None) -> list[dict[str, Any]]:
        """
        列出所有备份

        Args:
            backup_type: 备份类型过滤 ('database', 'files', 'full')
            limit: 返回数量限制

        Returns:
            备份列表
        """
        backups = []

        # 扫描数据库备份
        if not backup_type or backup_type == 'database':
            for filename in os.listdir(self.database_backup_dir):
                if filename.endswith(('.sql', '.gz', '.enc')):
                    filepath = os.path.join(self.database_backup_dir, filename)
                    metadata = self._load_metadata(filepath)
                    if metadata:
                        backups.append(metadata)

        # 扫描文件备份
        if not backup_type or backup_type == 'files':
            for filename in os.listdir(self.files_backup_dir):
                if filename.endswith(('.tar.gz', '.enc')):
                    filepath = os.path.join(self.files_backup_dir, filename)
                    metadata = self._load_metadata(filepath)
                    if metadata:
                        backups.append(metadata)

        # 扫描完整备份
        if not backup_type or backup_type == 'full':
            for dirname in os.listdir(self.full_backup_dir):
                dirpath = os.path.join(self.full_backup_dir, dirname)
                if os.path.isdir(dirpath):
                    metadata_path = os.path.join(dirpath, 'metadata.json')
                    if os.path.exists(metadata_path):
                        with open(metadata_path, encoding='utf-8') as f:
                            metadata = json.load(f)
                            backups.append(metadata)

        # 扫描增量 / 差异备份（同一个目录，靠 metadata.type 区分）
        if not backup_type or backup_type in ('incremental', 'differential'):
            for filename in os.listdir(self.incremental_backup_dir):
                if not filename.endswith(('.dump', '.enc')):
                    continue
                filepath = os.path.join(self.incremental_backup_dir, filename)
                metadata = self._load_metadata(filepath)
                if metadata and (not backup_type or metadata.get('type') == backup_type):
                    backups.append(metadata)

        # 按创建时间排序
        backups.sort(key=lambda x: x.get('created_at', ''), reverse=True)

        # 应用限制
        if limit and limit > 0:
            backups = backups[:limit]

        return backups


    def delete_backup(self, backup_path: str) -> bool:
        """
        删除备份

        Args:
            backup_path: 备份文件或目录路径

        Returns:
            是否删除成功
        """
        try:
            if os.path.isfile(backup_path):
                os.remove(backup_path)
            elif os.path.isdir(backup_path):
                shutil.rmtree(backup_path)

            logger.info(f"Backup deleted: {backup_path}")
            return True

        except Exception as e:
            logger.error(f"Failed to delete backup: {e}")
            return False


    async def cleanup_old_backups(self, days: int = None) -> dict[str, Any]:
        """
        清理旧备份

        Args:
            days: 保留天数

        Returns:
            清理结果统计
        """
        retention_days = days or self.config['retention_days']
        cutoff_date = datetime.now() - timedelta(days=retention_days)

        backups = self.list_backups()

        deleted_count = 0
        freed_space = 0
        deleted_backups = []

        for backup in backups:
            created_at_str = backup.get('created_at', '')
            if not created_at_str:
                continue

            try:
                created_at = datetime.fromisoformat(created_at_str)
                if created_at < cutoff_date:
                    backup_path = backup.get('path') or backup.get('backup_dir')
                    if backup_path and os.path.exists(backup_path):
                        # 获取文件大小
                        if os.path.isfile(backup_path):
                            file_size = os.path.getsize(backup_path)
                        else:
                            # 目录大小
                            file_size = sum(
                                os.path.getsize(os.path.join(dirpath, filename))
                                for dirpath, dirnames, filenames in os.walk(backup_path)
                                for filename in filenames
                            )

                        if self.delete_backup(backup_path):
                            deleted_count += 1
                            freed_space += file_size
                            deleted_backups.append({
                                'filename': backup.get('filename', ''),
                                'size': file_size,
                                'size_human': self._format_size(file_size),
                                'created_at': created_at_str
                            })
            except Exception as e:
                logger.error(f"Failed to process backup for cleanup: {e}")

        logger.info(
            f"Cleaned up {deleted_count} old backups (older than {retention_days} days), freed {self._format_size(freed_space)}")

        return {
            'deleted_count': deleted_count,
            'freed_space': freed_space,
            'freed_space_human': self._format_size(freed_space),
            'deleted_backups': deleted_backups
        }


    def get_backup_schedule(self) -> dict[str, Any]:
        """获取备份计划配置"""
        return {
            'auto_backup_enabled': self.config['auto_backup_enabled'],
            'auto_backup_schedule': self.config['auto_backup_schedule'],
            'retention_days': self.config['retention_days'],
            'compress_backups': self.config['compress_backups'],
            'backup_database': self.config['backup_database'],
            'backup_files': self.config['backup_files'],
        }


    def update_backup_schedule(self, config: dict[str, Any]):
        """更新备份计划配置"""
        if 'auto_backup_enabled' in config:
            self.config['auto_backup_enabled'] = config['auto_backup_enabled']
        if 'auto_backup_schedule' in config:
            self.config['auto_backup_schedule'] = config['auto_backup_schedule']
        if 'retention_days' in config:
            self.config['retention_days'] = config['retention_days']
        if 'compress_backups' in config:
            self.config['compress_backups'] = config['compress_backups']
        if 'backup_database' in config:
            self.config['backup_database'] = config['backup_database']
        if 'backup_files' in config:
            self.config['backup_files'] = config['backup_files']

        logger.info(f"Backup schedule updated: {self.config}")


    def get_backup_stats(self) -> dict[str, Any]:
        """获取备份统计信息"""
        backups = self.list_backups()

        total_size = 0
        latest_backup = None
        type_stats = {
            'database': {'count': 0, 'size': 0},
            'files': {'count': 0, 'size': 0},
            'full': {'count': 0, 'size': 0},
            'incremental': {'count': 0, 'size': 0},
            'differential': {'count': 0, 'size': 0},
        }

        for backup in backups:
            size = backup.get('size', 0)
            total_size += size
            backup_type = backup.get('type', 'unknown')

            if backup_type in type_stats:
                type_stats[backup_type]['count'] += 1
                type_stats[backup_type]['size'] += size

            if not latest_backup or backup.get('created_at', '') > latest_backup.get('created_at', ''):
                latest_backup = backup

        return {
            'total_backups': len(backups),
            'total_size': total_size,
            'total_size_human': self._format_size(total_size),
            'latest_backup': latest_backup,
            'by_type': type_stats,
        }


    # ==================== 路径 / 校验和（公共基础设施） ====================
    def resolve_backup_path(self, backup_path: str) -> str | None:
        """把入参解析成**备份目录内**的真实路径；越界返回 ``None``

        API 收的 ``backup_path`` 来自列表回显，有三种形态：绝对路径、``./backups/...``
        相对路径、以及**纯文件名**（前端 restore 传的是 ``row.filename``）。
        不做限制就等于"可对任意路径做恢复 / 删除 / 读取"，所以这里统一收口到 ``BACKUP_DIR``。
        """
        if not backup_path:
            return None
        root = os.path.realpath(self.backup_dir)

        candidates = [
            backup_path if os.path.isabs(backup_path) else os.path.join(os.getcwd(), backup_path),
            os.path.join(root, backup_path),
        ]
        for item in candidates:
            resolved = os.path.realpath(item)
            if os.path.exists(resolved) and (
                resolved == root or resolved.startswith(root + os.sep)
            ):
                return resolved

        # 纯文件名：在备份根下按名字找（database/files/incremental 及 full_backup_* 子目录）
        if os.sep not in backup_path and '/' not in backup_path:
            name = os.path.basename(backup_path)
            for dirpath, dirnames, filenames in os.walk(root):
                if name in filenames or name in dirnames:
                    return os.path.join(dirpath, name)
        return None


    # ==================== 备份校验 ====================
    async def verify_backup(self, backup_path: str) -> dict[str, Any]:
        """校验备份的完整性（**真读文件**，不是只看元数据）

        检查项随类型不同：

        - 通用：文件存在、元数据可解析、sha256 与创建时记录一致；
        - 数据库（``*.sql.gz`` / ``*.dump``）：gzip 可解 + ``pg_restore --list`` 能列出内容；
        - 文件（``*.tar.gz``）：``tar -tzf`` 能列出内容；
        - 全量（目录）：``metadata.json`` 可读 + 目录内文件非空。
        """
        checks: list[dict[str, Any]] = []

        def record(name: str, passed: bool, detail: str) -> None:
            checks.append({'name': name, 'passed': bool(passed), 'detail': detail})

        resolved = self.resolve_backup_path(backup_path)
        if not resolved:
            # 区分"越界"与"目录内但文件不存在"：前者是安全问题，后者是常规缺失
            raw = os.path.realpath(
                backup_path if os.path.isabs(backup_path) else os.path.join(os.getcwd(), backup_path)
            )
            root = os.path.realpath(self.backup_dir)
            inside = raw == root or raw.startswith(root + os.sep)
            return {
                'valid': False,
                'path': backup_path,
                'checks': [
                    {
                        'name': 'exists' if inside else 'path_within_backup_dir',
                        'passed': False,
                        'detail': f'备份不存在：{backup_path}' if inside else '路径不在备份目录内，已拒绝',
                    }
                ],
            }

        if not os.path.exists(resolved):
            record('exists', False, f'备份不存在：{resolved}')
            return {'valid': False, 'path': resolved, 'checks': checks}
        record('exists', True, resolved)

        metadata = (
            self._load_metadata(resolved)
            or (self._load_full_metadata(resolved) if os.path.isdir(resolved) else None)
        )
        record('metadata', metadata is not None, '元数据可解析' if metadata else '缺少 / 无法解析元数据')

        result: dict[str, Any] = {
            'path': resolved,
            'kind': metadata.get('type') if metadata else None,
            'size': None,
            'size_human': None,
            'checksum': None,
            'checks': checks,
            'metadata': metadata,
        }

        if os.path.isdir(resolved):
            files = [name for name in os.listdir(resolved) if not name.startswith('.')]
            record('content', bool(files), f'目录内 {len(files)} 个文件')
            total = sum(
                os.path.getsize(os.path.join(resolved, name))
                for name in files
                if os.path.isfile(os.path.join(resolved, name))
            )
            result['size'] = total
            result['size_human'] = self._format_size(total)
            result['valid'] = all(item['passed'] for item in checks)
            return result

        size = os.path.getsize(resolved)
        result['size'] = size
        result['size_human'] = self._format_size(size)

        expected = (metadata or {}).get('checksum')
        if expected:
            actual = self._sha256_file(resolved)
            matched = actual == expected
            result['checksum'] = {'expected': expected, 'actual': actual, 'matched': matched}
            record('checksum', matched, 'sha256 与创建时一致' if matched else 'sha256 与创建时不符（文件被改动或损坏）')
        else:
            record('checksum', True, '该备份创建时未记录 sha256（跳过比对）')

        # 分类要用**加密前**的名字：加密备份是 *.tar.gz.enc / *.sql.gz.enc，
        # 直接对原文件名 endswith('.gz') 会漏判，导致加密备份"跳过内容校验"。
        verify_target = resolved[:-4] if resolved.endswith('.enc') else resolved
        if verify_target.endswith('.tar.gz'):
            ok, detail = await self._run_tar_list(resolved)
            record('archive', ok, detail)
        elif verify_target.endswith(('.gz', '.dump')):
            ok, detail = await self._run_pg_restore_list(resolved)
            record('pg_restore_list', ok, detail)

        result['valid'] = all(item['passed'] for item in checks)
        return result
