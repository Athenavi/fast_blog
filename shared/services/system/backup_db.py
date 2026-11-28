"""备份服务的数据库部分：pg_dump / pg_restore 与连接配置。

本文件是 :class:`BackupService` 的一个 mixin 片段 —— 方法通过 ``self`` 读写编排类上的
共享状态（``self.backup_dir`` / ``self.*_backup_dir`` / ``self.config``）。
"""
import os
from datetime import datetime
from typing import Any
from shared.logging import default_logger as logger


class DatabaseBackupMixin:
    """备份服务的数据库部分：pg_dump / pg_restore 与连接配置。"""

    def get_db_config(self) -> dict[str, str]:
        """获取数据库配置"""
        return {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': os.getenv('DB_PORT', '5432'),
            'user': os.getenv('DB_USER', 'postgres'),
            'password': os.getenv('DB_PASSWORD', ''),
            'database': os.getenv('DB_NAME', 'fast_blog'),
        }


    async def backup_database(self, backup_type: str = 'full') -> dict[str, Any]:
        """
        备份数据库

        Args:
            backup_type: 备份类型 ('full' 或 'incremental')

        Returns:
            备份结果信息
        """
        try:
            db_config = self.get_db_config()
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            backup_filename = f"db_backup_{timestamp}.sql"
            backup_path = os.path.join(self.database_backup_dir, backup_filename)

            logger.info(f"Starting database backup: {backup_filename}")

            # 使用pg_dump进行备份
            env = os.environ.copy()
            if db_config['password']:
                env['PGPASSWORD'] = db_config['password']

            cmd = [
                'pg_dump',
                '-h', db_config['host'],
                '-p', db_config['port'],
                '-U', db_config['user'],
                '-F', 'c',  # 自定义格式（支持增量备份）
                '-f', backup_path,
                db_config['database']
            ]

            result = await self._run_subprocess(cmd, env=env, timeout=300)

            if result.returncode != 0:
                raise Exception(f"pg_dump failed: {result.stderr}")

            # 压缩备份文件
            compressed_path = None
            if self.config['compress_backups']:
                compressed_path = self._compress_file(backup_path)
                # 删除未压缩的文件
                os.remove(backup_path)
                backup_path = compressed_path

            # 加密（默认开启）：备份内含整库数据，明文落盘或上云不符合企业要求
            encrypted = self._encrypt_if_configured(backup_path)
            if encrypted:
                backup_path = encrypted

            # 记录备份元数据（checksum 对**最终文件**计算，加密后依然有效）
            backup_size = os.path.getsize(backup_path)
            # 表指纹：增量 / 差异备份据此判断"哪些表变了"；拿不到时如实记下原因（不影响本次全量）
            fingerprints: dict[str, str] = {}
            fingerprint_error = None
            try:
                fingerprints = await self.table_fingerprints(db_config)
            except Exception as exc:  # noqa: BLE001 - 指纹只是增量的辅助信息
                fingerprint_error = str(exc)
                logger.warning(f"Table fingerprints unavailable: {exc}")
            metadata = {
                'type': 'database',
                'backup_type': backup_type,
                'filename': os.path.basename(backup_path),
                'path': backup_path,
                'size': backup_size,
                'size_human': self._format_size(backup_size),
                'created_at': datetime.now().isoformat(),
                'database': db_config['database'],
                'encrypted': bool(encrypted),
                'checksum': self._sha256_file(backup_path),
                'table_fingerprints': fingerprints,
                'table_fingerprint_error': fingerprint_error,
                'verify_status': 'unverified',
                'status': 'completed'
            }

            self._save_metadata(backup_path, metadata)

            logger.info(f"Database backup completed: {backup_path} ({self._format_size(backup_size)})")

            return {
                'success': True,
                'backup_path': backup_path,
                'metadata': metadata
            }

        except Exception as e:
            logger.error(f"Database backup failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }


    async def restore_database(self, backup_path: str) -> dict[str, Any]:
        """
        恢复数据库

        Args:
            backup_path: 备份文件路径

        Returns:
            恢复结果
        """
        try:
            resolved = self.resolve_backup_path(backup_path)
            if not resolved or not os.path.exists(resolved):
                return {
                    'success': False,
                    'error': f'Backup file not found（或不在备份目录内）: {backup_path}'
                }

            db_config = self.get_db_config()

            logger.info(f"Starting database restore from: {resolved}")

            env = os.environ.copy()
            if db_config['password']:
                env['PGPASSWORD'] = db_config['password']

            # 先删除现有数据库（注意：此操作不可回滚）
            drop_cmd = [
                'dropdb',
                '-h', db_config['host'],
                '-p', db_config['port'],
                '-U', db_config['user'],
                '--if-exists',
                db_config['database']
            ]

            await self._run_subprocess(drop_cmd, env=env, check=True)

            # 创建新数据库
            create_cmd = [
                'createdb',
                '-h', db_config['host'],
                '-p', db_config['port'],
                '-U', db_config['user'],
                db_config['database']
            ]

            await self._run_subprocess(create_cmd, env=env, check=True)

            # 恢复数据库：备份是「pg_dump 自定义格式 + gzip」，pg_restore 读不了 .gz，先解压到临时文件
            restore_source, temp_path = self._decompress_to_temp(resolved)
            try:
                restore_cmd = [
                    'pg_restore',
                    '-h', db_config['host'],
                    '-p', db_config['port'],
                    '-U', db_config['user'],
                    '-d', db_config['database'],
                    '--no-owner',
                    '--no-privileges',
                    restore_source
                ]

                result = await self._run_subprocess(restore_cmd, env=env, timeout=300)

                if result.returncode != 0:
                    raise Exception(f"pg_restore failed: {result.stderr}")
            finally:
                if temp_path and os.path.exists(temp_path):
                    os.remove(temp_path)

            logger.info("Database restore completed successfully")

            return {
                'success': True,
                'message': 'Database restored successfully'
            }

        except Exception as e:
            logger.error(f"Database restore failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }


    # ==================== 表指纹 / 变更检测（增量备份的基础） ====================
    async def _connect(self, db_config: dict[str, str]):
        """连库（asyncpg 可选依赖；调用方负责 close）"""
        import asyncpg

        return await asyncpg.connect(
            host=db_config['host'],
            port=int(db_config['port']),
            database=db_config['database'],
            user=db_config['user'],
            password=db_config['password'] or None,
        )


    async def _run_pg_restore_list(self, path: str) -> tuple:
        """``pg_restore --list`` 能否列出内容（数据库备份可用）"""
        temp_path = None
        try:
            source, temp_path = self._decompress_to_temp(path)
        except Exception as exc:
            return False, f'gzip 解压失败（文件损坏？）：{exc}'
        try:
            result = await self._run_subprocess(['pg_restore', '--list', source], timeout=120)
        except Exception as exc:
            return False, f'pg_restore 无法读取该备份：{exc}'
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
        entries = [line for line in result.stdout.decode('utf-8', errors='replace').splitlines() if line.strip()]
        return True, f'数据库备份可读，{len(entries)} 个条目'
