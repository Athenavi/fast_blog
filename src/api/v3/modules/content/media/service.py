"""media 模块业务逻辑

上传链路**照搬** v2 的实现（``src/api/v2/media_legacy/routes_upload.py:81``）：
``FileProcessor.validate_file`` 校验（类型/大小）→ ``process_single_file`` 落盘 + 建记录。
不重写校验与落盘逻辑，避免两套行为漂移。
"""

from typing import Any, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.config.settings import app_config
from shared.models.media.media import Media
from shared.models.media.media_folder import MediaFolder
from src.api.v3.common.tags import normalize_tags
from src.api.v3.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from src.api.v3.core.logger import get_logger
from src.api.v3.core.permission import codes as C
from src.api.v3.core.permission.scope import ensure_object_in_scope, ensure_write_in_scope
from src.api.v3.modules.content.media.crud import media_crud, media_folder_crud
from src.api.v3.modules.content.media.schema import (
    MediaBatchUpdateRequest,
    MediaFolderCreate,
    MediaFolderUpdate,
    MediaUpdate,
)

logger = get_logger("media")

DEFAULT_UPLOAD_LIMIT = 10 * 1024 * 1024


async def _assert_media_write(
    db: AsyncSession, media: Media, *, scope_user: Any, others_code: str
) -> None:
    """管理端写路径校验：数据范围 + 他人数据权限（``scope_user`` 为空 = 内部调用，跳过）"""
    if scope_user is not None:
        await ensure_write_in_scope(
            db, Media, media, user=scope_user, others_code=others_code
        )


# 媒体文件对外 URL 契约：写入 media.file_url，出现在文章配图/封面里。
# 必须挂在 /api/v3 之下（前端页面路由占用 /media，裸 /media/** 前缀会与之冲突）。
MEDIA_FILE_URL_TEMPLATE = "/api/v3/content/media/{media_id}/file"

# 缩略图对外 URL 契约：写入 media.thumbnail_url。与 file/variant 同一前缀，
# 复用同一套可见性判定（公开媒体匿名可读，私有仅属主可读），不暴露存储路径结构。
MEDIA_THUMBNAIL_URL_TEMPLATE = "/api/v3/content/media/{media_id}/thumbnail"

#: 历史上写进 DB 的缩略图 URL 前缀（v1/v2 已下线，这些值现在一律 404）。
_LEGACY_THUMBNAIL_URL_PREFIXES = ("/api/v1/media/", "/api/v2/media/")


def media_file_url(media_id: int) -> str:
    """媒体文件的规范访问 URL（上传落库时由 ``process_single_file`` 写入）"""
    return MEDIA_FILE_URL_TEMPLATE.format(media_id=media_id)


def media_thumbnail_url(media_id: int) -> str:
    """媒体缩略图的规范访问 URL（写入 ``media.thumbnail_url``）"""
    return MEDIA_THUMBNAIL_URL_TEMPLATE.format(media_id=media_id)


def _thumbnail_url(media) -> Optional[str]:
    """缩略图 URL：只要有 ``thumbnail_path`` 就按 v3 契约给出。

    不直接信任库里存的值 —— 早期上传链路写的是 ``/api/v1/media/thumbnail/{id}``
    （v1/v2 已下线，等于 404）。这里对旧前缀做一次重算，老数据无需迁移即可恢复。
    """
    if not getattr(media, "thumbnail_path", None):
        return None
    raw = (getattr(media, "thumbnail_url", None) or "").strip()
    if raw and not raw.startswith(_LEGACY_THUMBNAIL_URL_PREFIXES):
        return raw
    return media_thumbnail_url(media.id)


def _variant_urls(media) -> list:
    """图片变体 URL 清单（懒生成：首次访问某变体时才产出文件）。

    非图片（含 SVG 等矢量）返回空列表 —— 前端据此决定是否拼 ``srcset``。
    """
    from src.api.v3.modules.content.media.variants import is_image, variant_names

    if not is_image(getattr(media, "mime_type", None)):
        return []
    return [
        f"/api/v3/content/media/{media.id}/variant/{name}"
        for name in variant_names()
    ]


