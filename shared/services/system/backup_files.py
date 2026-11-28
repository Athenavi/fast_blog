"""备份服务的文件部分：tar 归档与解包。

本文件是 :class:`BackupService` 的一个 mixin 片段 —— 方法通过 ``self`` 读写编排类上的
共享状态（``self.backup_dir`` / ``self.*_backup_dir`` / ``self.config``）。
"""
import os
from datetime import datetime
from typing import Any
from shared.logging import default_logger as logger


class FileBackupMixin:
    """备份服务的文件部分：tar 归档与解包。"""


    async def backup_files(self) -> dict[str, Any]:
        """
        备份文件（媒体文件、上传文件等）

        Returns:
            备份结果信息
        """
        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            backup_filename = f"files_backup_{timestamp}.tar.gz"
            backup_path = os.path.join(self.files_backup_dir, backup_filename)

            logger.info(f"Starting files backup: {backup_filename}")

            # 需要备份的目录
            directories_to_backup = [
                './media',
                './upload_chunks',
                './static',
                './themes',
                './plugins',
            ]

            # 使用tar命令打包
            files_to_backup = []
            for dir_path in directories_to_backup:
                if os.path.exists(dir_path):
                    files_to_backup.append(dir_path)

            if not files_to_backup:
                return {
                    'success': True,
                    'message': 'No files to backup',
                    'backup_path': None
                }

            cmd = ['tar', '-czf', backup_path] + files_to_backup

            result = await self._run_subprocess(cmd, timeout=600)

            if result.returncode != 0:
                raise Exception(f"tar failed: {result.stderr}")

            # 加密（默认开启），与数据库备份同一口径
            encrypted = self._encrypt_if_configured(backup_path)
            if encrypted:
                backup_path = encrypted

            # 记录备份元数据
            backup_size = os.path.getsize(backup_path)
            metadata = {
                'type': 'files',
                'filename': os.path.basename(backup_path),
                'path': backup_path,
                'size': backup_size,
                'size_human': self._format_size(backup_size),
                'created_at': datetime.now().isoformat(),
                'directories': files_to_backup,
                'encrypted': bool(encrypted),
                'checksum': self._sha256_file(backup_path),
                'verify_status': 'unverified',
                'status': 'completed'
            }

            self._save_metadata(backup_path, metadata)

            logger.info(f"Files backup completed: {backup_path} ({self._format_size(backup_size)})")

            return {
                'success': True,
                'backup_path': backup_path,
                'metadata': metadata
            }

        except Exception as e:
            logger.error(f"Files backup failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }


    async def restore_files(self, backup_path: str) -> dict[str, Any]:
        """
        恢复文件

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

            logger.info(f"Starting files restore from: {resolved}")

            # 解压并恢复到**项目根**：打包时用的是 cwd 下的相对路径（./media、./static、./themes…），
            # 解到别的目录会"恢复成功但文件落在错误位置"（旧实现解到 shared/services/system/）。
            restore_base = os.getcwd()
            # 加密备份先解成明文临时文件（tar 读不了密文）
            source, temp_path = self._materialize(resolved)
            try:
                cmd = ['tar', '-xzf', source, '-C', restore_base]
                result = await self._run_subprocess(cmd, timeout=600)
                if result.returncode != 0:
                    raise Exception(f"tar restore failed: {result.stderr}")
            finally:
                if temp_path and os.path.exists(temp_path):
                    os.remove(temp_path)

            logger.info("Files restore completed successfully")

            return {
                'success': True,
                'message': 'Files restored successfully'
            }

        except Exception as e:
            logger.error(f"Files restore failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }


    async def _run_tar_list(self, path: str) -> tuple:
        """``tar -tzf`` 能否列出内容（归档可读；加密备份先解密）"""
        try:
            source, temp_path = self._materialize(path)
        except Exception as exc:
            return False, f'备份解密失败（SECRET_KEY 变更或文件损坏？）：{exc}'
        try:
            result = await self._run_subprocess(['tar', '-tzf', source], timeout=120)
        except Exception as exc:
            return False, f'tar 无法读取该归档：{exc}'
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
        entries = result.stdout.decode('utf-8', errors='replace').strip().splitlines()
        return True, f'归档可读，{len(entries)} 个条目'
