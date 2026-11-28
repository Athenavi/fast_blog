"""单文件处理：校验、MIME 判定、哈希、落盘、媒体记录、视频后处理。"""

import asyncio
import hashlib
import os
from pathlib import Path
from typing import Union
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
try:
    import magic

    HAS_MAGIC = True
except ImportError:
    HAS_MAGIC = False
    magic = None
from shared.models import FileHash, Media
from src.utils.storage import s3_storage
from src.utils.image.video_processor import video_processor
from src.unified_logger import default_logger as logger
from ._common import (_read_bytes, _video_process_semaphore, _write_bytes)




class FileProcessor:
    """文件处理器，统一处理文件上传逻辑"""

    def __init__(self, user_id: int, allowed_mimes: set | None = None,
                 allowed_size: int = 10 * 1024 * 1024):
        self.user_id = user_id
        self.allowed_mimes = allowed_mimes or {'image/jpeg', 'image/png'}
        self.allowed_size = allowed_size

    def validate_file(self, file_data: bytes, filename: str) -> tuple[bool, Union[str, dict]]:
        """验证文件基本属性"""
        if not filename:
            return False, "文件名为空"

        # 获取MIME类型
        mime_type = self._get_mime_type(file_data, filename)

        logger.info(f"[INFO] 验证文件: {filename}")
        logger.info(f"   - 检测到的 MIME 类型: {mime_type}")
        logger.info(f"   - 允许的 MIME 类型数量: {len(self.allowed_mimes)}")
        logger.info(f"   - 文件大小: {len(file_data)} bytes")

        if mime_type not in self.allowed_mimes:
            error_msg = f"不支持的文件类型: {mime_type}"
            logger.error(f"[ERROR] {error_msg}")
            logger.error(f"   - 允许的 MIME 类型列表: {list(self.allowed_mimes)[:10]}...")  # 只显示前10个
            return False, error_msg

        file_size = len(file_data)
        if file_size > self.allowed_size:
            error_msg = f"文件大小超过限制: {self.allowed_size / 1024 / 1024}MB"
            logger.error(f"[ERROR] {error_msg}")
            return False, error_msg

        logger.info(f"[OK] 文件验证通过: {filename}")
        return True, {"mime_type": mime_type, "file_size": file_size}

    def _get_mime_type(self, file_data: bytes, filename: str) -> str:
        """获取文件的MIME类型"""
        try:
            if HAS_MAGIC and magic:
                mime_type = magic.from_buffer(file_data, mime=True)
                logger.debug(f"[DEBUG] Magic 检测到 MIME 类型: {mime_type} (文件: {filename})")
                return mime_type
            else:
                logger.warning("[WARN] Magic 库不可用，使用扩展名推断")
                raise Exception("Magic library not available")
        except Exception as e:
            logger.warning(f"[WARN] Magic 库失败，使用扩展名推断: {e}")
            # 如果magic库失败，使用扩展名推断
            import mimetypes
            _, ext = os.path.splitext(filename)

            # 当 magic 不可用时, 对常见图片类型做 magic-number 校验
            image_signatures = {
                b'\xff\xd8\xff': 'image/jpeg',
                b'\x89PNG\r\n\x1a\n': 'image/png',
                b'GIF87a': 'image/gif',
                b'GIF89a': 'image/gif',
                b'RIFF': 'image/webp',       # WEBP 以 RIFF 开头
                b'BM': 'image/bmp',
                b'\x49\x49\x2a\x00': 'image/tiff',  # TIFF little-endian
                b'\x4d\x4d\x00\x2a': 'image/tiff',  # TIFF big-endian
                b'<?xml': 'image/svg+xml',
                b'<svg': 'image/svg+xml',
            }
            ext_lower = ext.lower()
            allowed_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp',
                                  '.tiff', '.tif', '.svg', '.avif', '.heic', '.heif',
                                  '.mp3', '.mp4', '.wav', '.flac', '.aac', '.ogg',
                                  '.webm', '.mkv', '.avi', '.mpeg', '.mpg', '.mov',
                                  '.flv', '.wmv', '.m4v', '.3gp', '.asf',
                                  '.pdf', '.doc', '.docx', '.docm', '.dotx', '.dotm',
                                  '.xls', '.xlsx', '.xlsm', '.xlsb', '.xlt', '.xltm',
                                  '.ods', '.fods', '.numbers',
                                  '.ppt', '.pptx', '.pptm', '.potx', '.potm', '.ppsx', '.ppsm',
                                  '.txt', '.md', '.csv',
                                  '.json',
                                  '.java', '.py',
                                  '.ts', '.tsx', '.log', '.yaml', '.yml', '.ini',
                                  '.sh', '.bash', '.sql', '.go', '.rs', '.php', '.c', '.cpp',
                                  '.cc', '.h', '.hpp', '.cs', '.diff',
                                  '.zip', '.rar', '.7z', '.gz', '.tar', '.bz2',
                                  '.xz', '.zst', '.lzma', '.cab', '.cpio', '.iso',
                                  '.lha', '.lzh', '.tgz', '.tbz', '.tbz2', '.txz', '.tzst',
                                  '.jar', '.war', '.ear', '.apk', '.cbz', '.cbr',
                                  '.ofd',
                                  '.typ', '.typst',
                                  '.epub', '.umd',
                                  '.eml', '.msg',
                                  '.dwg', '.dxf', '.dwf', '.dwfx', '.xps',
                                  '.glb', '.gltf', '.obj', '.stl', '.ply',
                                  '.fbx', '.dae', '.3ds', '.3mf', '.amf',
                                  '.usd', '.usda', '.usdc', '.usdz', '.kmz',
                                  '.pcd', '.wrl', '.vrml', '.xyz', '.vtk', '.vtp',
                                  '.step', '.stp', '.iges', '.igs', '.ifc', '.3dm',
                                  '.excalidraw',
                                  '.drawio', '.dio',
                                  '.olb', '.dra',
                                  '.ar', '.xar',
                                  '.oga', '.weba',
                                  }

            if ext_lower not in allowed_extensions:
                logger.warning(f"[WARN] 扩展名 {ext} 不在允许列表中，拒绝")
                return 'application/octet-stream'

            # 对图片类型做 magic-number 校验
            if ext_lower in ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp',
                             '.tiff', '.tif', '.svg'):
                matched = False
                for sig, mime in image_signatures.items():
                    if file_data[:len(sig)] == sig:
                        mime_type = mime
                        matched = True
                        break
                if not matched:
                    logger.warning(f"[WARN] 文件头与扩展名 {ext} 不匹配，拒绝")
                    return 'application/octet-stream'
                # SVG 额外校验：必须是安全的 XML
                if mime_type == 'image/svg+xml':
                    content = file_data.decode('utf-8', errors='replace').lower()
                    if '<script' in content or 'onload' in content or 'onclick' in content or 'onerror' in content or 'onmouse' in content or 'onfocus' in content or 'onblur' in content:
                        logger.warning("[WARN] SVG 包含不安全的元素/事件处理程序，拒绝")
                        return 'application/octet-stream'
                return mime_type

            mime_type, _ = mimetypes.guess_type(f"dummy{ext}")

            # 常见类型映射
            if mime_type is None:
                mime_type = self._guess_mime_from_extension(filename)
                logger.debug(f"[DEBUG] 根据扩展名猜测 MIME 类型: {mime_type} (文件: {filename})")

            result = mime_type or 'application/octet-stream'
            logger.info(f"[OK] 最终 MIME 类型: {result} (文件: {filename})")
            return result

    @staticmethod
    def _guess_mime_from_extension(filename: str) -> str:
        """根据扩展名猜测MIME类型"""
        lower_name = filename.lower()
        _, ext = os.path.splitext(lower_name)

        # 图片格式
        image_exts = {
            '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png',
            '.gif': 'image/gif', '.bmp': 'image/bmp', '.webp': 'image/webp',
            '.svg': 'image/svg+xml', '.tiff': 'image/tiff', '.tif': 'image/tiff'
        }
        if ext in image_exts:
            return image_exts[ext]

        # 视频格式
        video_exts = {
            '.mp4': 'video/mp4', '.mov': 'video/quicktime', '.avi': 'video/x-msvideo',
            '.mkv': 'video/x-matroska', '.flv': 'video/x-flv', '.wmv': 'video/x-ms-wmv',
            '.webm': 'video/webm', '.m4v': 'video/x-m4v'
        }
        if ext in video_exts:
            return video_exts[ext]

        # 音频格式
        audio_exts = {
            '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.flac': 'audio/flac',
            '.aac': 'audio/aac', '.ogg': 'audio/ogg', '.oga': 'audio/ogg',
            '.m4a': 'audio/mp4', '.opus': 'audio/ogg',
            '.weba': 'audio/webm', '.wma': 'audio/x-ms-wma',
        }
        if ext in audio_exts:
            return audio_exts[ext]

        # 文档格式
        document_exts = {
            '.pdf': 'application/pdf',
            '.doc': 'application/msword',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.docm': 'application/vnd.ms-word.document.macroEnabled.12',
            '.dotx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.template',
            '.dotm': 'application/vnd.ms-word.template.macroEnabled.12',
            '.xls': 'application/vnd.ms-excel',
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.xlsm': 'application/vnd.ms-excel.sheet.macroEnabled.12',
            '.xlsb': 'application/vnd.ms-excel.sheet.binary.macroEnabled.12',
            '.xlt': 'application/vnd.ms-excel',
            '.xltm': 'application/vnd.ms-excel.template.macroEnabled.12',
            '.ods': 'application/vnd.oasis.opendocument.spreadsheet',
            '.fods': 'application/vnd.oasis.opendocument.spreadsheet',
            '.numbers': 'application/x-iwork-numbers-sffnumbers',
            '.ppt': 'application/vnd.ms-powerpoint',
            '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            '.pptm': 'application/vnd.ms-powerpoint.presentation.macroEnabled.12',
            '.potx': 'application/vnd.openxmlformats-officedocument.presentationml.template',
            '.potm': 'application/vnd.ms-powerpoint.template.macroEnabled.12',
            '.ppsx': 'application/vnd.openxmlformats-officedocument.presentationml.slideshow',
            '.ppsm': 'application/vnd.ms-powerpoint.slideshow.macroEnabled.12',
            '.txt': 'text/plain',
            '.md': 'text/markdown',
            '.csv': 'text/csv',
            '.html': 'text/html', '.htm': 'text/html',
        }
        if ext in document_exts:
            return document_exts[ext]

        # 压缩格式
        archive_exts = {
            '.zip': 'application/zip', '.zipx': 'application/zip',
            '.rar': 'application/x-rar-compressed',
            '.7z': 'application/x-7z-compressed',
            '.gz': 'application/gzip', '.gzip': 'application/gzip',
            '.tar': 'application/x-tar',
            '.bz2': 'application/x-bzip2', '.bzip2': 'application/x-bzip2',
            '.xz': 'application/x-xz',
            '.zst': 'application/zstd', '.tzst': 'application/zstd',
            '.lzma': 'application/x-lzma',
            '.tgz': 'application/gzip',
            '.tbz': 'application/x-bzip2', '.tbz2': 'application/x-bzip2',
            '.txz': 'application/x-xz',
            '.ar': 'application/x-archive',
            '.xar': 'application/x-xar',
            '.cab': 'application/x-cab',
            '.cpio': 'application/x-cpio',
            '.iso': 'application/x-iso9660-image',
            '.lha': 'application/x-lha', '.lzh': 'application/x-lzh',
            '.jar': 'application/java-archive',
            '.war': 'application/java-archive',
            '.ear': 'application/java-archive',
            '.apk': 'application/vnd.android.package-archive',
            '.cbz': 'application/zip',
            '.cbr': 'application/x-rar-compressed',
        }
        if ext in archive_exts:
            return archive_exts[ext]

        # 3D 模型 & CAD
        cad_3d_exts = {
            '.glb': 'model/gltf-binary',
            '.gltf': 'model/gltf+json',
            '.obj': 'model/obj',
            '.stl': 'model/stl',
            '.ply': 'model/ply',
            '.fbx': 'application/octet-stream',
            '.dae': 'model/vnd.collada+xml',
            '.3ds': 'image/x-3ds',
            '.3mf': 'model/3mf',
            '.amf': 'application/x-amf',
            '.usd': 'model/vnd.usd',
            '.usda': 'model/vnd.usda',
            '.usdc': 'model/vnd.usdc',
            '.usdz': 'model/vnd.usdz+zip',
            '.kmz': 'application/vnd.google-earth.kmz',
            '.pcd': 'application/octet-stream',
            '.wrl': 'model/vrml', '.vrml': 'model/vrml',
            '.xyz': 'chemical/x-xyz',
            '.vtk': 'application/octet-stream',
            '.vtp': 'application/octet-stream',
            '.step': 'application/step', '.stp': 'application/step',
            '.iges': 'application/iges', '.igs': 'application/iges',
            '.ifc': 'application/x-ifc',
            '.3dm': 'model/x-3dm',
            '.dwg': 'image/vnd.dwg',
            '.dxf': 'image/vnd.dxf',
            '.dwf': 'application/dwf',
            '.dwfx': 'application/dwf',
            '.xps': 'application/oxps',
        }
        if ext in cad_3d_exts:
            return cad_3d_exts[ext]

        # 代码 & 文本
        code_exts = {
            '.json': 'application/json',
            '.xml': 'application/xml',
            '.js': 'text/javascript', '.mjs': 'text/javascript', '.cjs': 'text/javascript',
            '.ts': 'text/typescript', '.tsx': 'text/typescript',
            '.jsx': 'text/javascript',
            '.css': 'text/css',
            '.java': 'text/x-java',
            '.py': 'text/x-python',
            '.log': 'text/plain',
            '.yaml': 'text/yaml', '.yml': 'text/yaml',
            '.ini': 'text/plain',
            '.sh': 'application/x-sh', '.bash': 'application/x-sh',
            '.sql': 'text/x-sql',
            '.go': 'text/x-go',
            '.rs': 'text/x-rust',
            '.php': 'text/x-php',
            '.c': 'text/x-c', '.cpp': 'text/x-c++', '.cc': 'text/x-c++',
            '.h': 'text/x-c', '.hpp': 'text/x-c++',
            '.cs': 'text/x-csharp',
            '.diff': 'text/x-diff',
            '.vue': 'text/html',
        }
        if ext in code_exts:
            return code_exts[ext]

        # 电子书 & 邮件 & 其他
        other_exts = {
            '.epub': 'application/epub+zip',
            '.umd': 'application/x-umd-book',
            '.eml': 'message/rfc822',
            '.msg': 'application/vnd.ms-outlook',
            '.ofd': 'application/ofd',
            '.typ': 'text/typst', '.typst': 'text/typst',
            '.excalidraw': 'application/x-excalidraw',
            '.drawio': 'application/x-drawio', '.dio': 'application/x-drawio',
            '.olb': 'application/octet-stream',
            '.dra': 'application/octet-stream',
        }
        if ext in other_exts:
            return other_exts[ext]

        # 未知类型，返回通用二进制
        return 'application/octet-stream'

    @staticmethod
    def calculate_hash(file_data: bytes) -> str:
        """计算文件哈希"""
        return hashlib.sha256(file_data).hexdigest()

    @staticmethod
    def save_file(file_hash: str, file_data: bytes, original_filename: str) -> str:
        """保存文件到存储系统"""
        return s3_storage.save_file(file_hash, file_data, original_filename)

    @staticmethod
    async def create_file_hash_record(db: AsyncSession, file_hash: str, filename: str,
                                      file_size: int, mime_type: str, storage_path: str,
                                      reference_count: int = 1) -> FileHash:
        """创建文件哈希记录"""
        # 检查是否已存在
        stmt = select(FileHash).where(
            FileHash.hash == file_hash,
            FileHash.file_size == file_size  # also match size
        )
        result = await db.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.reference_count += reference_count
            return existing

        from datetime import datetime
        now = datetime.now()
        new_file_hash = FileHash(
            hash=file_hash,
            filename=filename,
            file_size=file_size,
            mime_type=mime_type,
            storage_path=storage_path,
            reference_count=reference_count,
            created_at=now,
            updated_at=now
        )
        db.add(new_file_hash)
        await db.flush()
        return new_file_hash

    async def create_media_record(self, db: AsyncSession, file_hash: str,
                                  filename: str, check_existing: bool = False) -> Media:
        """创建媒体记录"""
        if check_existing:
            stmt = select(Media).where(
                Media.user == self.user_id,
                Media.hash == file_hash
            )
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()
            if existing:
                return existing

        # 获取 FileHash 记录以获取存储路径
        stmt = select(FileHash).where(FileHash.hash == file_hash)
        result = await db.execute(stmt)
        file_hash_record = result.scalar_one_or_none()

        if not file_hash_record:
            raise ValueError(f"FileHash record not found for hash: {file_hash}")

        from datetime import datetime
        now = datetime.now()

        # 检测文件类型
        mime_type = file_hash_record.mime_type or ''
        file_type = 'other'
        if mime_type.startswith('image/'):
            file_type = 'image'
        elif mime_type.startswith('video/'):
            file_type = 'video'
        elif mime_type.startswith('audio/'):
            file_type = 'audio'

        new_media = Media(
            user=self.user_id,
            hash=file_hash,
            filename=filename,  # 存储文件名（用于内部引用）
            original_filename=filename,  # 存储原始文件名（用户看到的名称）
            file_path=file_hash_record.storage_path,  # 存储路径
            file_url='',  # 临时空字符串，稍后更新为实际URL
            file_size=file_hash_record.file_size,
            file_type=file_type,
            mime_type=mime_type,
            is_public=True,
            download_count=0,
            created_at=now,
            updated_at=now
        )
        db.add(new_media)
        await db.flush()  # 刷新以获取生成的 ID

        # 构建文件URL（使用 media_id）
        # 契约：/api/v3/content/media/{id}/file（v3 media service.MEDIA_FILE_URL_TEMPLATE，
        # 公开媒体匿名可读；不得使用裸 /media/** 前缀，避免与前台页面路由冲突）
        new_media.file_url = f"/api/v3/content/media/{new_media.id}/file"
        await db.flush()  # 再次刷新以保存 file_url

        # 如果是视频文件，异步处理视频（转码、生成缩略图等）
        if file_type == 'video':
            asyncio.create_task(
                self._process_video_after_upload(new_media, file_hash_record)
            )

        return new_media

    async def _process_video_after_upload(self, media: Media, file_hash: FileHash):
        """
        视频上传后处理：生成缩略图、转码等

        Args:
            media: 媒体记录
            file_hash: 文件哈希记录
        """
        async with _video_process_semaphore:
            try:
                from datetime import datetime
                import tempfile
                from sqlalchemy import update
                from src.utils.database.unified_manager import db_manager

                logger.info(f"开始处理视频文件: {media.filename}")

                # 获取文件路径
                file_path = file_hash.storage_path

                # 创建临时目录用于处理
                with tempfile.TemporaryDirectory() as temp_dir:
                    # 下载文件到临时目录（阻塞IO放到线程池）
                    local_video_path = os.path.join(temp_dir, os.path.basename(media.filename))
                    file_data = await asyncio.to_thread(s3_storage.read_file, file_path)

                    if not file_data:
                        logger.error(f"无法读取视频文件: {file_path}")
                        return

                    # 保存到本地临时文件（阻塞IO放到线程池）
                    await asyncio.to_thread(_write_bytes, local_video_path, file_data)

                    # 1. 获取视频信息（subprocess ffprobe 阻塞，放到线程池）
                    video_info = await asyncio.to_thread(video_processor.get_video_info, local_video_path)
                    if video_info:
                        logger.info(f"视频信息: {video_info}")

                        # 更新媒体记录的宽度和高度
                        async with db_manager.get_session() as db:
                            stmt = update(Media).where(
                                Media.id == media.id
                            ).values(
                                width=video_info['width'],
                                height=video_info['height'],
                                duration=int(video_info['duration']),
                                updated_at=datetime.now()
                            )
                            await db.execute(stmt)
                            await db.commit()

                    # 2. 生成缩略图（subprocess ffmpeg 阻塞，最长可达60s，放到线程池）
                    thumbnail_filename = f"{Path(media.filename).stem}_thumb.jpg"
                    thumbnail_local_path = os.path.join(temp_dir, thumbnail_filename)

                    thumbnail_success = await asyncio.to_thread(
                        video_processor.create_thumbnail,
                        video_path=local_video_path,
                        thumbnail_path=thumbnail_local_path,
                        time=1.0,  # 从第1秒提取
                        width=320,
                        quality=85
                    )

                    if thumbnail_success and os.path.exists(thumbnail_local_path):
                        # 上传缩略图到存储
                        thumbnail_data = await asyncio.to_thread(_read_bytes, thumbnail_local_path)

                        thumbnail_hash = hashlib.sha256(thumbnail_data).hexdigest()
                        thumbnail_storage_path = await asyncio.to_thread(
                            s3_storage.save_file,
                            thumbnail_hash,
                            thumbnail_data,
                            thumbnail_filename
                        )

                        # 更新媒体记录的缩略图信息
                        async with db_manager.get_session() as db:
                            stmt = update(Media).where(
                                Media.id == media.id
                            ).values(
                                thumbnail_path=thumbnail_storage_path,
                                # 契约同 file_url：/api/v3/content/media/{id}/thumbnail
                                # （落点在 media controller，鉴权与 /file 一致）。
                                # 原先写的 /api/v1/media/thumbnail/{id} 在 v1/v2 下线后是 404。
                                thumbnail_url=f"/api/v3/content/media/{media.id}/thumbnail",
                                updated_at=datetime.now()
                            )
                            await db.execute(stmt)
                            await db.commit()

                        logger.info(f"视频缩略图生成成功: {thumbnail_storage_path}")

                # 3. 生成多种分辨率版本（可选，根据配置）
                # 这里可以根据系统配置决定是否启用多分辨率转码
                # 暂时注释掉，避免大量占用存储空间
                # resolutions_dir = os.path.join(temp_dir, "resolutions")
                # os.makedirs(resolutions_dir, exist_ok=True)
                #
                # resolution_results = video_processor.generate_multiple_resolutions(
                #     input_path=local_video_path,
                #     output_dir=resolutions_dir
                # )
                #
                # for res_result in resolution_results:
                #     if res_result.get('success'):
                #         # 上传每个分辨率版本
                #         pass

                logger.info(f"视频处理完成: {media.filename}")

            except Exception as e:
                logger.error(f"视频后处理失败: {str(e)}", exc_info=True)