# 可内联预览的 MIME 类型（镜像 v2 media_legacy/routes_stream.py 的同名集合；
# 该模块使用旧式顶层导入无法被 v3 直接导入，故此处保留副本）
_PREVIEWABLE_TYPES = {
    "image/jpeg", "image/png", "image/gif", "image/webp", "image/svg+xml",
    "video/mp4", "video/webm",
    "audio/mpeg", "audio/wav", "audio/mp3",
    "application/pdf",
    "text/plain", "text/markdown",
}


def to_out(media: Media) -> dict:
    """媒体条目 → 响应字典（**不含 file_path**，避免暴露磁盘结构）"""
    return {
        "id": media.id,
        "user_id": media.user,
        "filename": media.filename,
        "original_filename": media.original_filename,
        "file_url": media.file_url,
        "file_size": media.file_size,
        "mime_type": media.mime_type,
        "file_type": media.file_type,
        "width": media.width,
        "height": media.height,
        "duration": media.duration,
        "thumbnail_url": _thumbnail_url(media),
        # 图片变体（多尺寸；按 Accept 协商 webp/avif，非图片为空列表）
        "variants": _variant_urls(media),
        "description": media.description,
        "alt_text": media.alt_text,
        "is_public": bool(media.is_public),
        "download_count": media.download_count or 0,
        "category": media.category,
        "tags": normalize_tags(media.tags),
        "folder_id": media.folder_id,
        "created_at": media.created_at,
        "updated_at": media.updated_at,
    }


def _folder_out(folder: MediaFolder) -> dict:
    return {
        "id": folder.id,
        "name": folder.name,
        "parent_id": folder.parent_id,
        "user_id": folder.user,
        "description": folder.description,
        "sort_order": folder.sort_order or 0,
        "is_public": bool(folder.is_public),
        "media_count": folder.media_count or 0,
        "created_at": folder.created_at,
        "updated_at": folder.updated_at,
        "children": [],
    }


def build_folder_tree(folders: Sequence[dict]) -> list[dict]:
    by_id = {item["id"]: item for item in folders}
    roots: list[dict] = []
    for item in by_id.values():
        parent = by_id.get(item["parent_id"]) if item["parent_id"] else None
        if parent is not None and parent["id"] != item["id"]:
            parent["children"].append(item)
        else:
            roots.append(item)

    def _sort(nodes: list[dict]) -> list[dict]:
        nodes.sort(key=lambda node: (node.get("sort_order") or 0, node["id"]))
        for node in nodes:
            _sort(node["children"])
        return nodes

    return _sort(roots)


