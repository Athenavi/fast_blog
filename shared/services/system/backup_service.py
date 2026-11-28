"""数据备份服务：编排层。

本模块是**备份能力的唯一权威实现**（`ops/backup` API 与 MCP 工具都用它）。
实现按职责拆到同包的 mixin 里（``backup_utils`` / ``backup_db`` / ``backup_files`` /
``backup_incremental`` / ``backup_manage``），:class:`BackupService` 由它们组合而成 ——
实例状态（``backup_dir`` / ``config``）在 ``__init__`` 里初始化，各 mixin 通过 ``self`` 共享。
"""


import json
import os
import shutil
from datetime import datetime
from typing import Any
from shared.logging import default_logger as logger


from .backup_utils import BackupUtilsMixin
from .backup_db import DatabaseBackupMixin
from .backup_files import FileBackupMixin
from .backup_incremental import IncrementalBackupMixin
from .backup_manage import BackupManageMixin


class BackupService(
    BackupUtilsMixin,
    DatabaseBackupMixin,
    FileBackupMixin,
    IncrementalBackupMixin,
    BackupManageMixin,
):
    """数据备份服务


        功能:
        1. 数据库备份（PostgreSQL）
        2. 文件备份（媒体文件、上传文件）
        3. 增量备份
        4. 自动备份调度
        5. 备份恢复
        6. 异地备份支持
    """


    def __init__(self, backup_dir: str = None):
        """
        初始化备份服务

        Args:
            backup_dir: 备份目录路径
        """
        self.backup_dir = backup_dir or os.getenv('BACKUP_DIR', './backups')
        self.database_backup_dir = os.path.join(self.backup_dir, 'database')
        self.files_backup_dir = os.path.join(self.backup_dir, 'files')
        self.full_backup_dir = os.path.join(self.backup_dir, 'full')
        #: 增量 / 差异备份（表级数据快照，恢复时要挂在基准备份后面）
        self.incremental_backup_dir = os.path.join(self.backup_dir, 'incremental')

        # 确保目录存在
        os.makedirs(self.database_backup_dir, exist_ok=True)
        os.makedirs(self.files_backup_dir, exist_ok=True)
        os.makedirs(self.full_backup_dir, exist_ok=True)
        os.makedirs(self.incremental_backup_dir, exist_ok=True)

        # 默认配置
        self.config = {
            'retention_days': 30,
            'auto_backup_enabled': True,
            'auto_backup_schedule': 'daily',
            'compress_backups': True,
            #: 备份内含整库数据（用户表 / 密文凭据 / 私信 / 订单），默认加密落盘。
            #: 密钥由 SECRET_KEY 派生 —— 轮换 SECRET_KEY 前请先归档旧备份。
            'encrypt_backups': True,
            'backup_database': True,
            'backup_files': True,
        }


    async def full_backup(self) -> dict[str, Any]:
        """
        完整备份（数据库 + 文件）

        Returns:
            备份结果信息
        """
        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            backup_dir = os.path.join(self.full_backup_dir, f"full_backup_{timestamp}")
            os.makedirs(backup_dir, exist_ok=True)

            logger.info(f"Starting full backup: {backup_dir}")

            # 备份数据库
            db_result = await self.backup_database()
            if db_result['success']:
                # 复制数据库备份到完整备份目录
                db_backup_path = db_result['backup_path']
                db_backup_name = os.path.basename(db_backup_path)
                shutil.copy2(db_backup_path, os.path.join(backup_dir, db_backup_name))

            # 备份文件
            files_result = await self.backup_files()
            if files_result['success'] and files_result['backup_path']:
                # 复制文件备份到完整备份目录
                files_backup_path = files_result['backup_path']
                files_backup_name = os.path.basename(files_backup_path)
                shutil.copy2(files_backup_path, os.path.join(backup_dir, files_backup_name))

            # 创建完整备份元数据
            metadata = {
                'type': 'full',
                'backup_dir': backup_dir,
                'created_at': datetime.now().isoformat(),
                'database_backup': db_result.get('metadata'),
                'files_backup': files_result.get('metadata'),
                'status': 'completed'
            }

            metadata_path = os.path.join(backup_dir, 'metadata.json')
            with open(metadata_path, 'w', encoding='utf-8') as f:
                json.dump(metadata, f, ensure_ascii=False, indent=2)

            logger.info(f"Full backup completed: {backup_dir}")

            return {
                'success': True,
                'backup_dir': backup_dir,
                'metadata': metadata
            }

        except Exception as e:
            logger.error(f"Full backup failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }


    async def backup_full(self) -> dict[str, Any]:
        """
        完整备份（数据库 + 文件）的别名方法

        Returns:
            备份结果信息
        """
        return await self.full_backup()


backup_service = BackupService()
