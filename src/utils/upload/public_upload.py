"""投稿/上传的对外入口（流程编排）。

实现拆在同包：``_common``（底层） / ``file_processor``（单文件） / ``chunked_upload``（分片）。
本模块再导出 ``FileProcessor`` / ``ChunkedUploadProcessor`` 等 —— 既有调用方路径不变。
"""

import os
from fastapi import Depends, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from shared.models import FileHash
from shared.services.media.media_manager import media_service
from src.utils.database.unified_manager import get_db_session as get_async_db
from src.utils.upload.svg_sanitizer import sanitize_svg_bytes
from src.unified_logger import default_logger as logger
from .file_processor import (FileProcessor)




async def process_single_file(processor: FileProcessor, file_data: bytes,
                              filename: str, db: AsyncSession = Depends(get_async_db)) -> dict:
    """处理单个文件上传"""
    try:
        # 验证文件
        is_valid, validation_result = processor.validate_file(file_data, filename)
        if not is_valid:
            return {'success': False, 'error': validation_result}

        # 计算哈希
        file_hash = processor.calculate_hash(file_data)
        mime_type = validation_result['mime_type']
        file_size = validation_result['file_size']

        # SVG 安全消毒：移除可执行/可外联元素与事件处理程序、伪协议
        if mime_type == 'image/svg+xml':
            try:
                content = file_data.decode('utf-8', errors='replace')
                import re as svg_re
                # 移除可执行/危险元素（含自闭合与开标签）
                for _tag in ('script', 'foreignobject', 'iframe', 'object', 'embed',
                             'link', 'style', 'animate', 'set', 'handler'):
                    content = svg_re.sub(
                        rf'<\s*{_tag}[^>]*>.*?<\s*/\s*{_tag}\s*>', '', content,
                        flags=svg_re.DOTALL | svg_re.IGNORECASE)
                    content = svg_re.sub(rf'<\s*{_tag}[^>]*/>', '', content, flags=svg_re.IGNORECASE)
                    content = svg_re.sub(rf'<\s*{_tag}[^>]*>', '', content, flags=svg_re.IGNORECASE)
                # 移除 on* 事件处理程序属性（含混合大小写、空格混淆）
                content = svg_re.sub(r'\s+on\w+\s*=\s*("[^"]*"|\'[^\']*\'|[^\s>]+)', '', content,
                                     flags=svg_re.IGNORECASE)
                # 移除 javascript:/data: 伪协议属性（href/xlink:href/src/style）
                def _strip_proto(m):
                    attr, val = m.group(1), m.group(2)
                    if svg_re.search(r'(javascript|data)\s*:', val, flags=svg_re.IGNORECASE):
                        return f'{attr}=""'
                    return m.group(0)
                content = svg_re.sub(
                    r'(href|xlink:href|src|style)\s*=\s*("[^"]*"|\'[^\']*\'|[^\s>]+)',
                    _strip_proto, content, flags=svg_re.IGNORECASE)
                file_data = content.encode('utf-8')
                # 第二道防线：白名单清洗（XML 解析重建文档）。
                # 正则黑名单无法覆盖"未被列出的元素 / 实体编码 / 命名空间混淆"，
                # 这里按元素与属性白名单过滤，未知元素整棵子树丢弃。
                file_data = sanitize_svg_bytes(file_data)
                logger.info(f"[OK] SVG 消毒完成: {filename}")
            except Exception as svg_err:
                logger.warning(f"[WARN] SVG 消毒失败: {svg_err}，将拒绝该文件")
                return {'success': False, 'error': f'SVG 安全检查失败: {svg_err}'}

        # 检查文件是否已存在
        stmt = select(FileHash).where(
            FileHash.hash == file_hash,
            FileHash.file_size == file_size  # also match size
        )
        result = await db.execute(stmt)
        existing_file = result.scalar_one_or_none()

        if not existing_file:
            # 保存新文件
            storage_path = processor.save_file(file_hash, file_data, filename)

            # EXIF 隐私保护：对图片文件移除 EXIF 数据（含 GPS 坐标）
            if mime_type and mime_type.startswith('image/'):
                full_local_path = os.path.join('storage', storage_path)
                if os.path.exists(full_local_path):
                    logger.info(f"正在移除 EXIF 数据: {storage_path}")
                    media_service.remove_exif(full_local_path)

            await processor.create_file_hash_record(
                db, file_hash, filename, file_size, mime_type, storage_path, 1
            )
        else:
            # 增加引用计数
            existing_file.reference_count += 1
            storage_path = existing_file.storage_path

        # 创建媒体记录
        media = await processor.create_media_record(db, file_hash, filename, check_existing=True)
        await db.commit()

        return {
            'success': True,
            'hash': file_hash,
            'media_id': media.id,
            'storage_path': storage_path
        }

    except Exception as e:
        await db.rollback()

        logger.error(f"文件处理失败: {str(e)}")
        return {'success': False, 'error': str(e)}