class MediaService:
    """媒体库"""

    # ------------------------------------------------------------------ 查询
    async def list_media(
        self,
        db: AsyncSession,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: Optional[str] = None,
        folder_id: Optional[int] = None,
        mime_type: Optional[str] = None,
        user_id: Optional[int] = None,
        is_public: Optional[bool] = None,
        category: Optional[str] = None,
        order_by: Optional[str] = None,
        order: str = "desc",
        scope_user: Any = None,
    ) -> tuple[list[dict], int]:
        items, total = await media_crud.list(
            db,
            page=page,
            page_size=page_size,
            keyword=keyword,
            filters={
                "folder_id": folder_id,
                "mime_type": mime_type,
                "user": user_id,
                "is_public": is_public,
                "category": category,
            },
            order_by=order_by or "id",
            order=order,
            scope_user=scope_user,
        )
        return [to_out(item) for item in items], total

    async def get_media(
        self, db: AsyncSession, media_id: int, *, scope_user: Any = None
    ) -> dict:
        media = await media_crud.get(db, media_id)
        if media is None:
            raise NotFoundError("媒体不存在")
        if scope_user is not None:
            await ensure_object_in_scope(db, Media, media, user=scope_user)
        return to_out(media)

    # ------------------------------------------------------------------ 上传
    async def upload_files(
        self,
        db: AsyncSession,
        *,
        user_id: int,
        files: Sequence[tuple[str, bytes]],
    ) -> list[dict]:
        """批量上传（复用现有处理器做校验与落盘）"""
        from src.api.v3.modules.content.media.allowed_mimes import ALLOWED_MIMES_LIST
        from src.utils.upload.public_upload import FileProcessor, process_single_file

        allowed_size = getattr(app_config, "UPLOAD_LIMIT", DEFAULT_UPLOAD_LIMIT)
        allowed_mimes = set(str(m) for m in getattr(app_config, "ALLOWED_MIMES", ALLOWED_MIMES_LIST))

        results: list[dict] = []
        for filename, file_data in files:
            processor = FileProcessor(
                user_id, allowed_mimes=allowed_mimes, allowed_size=allowed_size
            )
            is_valid, validation_result = processor.validate_file(file_data, filename)
            if not is_valid:
                logger.warning("文件校验未通过 filename=%s reason=%s", filename, validation_result)
                results.append({"filename": filename, "success": False, "error": str(validation_result)})
                continue

            try:
                result = await process_single_file(processor, file_data, filename, db)
            except Exception as exc:  # noqa: BLE001
                logger.exception("文件处理失败 filename=%s", filename)
                results.append({"filename": filename, "success": False, "error": str(exc)})
                continue

            if not result.get("success"):
                results.append(
                    {"filename": filename, "success": False, "error": result.get("error", "处理失败")}
                )
                continue

            data = result.get("data") or {}
            data["success"] = True
            results.append(data)
            await self._trigger_webhook(db, data, user_id)

        succeeded = [item for item in results if item.get("success")]
        if not succeeded:
            errors = "; ".join(str(item.get("error")) for item in results) or "上传失败"
            raise BadRequestError(f"文件上传失败：{errors}")
        return results

    @staticmethod
    async def _trigger_webhook(db: AsyncSession, data: dict, user_id: int) -> None:
        try:
            from datetime import datetime

            from shared.services.notifications.webhook_service import webhook_service

            await webhook_service.trigger_event(
                "media.uploaded",
                {
                    "file_id": data.get("id"),
                    "filename": data.get("filename"),
                    "file_type": data.get("mime_type"),
                    "file_size": data.get("size"),
                    "url": data.get("url"),
                    "uploaded_by": user_id,
                    "uploaded_at": datetime.now().isoformat(),
                },
                db=db,
            )
        except Exception:  # noqa: BLE001 - webhook 失败不影响上传
            logger.exception("媒体上传 webhook 触发失败")

    # ------------------------------------------------------------------ 更新 / 删除
    async def _assert_batch_writable(
        self, db: AsyncSession, ids: Sequence[int], *, scope_user: Any, others_code: str
    ) -> None:
        """批量写操作的前置校验：逐个核对归属 / 数据范围 / 他人数据权限"""
        if scope_user is None:
            return
        for media_id in ids:
            media = await media_crud.get(db, media_id)
            if media is not None:
                await _assert_media_write(
                    db, media, scope_user=scope_user, others_code=others_code
                )

    async def batch_update(
        self,
        db: AsyncSession,
        payload: MediaBatchUpdateRequest,
        *,
        scope_user: Any = None,
    ) -> int:
        """批量更新可见性 / 所属文件夹：逐条复用 update_media，忽略不存在的 id"""
        fields: dict[str, Any] = {}
        if payload.is_public is not None:
            fields["is_public"] = payload.is_public
        # 显式传了 folder_id（含 null）才更新，否则保持原值
        if "folder_id" in payload.model_fields_set:
            fields["folder_id"] = payload.folder_id
        if not fields:
            return 0

        await self._assert_batch_writable(
            db, payload.ids, scope_user=scope_user, others_code=C.MEDIA_EDIT_OTHERS
        )
        count = 0
        for media_id in payload.ids:
            try:
                await self.update_media(db, media_id, MediaUpdate(**fields))
                count += 1
            except NotFoundError:
                continue
        return count

    async def update_media(
        self, db: AsyncSession, media_id: int, payload: MediaUpdate, *, scope_user: Any = None
    ) -> dict:
        media = await media_crud.get(db, media_id)
        if media is None:
            raise NotFoundError("媒体不存在")
        await _assert_media_write(
            db, media, scope_user=scope_user, others_code=C.MEDIA_EDIT_OTHERS
        )

        data = payload.model_dump(exclude_unset=True)
        if "tags" in data and data["tags"] is not None:
            data["tags"] = ",".join(normalize_tags(data["tags"]))
        if "folder_id" in data and data["folder_id"] is not None:
            folder = await media_folder_crud.get(db, data["folder_id"])
            if folder is None:
                raise NotFoundError("目标文件夹不存在")

        media = await media_crud.update(db, media, data)
        return to_out(media)

    async def delete_media(
        self, db: AsyncSession, media_id: int, *, scope_user: Any = None
    ) -> None:
        """删除媒体记录

        说明：只删数据库记录；磁盘/对象存储上的文件由存储清理任务处理（二期），
        因为 ``s3_storage`` 的删除接口尚未在 v3 侧确认。
        """
        media = await media_crud.get(db, media_id)
        if media is None:
            raise NotFoundError("媒体不存在")
        await _assert_media_write(
            db, media, scope_user=scope_user, others_code=C.MEDIA_DELETE_OTHERS
        )
        await media_crud.remove(db, media)

    async def batch_delete(
        self, db: AsyncSession, ids: Sequence[int], *, scope_user: Any = None
    ) -> int:
        await self._assert_batch_writable(
            db, ids, scope_user=scope_user, others_code=C.MEDIA_DELETE_OTHERS
        )
        count = 0
        for media_id in ids:
            try:
                await self.delete_media(db, media_id)
                count += 1
            except NotFoundError:
                continue
        return count

    # ------------------------------------------------------------------ 文件夹
    async def list_folders(
        self, db: AsyncSession, *, user_id: Optional[int] = None, is_public: Optional[bool] = None
    ) -> list[dict]:
        folders, _total = await media_folder_crud.list(
            db,
            page=1,
            page_size=0,
            filters={"user": user_id, "is_public": is_public},
            order_by="sort_order",
            order="asc",
        )
        return [_folder_out(folder) for folder in folders]

    async def folder_tree(
        self, db: AsyncSession, *, user_id: Optional[int] = None, is_public: Optional[bool] = None
    ) -> list[dict]:
        return build_folder_tree(await self.list_folders(db, user_id=user_id, is_public=is_public))

    async def create_folder(
        self, db: AsyncSession, payload: MediaFolderCreate, *, user_id: Optional[int] = None
    ) -> dict:
        if payload.parent_id is not None:
            parent = await media_folder_crud.get(db, payload.parent_id)
            if parent is None:
                raise NotFoundError("父文件夹不存在")

        data = payload.model_dump()
        data["user"] = user_id
        folder = await media_folder_crud.create(db, data)
        return _folder_out(folder)

    async def update_folder(
        self,
        db: AsyncSession,
        folder_id: int,
        payload: MediaFolderUpdate,
        *,
        user: Any = None,
    ) -> dict:
        folder = await media_folder_crud.get(db, folder_id)
        if folder is None:
            raise NotFoundError("文件夹不存在")
        if user is not None:
            # 只有 media:upload 也能改别人的文件夹，等于任何投稿者都能重命名/搬走他人目录
            await ensure_write_in_scope(
                db, MediaFolder, folder, user=user, others_code=C.MEDIA_EDIT_OTHERS
            )

        data = payload.model_dump(exclude_unset=True)
        if data.get("parent_id") == folder_id:
            raise BadRequestError("父文件夹不能是自己")
        if data.get("parent_id") is not None:
            parent = await media_folder_crud.get(db, data["parent_id"])
            if parent is None:
                raise NotFoundError("父文件夹不存在")

        folder = await media_folder_crud.update(db, folder, data)
        return _folder_out(folder)

    async def delete_folder(self, db: AsyncSession, folder_id: int, *, user: Any = None) -> None:
        folder = await media_folder_crud.get(db, folder_id)
        if folder is None:
            raise NotFoundError("文件夹不存在")
        if user is not None:
            await ensure_write_in_scope(
                db, MediaFolder, folder, user=user, others_code=C.MEDIA_DELETE_OTHERS
            )

        child_count = await media_folder_crud.count(db, parent_id=folder_id)
        if child_count:
            raise ConflictError(f"存在 {child_count} 个子文件夹，请先处理")

        media_count = int(
            (
                await db.execute(
                    select(func.count()).select_from(Media).where(Media.folder_id == folder_id)
                )
            ).scalar()
            or 0
        )
        if media_count:
            raise ConflictError(f"文件夹内仍有 {media_count} 个媒体文件，请先移动或删除")

        await media_folder_crud.remove(db, folder)

    # ------------------------------------------------------------------ 文件本体
    # ------------------------------------------------------------------ 图片变体
    def _local_source_path(self, media):
        """原图本地路径（与 ``stream_file`` 同口径：``storage/{hash[:2]}/{hash}[ext]``）"""
        from pathlib import Path

        without_ext = Path(f"storage/{media.hash[:2]}/{media.hash}")
        if without_ext.exists():
            return without_ext
        for suffix in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"):
            candidate = Path(f"storage/{media.hash[:2]}/{media.hash}{suffix}")
            if candidate.exists():
                return candidate
        return None

    async def stream_variant(
        self,
        db: AsyncSession,
        media_id: int,
        name: str,
        *,
        current_user: Any,
        request: Any,
    ):
        """图片变体交付：鉴权与 ``stream_file`` 完全一致（公开媒体匿名可读，私有仅属主）。

        格式按 ``Accept`` 协商（avif → webp → 原格式），响应带 ``Vary: Accept``；
        变体**懒生成**，生成动作放进线程池（PIL 缩放是 CPU 密集且阻塞的）。
        """
        import asyncio
        from pathlib import Path  # noqa: F401  (类型提示)

        from shared.services.media.streaming import handle_local_file

        from src.api.v3.modules.content.media import variants as V

        if name not in V.SIZE_MAP:
            raise NotFoundError("未知的变体尺寸")
        media = await media_crud.get(db, media_id)
        if media is None:
            raise NotFoundError("媒体不存在")
        if media.user != getattr(current_user, "id", None) and not media.is_public:
            raise ForbiddenError("无权访问该媒体文件")
        if not V.is_image(media.mime_type):
            raise NotFoundError("该媒体不支持图片变体")
        # 防御路径遍历：hash 只允许字母数字与 -_
        if not all(c.isalnum() or c in "-_" for c in (media.hash or "")):
            raise NotFoundError("文件不存在")

        source = self._local_source_path(media)
        if source is None:
            raise NotFoundError("文件不存在")

        fmt = V.pick_format(request.headers.get("accept", ""))
        target = await asyncio.to_thread(V.generate, source, media.hash, name, fmt)
        if target is None or not target.exists():
            raise NotFoundError("变体生成失败")

        mime = {"webp": "image/webp", "avif": "image/avif"}.get(
            fmt, media.mime_type or "image/jpeg"
        )
        headers = {
            "Content-Type": mime,
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=604800, immutable",
            "Vary": "Accept",
            "ETag": f'"{media.hash}-{name}-{fmt}"',
        }
        return await handle_local_file(
            target, mime, target.name, request.headers.get("range"), headers
        )

    async def stream_file(
        self, db: AsyncSession, media_id: int, *, current_user: Any, request: Any
    ):
        """按 id 返回媒体文件本体（``media_file_url()`` 的落点）

        访问规则沿用 v2 ``/api/v2/media/{id}``：属主或公开媒体可读；区别在于
        鉴权是**可选 JWT**——``<img>``/``<video>`` 标签不会携带 Authorization 头，
        公开媒体必须允许匿名读取。文件解析顺序与 v2 保持一致
        （标准 hash 路径 → storage_path → S3），返回 ETag/Range 语义。
        """
        from pathlib import Path
        from urllib.parse import quote

        from fastapi.responses import Response

        from shared.models.media.file_hash import FileHash
        from shared.services.media.streaming import handle_local_file, handle_s3_streaming

        media = await media_crud.get(db, media_id)
        if media is None:
            raise NotFoundError("媒体不存在")
        if media.user != getattr(current_user, "id", None) and not media.is_public:
            raise ForbiddenError("无权访问该媒体文件")

        file_hash = (
            await db.execute(select(FileHash).where(FileHash.hash == media.hash))
        ).scalar_one_or_none()
        if file_hash is None:
            raise NotFoundError("文件不存在")

        # 防御路径遍历：hash 只允许字母数字与 -_
        if not all(c.isalnum() or c in "-_" for c in media.hash):
            logger.warning("非法文件hash media_id=%s", media_id)
            raise NotFoundError("文件不存在")

        # 标准路径 storage/{hash前2位}/{hash}[ext]：优先带扩展名（取自 storage_path）
        without_ext = Path(f"storage/{media.hash[:2]}/{media.hash}")
        with_ext = without_ext
        if file_hash.storage_path and "." in Path(file_hash.storage_path).name:
            with_ext = Path(f"storage/{media.hash[:2]}/{media.hash}{Path(file_hash.storage_path).suffix}")
        file_path = with_ext if with_ext.exists() else without_ext

        # ETag：优先文件 mtime，回退内容 hash
        etag = f'"{media.hash}"'
        try:
            stat = file_path.stat() if file_path.exists() else None
            if not stat and (file_hash.storage_path or "").startswith("local://"):
                local = Path(file_hash.storage_path.replace("local://", "", 1))
                if local.exists():
                    stat = local.stat()
            if stat:
                etag = f'"{int(stat.st_mtime)}"'
        except OSError as exc:  # noqa: BLE001 - 读不到 stat 时按 hash 生成
            logger.debug("生成 ETag 失败 media_id=%s: %s", media_id, exc)

        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"ETag": etag})

        mime = file_hash.mime_type or media.mime_type or "application/octet-stream"
        original = file_hash.filename or media.original_filename or f"media-{media.id}"
        disposition = "inline" if mime in _PREVIEWABLE_TYPES else "attachment"
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Type": mime,
            "X-Content-Type-Options": "nosniff",
            "ETag": etag,
            "Cache-Control": "public, max-age=604800, immutable",
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(str(original).encode())}",
        }

        range_header = request.headers.get("range")

        if file_path.exists():
            return await handle_local_file(file_path, mime, str(original), range_header, headers)

        # 标准路径缺失：尝试 storage_path（相对 storage 目录）
        if file_hash.storage_path and not file_hash.storage_path.startswith("s3://"):
            full_path = (Path("storage") / file_hash.storage_path).resolve()
            if not str(full_path).startswith(str(Path("storage").resolve())):
                raise ForbiddenError("非法的文件路径")
            if full_path.exists():
                return await handle_local_file(full_path, mime, str(original), range_header, headers)

        # 对象存储
        if (file_hash.storage_path or "").startswith("s3://"):
            return await handle_s3_streaming(
                s3_path=file_hash.storage_path,
                mime_type=mime,
                filename=str(original),
                range_header=range_header,
                headers=headers,
                media_hash=media.hash,
            )

        raise NotFoundError("文件不存在")

    async def stream_thumbnail(
        self, db: AsyncSession, media_id: int, *, current_user: Any, request: Any
    ):
        """按 id 返回缩略图文件本体（``media_thumbnail_url()`` 的落点）。

        鉴权与 ``stream_file`` / ``stream_variant`` 完全一致：公开媒体匿名可读
        （列表页 ``<img>`` 不携带 Authorization 头），私有媒体仅属主可读。

        ``media.thumbnail_path`` 有两种历史形态，都要支持：
          - ``thumbnails/{sha256}.jpg``（``batch_upload_service`` 走 ``save_raw_file``）
          - ``{hash[:2]}/{hash}.jpg``（``public_upload`` 走内容寻址 ``save_file``）
        """
        import mimetypes
        from pathlib import Path

        from shared.services.media.streaming import handle_local_file

        media = await media_crud.get(db, media_id)
        if media is None:
            raise NotFoundError("媒体不存在")
        if media.user != getattr(current_user, "id", None) and not media.is_public:
            raise ForbiddenError("无权访问该媒体文件")

        rel = (media.thumbnail_path or "").strip()
        if not rel:
            raise NotFoundError("缩略图不存在")

        # 防目录遍历：按路径语义判断（与 app.py 的受控下载一致，字符串前缀可被兄弟目录绕过）
        storage_root = Path("storage").resolve()
        target = (storage_root / rel).resolve()
        try:
            target.relative_to(storage_root)
        except ValueError:
            logger.warning("非法缩略图路径 media_id=%s path=%s", media_id, rel)
            raise NotFoundError("缩略图不存在") from None
        if not target.is_file():
            raise NotFoundError("缩略图不存在")

        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        try:
            etag = f'"{int(target.stat().st_mtime)}-{media.hash or media.id}"'
        except OSError:
            etag = f'"{media.hash or media.id}"'
        if request.headers.get("if-none-match") == etag:
            from fastapi.responses import Response

            return Response(status_code=304, headers={"ETag": etag})

        headers = {
            "Accept-Ranges": "bytes",
            "Content-Type": mime,
            "X-Content-Type-Options": "nosniff",
            "ETag": etag,
            "Cache-Control": "public, max-age=604800, immutable",
        }
        return await handle_local_file(
            target, mime, target.name, request.headers.get("range"), headers
        )


media_service = MediaService()
