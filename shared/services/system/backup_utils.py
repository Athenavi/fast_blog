"""备份服务的通用工具：子进程、压缩、加密、元数据、摘要、云上传记录。

本文件是 :class:`BackupService` 的一个 mixin 片段 —— 方法通过 ``self`` 读写编排类上的
共享状态（``self.backup_dir`` / ``self.*_backup_dir`` / ``self.config``）。
"""
import asyncio
import gzip
import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime
from typing import Any
from shared.utils import backup_crypto


class BackupUtilsMixin:
    """备份服务的通用工具：子进程、压缩、加密、元数据、摘要、云上传记录。"""


        # 异步 subprocess 运行器
    async def _run_subprocess(self, cmd, env=None, timeout=300, check=False):
        """异步运行子进程，不阻塞事件循环"""
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        try:
            stdout_data, stderr_data = await asyncio.wait_for(
                process.communicate(), timeout=timeout
            )
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
            raise Exception(f"Subprocess timed out after {timeout}s: {' '.join(cmd)}")
        stderr_text = stderr_data.decode('utf-8', errors='replace')
        if process.returncode != 0:
            if check:
                raise Exception(stderr_text)
            raise Exception(stderr_text)
        return type('Result', (), {'returncode': process.returncode, 'stdout': stdout_data, 'stderr': stderr_data})()


    def _compress_file(self, file_path: str) -> str:
        """压缩文件"""
        compressed_path = file_path + '.gz'

        with open(file_path, 'rb') as f_in:
            with gzip.open(compressed_path, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)

        return compressed_path


    # ==================== 加密（备份内含整库数据，默认加密落盘） ====================
    def _encrypt_if_configured(self, file_path: str) -> str | None:
        """按配置就地加密备份文件；返回密文路径，未启用时返回 ``None``"""
        if not self.config.get('encrypt_backups', True):
            return None
        encrypted_path = file_path + '.enc'
        backup_crypto.encrypt_file(file_path, encrypted_path, backup_crypto.backup_key_material())
        os.remove(file_path)
        return encrypted_path


    @staticmethod
    def _is_encrypted(path: str) -> bool:
        """按魔数判断（比扩展名可靠：改名后仍可识别）"""
        return backup_crypto.is_encrypted(path)


    def _materialize(self, backup_path: str) -> tuple:
        """把可能被加密的备份解成明文临时文件；返回 ``(可读路径, 临时文件或 None)``

        ⚠️ 返回的临时文件是**明文**的整库 dump，调用方用完必须删除。
        """
        if not self._is_encrypted(backup_path):
            return backup_path, None
        fd, temp = tempfile.mkstemp(suffix='.plain')
        os.close(fd)
        try:
            backup_crypto.decrypt_file(backup_path, temp, backup_crypto.backup_key_material())
        except Exception:
            if os.path.exists(temp):
                os.remove(temp)
            raise
        return temp, temp


    def _format_size(self, size_bytes: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} PB"


    def _save_metadata(self, backup_path: str, metadata: dict[str, Any]):
        """保存备份元数据"""
        metadata_path = backup_path + '.meta.json'
        with open(metadata_path, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)


    def _load_metadata(self, backup_path: str) -> dict[str, Any] | None:
        """加载备份元数据"""
        metadata_path = backup_path + '.meta.json'
        if os.path.exists(metadata_path):
            with open(metadata_path, encoding='utf-8') as f:
                return json.load(f)
        return None


    @staticmethod
    def _sha256_file(file_path: str, chunk_size: int = 1024 * 1024) -> str:
        """文件 sha256（分块读，支持大备份文件）"""
        digest = hashlib.sha256()
        with open(file_path, 'rb') as handle:
            for chunk in iter(lambda: handle.read(chunk_size), b''):
                digest.update(chunk)
        return digest.hexdigest()


    def _decompress_to_temp(self, backup_path: str) -> tuple:
        """把 ``.gz`` 备份解压到临时文件；返回 ``(可读路径, 临时文件或 None)``

        备份文件是「``pg_dump`` 自定义格式 + gzip」（``*.sql.gz``）：``pg_restore`` /
        ``pg_restore --list`` **不能直接读 gz**（旧实现直接把 .gz 交给 pg_restore，
        恢复必然失败）。调用方用完要删掉临时文件。
        """
        working, plain_temp = self._materialize(backup_path)
        # 扩展名判断必须用**加密前**的名字（解密产物统一是 .plain 后缀）
        base = backup_path[:-4] if backup_path.endswith('.enc') else backup_path
        if not base.endswith('.gz'):
            return working, plain_temp

        temp = tempfile.NamedTemporaryFile(delete=False, suffix='.dump')
        temp.close()
        try:
            with gzip.open(working, 'rb') as src, open(temp.name, 'wb') as dst:
                shutil.copyfileobj(src, dst)
        except Exception:
            for leftover in (temp.name, plain_temp):
                if leftover and os.path.exists(leftover):
                    os.remove(leftover)
            raise
        if plain_temp and os.path.exists(plain_temp):
            # 已解压到 temp，明文中间产物立即清掉
            os.remove(plain_temp)
        return temp.name, temp.name


    # ==================== 云上传留痕 ====================
    def record_cloud_upload(self, backup_path: str, info: dict[str, Any]) -> bool:
        """把云上传结果写回备份元数据（列表里能看到"上传到哪"）；返回是否写入成功"""
        resolved = self.resolve_backup_path(backup_path)
        if not resolved:
            return False
        payload = {**info, 'uploaded_at': datetime.now().isoformat()}
        if os.path.isdir(resolved):
            metadata_path = os.path.join(resolved, 'metadata.json')
            if not os.path.exists(metadata_path):
                return False
            with open(metadata_path, encoding='utf-8') as handle:
                metadata = json.load(handle)
            metadata['cloud'] = payload
            with open(metadata_path, 'w', encoding='utf-8') as handle:
                json.dump(metadata, handle, ensure_ascii=False, indent=2)
            return True
        metadata = self._load_metadata(resolved)
        if not metadata:
            return False
        metadata['cloud'] = payload
        self._save_metadata(resolved, metadata)
        return True