async def process_multiple_files(files: list[UploadFile], user_id: int,
                                 allowed_size: int, allowed_mimes: set,
                                 check_existing: bool = True,
                                 db: AsyncSession = Depends(get_async_db)) -> tuple[dict, int]:
    """处理多个文件上传"""
    processor = FileProcessor(user_id, allowed_mimes, allowed_size)
    uploaded_files = []
    reused_count = 0
    errors = []

    # 收集文件信息
    file_info_list = []
    for file in files:
        try:
            file_data = await file.read()
            is_valid, validation_result = processor.validate_file(file_data, file.filename)

            if not is_valid:
                errors.append(f'File {file.filename}: {validation_result}')
                continue

            file_info = {
                'filename': file.filename,
                'file_data': file_data,
                'file_hash': processor.calculate_hash(file_data),
                **validation_result
            }
            file_info_list.append(file_info)

        except Exception as e:
            errors.append(f'Error processing file {file.filename}: {str(e)}')

    # 按哈希分组处理
    hash_groups = {}
    for file_info in file_info_list:
        hash_groups.setdefault(file_info['file_hash'], []).append(file_info)

    # 处理每个哈希组
    for file_hash, file_group in hash_groups.items():
        try:
            first_file = file_group[0]

            # 检查文件是否已存在
            first_file_size = first_file.get('file_size', 0)
            stmt = select(FileHash).where(
                FileHash.hash == file_hash,
                FileHash.file_size == first_file_size  # also match size
            )
            result = await db.execute(stmt)
            existing_file = result.scalar_one_or_none()

            if existing_file:
                existing_file.reference_count += len(file_group)
                reused_count += len(file_group)
            else:
                # 保存新文件
                storage_path = processor.save_file(
                    file_hash, first_file['file_data'], first_file['filename']
                )
                await processor.create_file_hash_record(
                    db, file_hash, first_file['filename'],
                    first_file['file_size'], first_file['mime_type'],
                    storage_path, len(file_group)
                )

            # 为每个文件创建媒体记录
            for file_info in file_group:
                await processor.create_media_record(
                    db, file_hash, file_info['filename'], check_existing
                )
                uploaded_files.append(file_info['filename'])

            await db.commit()

        except Exception as e:
            await db.rollback()
            errors.append(f'Error processing files with hash {file_hash}: {str(e)}')

    # 构建响应
    response = {
        'message': 'success' if not errors else 'partial success',
        'uploaded': uploaded_files,
        'reused': reused_count
    }

    if errors:
        response['errors'] = errors

    status_code = 200 if not errors else 207
    return response, status_code


# ---- 再导出：既有调用方仍按 `from src.utils.upload.public_upload import X` 使用 ----
from ._common import (  # noqa: F401
    _UPLOAD_CHUNK_ROOT,
    _video_process_semaphore,
    _write_bytes,
    _read_bytes,
)
from .file_processor import FileProcessor  # noqa: F401
from .chunked_upload import ChunkedUploadProcessor  # noqa: F401
