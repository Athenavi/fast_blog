"""分片上传：初始化、断点续传、分片落盘、合并校验、清理与取消。"""

import asyncio
import hashlib
import os
import shutil
import uuid
from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from shared.models import FileHash, UploadChunk, UploadTask
from src.utils.database.unified_manager import get_db_session as get_async_db
from src.unified_logger import default_logger as logger
from shared.config.settings import app_config
from ._common import (_UPLOAD_CHUNK_ROOT)
from .file_processor import (FileProcessor)




class ChunkedUploadProcessor:
    """分块上传处理器"""

    def __init__(self, user_id: int, chunk_size: int = 5 * 1024 * 1024):
        self.user_id = user_id
        self.chunk_size = chunk_size
        self.temp_dir = str(_UPLOAD_CHUNK_ROOT)
        os.makedirs(self.temp_dir, exist_ok=True)

    async def init_upload(self, filename: str, total_size: int, total_chunks: int,
                          file_hash: str | None = None, existing_upload_id: str | None = None,
                          db: AsyncSession = Depends(get_async_db)) -> dict:
        """初始化上传任务，支持断点续传"""
        try:
            # 服务端验证总文件大小
            max_size = getattr(app_config, 'UPLOAD_LIMIT', 50 * 1024 * 1024)
            if total_size > max_size:
                return {'success': False, 'error': f"文件大小超过限制 ({max_size / 1024 / 1024:.0f}MB)"}

            # 断点续传检查
            if existing_upload_id:
                resume_result = await self._check_resume_upload(
                    existing_upload_id, filename, total_size, total_chunks, db
                )
                if resume_result:
                    return resume_result

            # 文件已存在检查
            if file_hash:
                exist_result = await self._check_file_exists(file_hash, filename, total_size, db)
                if exist_result:
                    return exist_result

            # 检查现有任务
            resume_task = await self._find_resumable_task(filename, db)
            if resume_task:
                return resume_task

            # 创建新任务
            upload_id = str(uuid.uuid4())
            task = UploadTask(
                id=upload_id,
                user_id=self.user_id,
                filename=filename,
                total_size=total_size,
                total_chunks=total_chunks,
                uploaded_chunks=0,
                file_hash=file_hash,
                status='initialized'
            )
            db.add(task)
            await db.commit()

            return {
                'success': True,
                'upload_id': upload_id,
                'file_exists': False,
                'resume_upload': False
            }
        except Exception as e:
            await db.rollback()
            return {'success': False, 'error': str(e)}

    async def _check_resume_upload(self, upload_id: str, filename: str,
                                   total_size: int, total_chunks: int,
                                   db: AsyncSession) -> dict | None:
        """检查是否可以断点续传"""
        stmt = select(UploadTask).where(
            UploadTask.id == upload_id,
            UploadTask.user_id == self.user_id,
            UploadTask.filename == filename,
            UploadTask.total_size == total_size,
            UploadTask.total_chunks == total_chunks
        )
        result = await db.execute(stmt)
        existing_task = result.scalar_one_or_none()

        if existing_task:
            # 获取已上传分块
            chunk_stmt = select(UploadChunk.chunk_index).where(
                UploadChunk.upload_id == upload_id
            )
            chunk_result = await db.execute(chunk_stmt)
            uploaded_indices = [chunk[0] for chunk in chunk_result.all()]

            return {
                'success': True,
                'upload_id': upload_id,
                'file_exists': False,
                'resume_upload': True,
                'uploaded_chunks': uploaded_indices,
                'uploaded_count': len(uploaded_indices),
                'total_chunks': total_chunks
            }
        return None

    async def _check_file_exists(self, file_hash: str, filename: str,
                                 file_size: int,
                                 db: AsyncSession) -> dict | None:
        """检查文件是否已存在"""
        stmt = select(FileHash).where(
            FileHash.hash == file_hash,
            FileHash.file_size == file_size  # also match size
        )
        result = await db.execute(stmt)
        existing_file = result.scalar_one_or_none()

        if existing_file:
            # 创建媒体记录
            processor = FileProcessor(self.user_id)
            media_record = await processor.create_media_record(
                db, file_hash, filename, check_existing=True
            )
            existing_file.reference_count += 1
            await db.commit()

            return {
                'success': True,
                'upload_id': str(uuid.uuid4()),
                'file_exists': True,
                'file_hash': file_hash,
                'media_id': media_record.id,
                'instant': True
            }
        return None

    async def _find_resumable_task(self, filename: str,
                                   db: AsyncSession) -> dict | None:
        """查找可恢复的上传任务"""
        stmt = select(UploadTask).where(
            UploadTask.user_id == self.user_id,
            UploadTask.filename == filename,
            UploadTask.status.in_(['initialized', 'uploading'])
        )
        result = await db.execute(stmt)
        existing_task = result.scalar_one_or_none()

        if existing_task:
            # 获取已上传分块
            chunk_stmt = select(UploadChunk.chunk_index).where(
                UploadChunk.upload_id == existing_task.id
            )
            chunk_result = await db.execute(chunk_stmt)
            uploaded_indices = [chunk[0] for chunk in chunk_result.all()]

            existing_task.status = 'uploading'
            await db.commit()

            return {
                'success': True,
                'upload_id': existing_task.id,
                'file_exists': False,
                'resume_upload': True,
                'uploaded_chunks': uploaded_indices,
                'uploaded_count': len(uploaded_indices),
                'total_chunks': existing_task.total_chunks
            }
        return None

    async def upload_chunk(self, upload_id: str, chunk_index: int,
                           chunk_data: bytes, chunk_hash: str,
                           db: AsyncSession = Depends(get_async_db)) -> dict:
        """上传单个分块"""
        try:
            # 验证任务存在
            task = await self._get_upload_task(upload_id, db)
            if not task:
                return {'success': False, 'error': '上传任务不存在'}

            # 检查分块是否已上传
            if await self._chunk_exists(upload_id, chunk_index, chunk_hash, db):
                return {'success': True, 'message': '分块已存在'}

            # 二次检查：防止并发竞态条件（两个请求同时通过上面的检查）
            from sqlalchemy import select as sa_select
            existing = await db.execute(
                sa_select(UploadChunk).where(
                    UploadChunk.upload_id == upload_id,
                    UploadChunk.chunk_index == chunk_index
                )
            )
            if existing.scalar_one_or_none():
                return {'success': True, 'chunk_index': chunk_index}

            # 保存分块文件
            chunk_path = await self._save_chunk_file(upload_id, chunk_index, chunk_data)

            # 记录分块信息
            chunk_record = UploadChunk(
                upload_id=upload_id,
                chunk_index=chunk_index,
                chunk_hash=chunk_hash,
                chunk_size=len(chunk_data),
                chunk_path=chunk_path
            )
            db.add(chunk_record)

            # 更新任务进度
            task.uploaded_chunks += 1
            task.status = 'uploading'
            await db.commit()

            return {'success': True, 'message': '分块上传成功'}

        except Exception as e:
            await db.rollback()

            logger.error(f"分块上传失败: {str(e)}")
            return {'success': False, 'error': str(e)}

    async def _get_upload_task(self, upload_id: str,
                               db: AsyncSession) -> UploadTask | None:
        """获取上传任务"""
        stmt = select(UploadTask).where(
            UploadTask.id == upload_id,
            UploadTask.user_id == self.user_id
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def _chunk_exists(self, upload_id: str, chunk_index: int,
                            chunk_hash: str, db: AsyncSession) -> bool:
        """检查分块是否已存在"""
        stmt = select(UploadChunk).where(
            UploadChunk.upload_id == upload_id,
            UploadChunk.chunk_index == chunk_index
        )
        result = await db.execute(stmt)
        existing = result.scalar_one_or_none()

        return existing is not None and existing.chunk_hash == chunk_hash

    async def _save_chunk_file(self, upload_id: str, chunk_index: int,
                               chunk_data: bytes) -> str:
        """保存分块文件到磁盘"""
        chunk_filename = f"{upload_id}_{chunk_index}.chunk"
        chunk_path = os.path.join(self.temp_dir, chunk_filename)

        # 使用异步写入
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None, self._write_chunk_file, chunk_path, chunk_data
        )
        return chunk_path

    @staticmethod
    def _write_chunk_file(path: str, data: bytes):
        """同步写入分块文件"""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)

    async def get_upload_progress(self, upload_id: str,
                                  db: AsyncSession = Depends(get_async_db)) -> dict:
        """获取上传进度"""
        task = await self._get_upload_task(upload_id, db)
        if not task:
            return {'success': False, 'error': '上传任务不存在'}

        # 获取已上传分块数量
        stmt = select(UploadChunk).where(UploadChunk.upload_id == upload_id)
        result = await db.execute(stmt)
        uploaded_chunks = len(result.all())

        progress = 0
        if task.total_chunks > 0:
            progress = round((uploaded_chunks / task.total_chunks) * 100, 2)

        return {
            'success': True,
            'upload_id': upload_id,
            'total_chunks': task.total_chunks,
            'uploaded_chunks': uploaded_chunks,
            'progress': progress,
            'status': task.status
        }

    async def complete_upload(self, upload_id: str, file_hash: str, mime_type: str,
                              db: AsyncSession = Depends(get_async_db)) -> dict:
        """完成上传，合并所有分块"""
        try:
            # 验证任务
            task = await self._get_upload_task(upload_id, db)
            if not task:
                return {'success': False, 'error': '上传任务不存在'}

            # 获取分块
            chunks = await self._get_chunks(upload_id, db)
            if len(chunks) != task.total_chunks:
                return {
                    'success': False,
                    'error': f'分块不完整: {len(chunks)}/{task.total_chunks}'
                }

            # 合并分块并验证
            merged_data, actual_hash = await self._merge_and_validate_chunks(chunks, file_hash)
            if actual_hash != file_hash:
                return {'success': False, 'error': '文件哈希验证失败'}

            # 保存文件
            processor = FileProcessor(self.user_id)
            storage_path = processor.save_file(actual_hash, merged_data, task.filename)

            # 创建记录
            await processor.create_file_hash_record(
                db, actual_hash, task.filename, task.total_size, mime_type, storage_path
            )
            await processor.create_media_record(db, actual_hash, task.filename)

            # 更新任务
            task.status = 'completed'
            task.file_hash = actual_hash

            # 清理
            await self._cleanup_chunks(chunks, db)

            await db.commit()
            return {
                'success': True,
                'file_hash': actual_hash,
                'message': '文件上传完成'
            }

        except Exception as e:
            await db.rollback()

            logger.error(f"完成上传失败: {str(e)}")
            return {'success': False, 'error': str(e)}

    async def _get_chunks(self, upload_id: str, db: AsyncSession) -> list[UploadChunk]:
        """获取所有分块"""
        stmt = select(UploadChunk).where(
            UploadChunk.upload_id == upload_id
        ).order_by(UploadChunk.chunk_index)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def _merge_and_validate_chunks(self, chunks: list[UploadChunk],
                                         expected_hash: str) -> tuple[bytes, str]:
        """合并分块并验证哈希"""
        merged_path = os.path.join(self.temp_dir, f"{chunks[0].upload_id}_merged")

        # 异步合并
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None, self._merge_chunks_sync, chunks, merged_path
        )

        # 读取合并后的文件
        with open(merged_path, 'rb') as f:
            file_data = f.read()

        # 计算哈希
        actual_hash = hashlib.sha256(file_data).hexdigest()

        # 清理临时文件
        if os.path.exists(merged_path):
            os.remove(merged_path)

        return file_data, actual_hash

    def _merge_chunks_sync(self, chunks: list[UploadChunk], output_path: str):
        """同步合并分块"""
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        with open(output_path, 'wb') as out_file:
            for chunk in chunks:
                chunk_path = self._resolve_chunk_path(chunk)
                if os.path.exists(chunk_path):
                    with open(chunk_path, 'rb') as chunk_file:
                        shutil.copyfileobj(chunk_file, out_file)

    def _resolve_chunk_path(self, chunk: UploadChunk) -> str:
        """解析分块文件路径"""
        # 尝试多种可能的路径
        possible_paths = [
            os.path.abspath(chunk.chunk_path),
            os.path.abspath(os.path.join(self.temp_dir, os.path.basename(chunk.chunk_path))),
            chunk.chunk_path,
            os.path.join(self.temp_dir, f"{chunk.upload_id}_{chunk.chunk_index}.chunk")
        ]

        for path in possible_paths:
            if os.path.exists(path):
                return path
        raise FileNotFoundError(f"分块文件不存在: {chunk.chunk_path}")

    async def _cleanup_chunks(self, chunks: list[UploadChunk], db: AsyncSession):
        """清理分块文件和记录"""
        for chunk in chunks:
            chunk_path = self._resolve_chunk_path(chunk)
            if os.path.exists(chunk_path):
                os.remove(chunk_path)
            await db.delete(chunk)

    async def get_uploaded_chunks(self, upload_id: str,
                                  db: AsyncSession = Depends(get_async_db)) -> dict:
        """获取已上传的分块列表"""
        task = await self._get_upload_task(upload_id, db)
        if not task:
            return {'success': False, 'error': '上传任务不存在'}

        stmt = select(UploadChunk).where(UploadChunk.upload_id == upload_id)
        result = await db.execute(stmt)
        chunks = result.scalars().all()

        uploaded_list = [
            {
                'chunk_index': chunk.chunk_index,
                'chunk_hash': chunk.chunk_hash,
                'chunk_size': chunk.chunk_size
            }
            for chunk in chunks
        ]

        progress = 0
        if task.total_chunks > 0:
            progress = round((len(uploaded_list) / task.total_chunks) * 100, 2)

        return {
            'success': True,
            'upload_id': upload_id,
            'uploaded_chunks': uploaded_list,
            'uploaded_count': len(uploaded_list),
            'total_chunks': task.total_chunks,
            'progress': progress
        }

    async def cancel_upload(self, upload_id: str,
                            db: AsyncSession = Depends(get_async_db)) -> dict:
        """取消上传任务"""
        task = await self._get_upload_task(upload_id, db)
        if not task:
            return {'success': False, 'error': '上传任务不存在'}

        # 获取并删除分块
        chunks = await self._get_chunks(upload_id, db)
        await self._cleanup_chunks(chunks, db)

        # 删除任务
        await db.delete(task)
        await db.commit()

        return {'success': True, 'message': '上传任务已取消'}
