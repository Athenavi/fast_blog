# -*- coding: utf-8 -*-
"""媒体缩略图 URL 契约与交付端点。

背景：早期上传链路把缩略图 URL 硬编码成 ``/api/v1/media/thumbnail/{id}`` 写进
``media.thumbnail_url``，v1/v2 下线后这些值一律 404。本文件覆盖三件事：

1. 对外 URL 契约统一在 ``/api/v3/content/media/{id}/thumbnail``；
2. ``to_out()`` 对库里残留的旧前缀做**读取时重算**（老数据无需迁移）；
3. 端点的鉴权与路径遍历防护（与 ``/{id}/file``、``/{id}/variant/{name}`` 同口径）。
"""

from types import SimpleNamespace

import pytest

from src.api.v3.core.exceptions import ForbiddenError, NotFoundError
from src.api.v3.modules.content.media import service as media_svc
from src.api.v3.modules.content.media.service import (
    MEDIA_FILE_URL_TEMPLATE,
    MEDIA_THUMBNAIL_URL_TEMPLATE,
    _thumbnail_url,
    media_file_url,
    media_thumbnail_url,
    to_out,
)


def _media(**over):
    """构造一个足够 to_out / _thumbnail_url 使用的媒体对象。"""
    base = dict(
        id=42,
        user=1,
        filename="a.jpg",
        original_filename="a.jpg",
        file_url="/api/v3/content/media/42/file",
        file_size=1024,
        mime_type="image/jpeg",
        file_type="image",
        width=800,
        height=600,
        duration=None,
        thumbnail_path="thumbnails/deadbeef.jpg",
        thumbnail_url="/api/v3/content/media/42/thumbnail",
        description=None,
        alt_text=None,
        is_public=True,
        download_count=0,
        category=None,
        tags=None,
        folder_id=None,
        created_at=None,
        updated_at=None,
    )
    base.update(over)
    return SimpleNamespace(**base)


class TestUrlContract:
    def test_thumbnail_template_is_under_v3_media_namespace(self):
        assert media_thumbnail_url(7) == "/api/v3/content/media/7/thumbnail"
        assert MEDIA_THUMBNAIL_URL_TEMPLATE.format(media_id=7) == media_thumbnail_url(7)

    def test_thumbnail_and_file_share_the_same_prefix(self):
        assert media_file_url(7).rsplit("/", 1)[0] == media_thumbnail_url(7).rsplit("/", 1)[0]
        assert MEDIA_FILE_URL_TEMPLATE.rsplit("/", 1)[0] == MEDIA_THUMBNAIL_URL_TEMPLATE.rsplit("/", 1)[0]


class TestThumbnailUrlFallback:
    def test_no_thumbnail_path_means_no_url(self):
        assert _thumbnail_url(_media(thumbnail_path=None)) is None
        assert _thumbnail_url(_media(thumbnail_path="")) is None

    def test_current_contract_is_trusted_as_is(self):
        media = _media(thumbnail_url="/api/v3/content/media/42/thumbnail")
        assert _thumbnail_url(media) == "/api/v3/content/media/42/thumbnail"

    @pytest.mark.parametrize(
        "legacy",
        [
            "/api/v1/media/thumbnail/42",
            "/api/v1/media/thumbnails/deadbeef",
            "/api/v2/media/thumbnail/42",
        ],
    )
    def test_legacy_prefixes_are_recomputed(self, legacy):
        """v1/v2 前缀已下线，库里存着也必须按 v3 契约重算（否则前端 404）。"""
        assert _thumbnail_url(_media(thumbnail_url=legacy)) == "/api/v3/content/media/42/thumbnail"

    def test_empty_stored_url_is_recomputed(self):
        assert _thumbnail_url(_media(thumbnail_url="")) == "/api/v3/content/media/42/thumbnail"
        assert _thumbnail_url(_media(thumbnail_url=None)) == "/api/v3/content/media/42/thumbnail"

    @pytest.mark.parametrize(
        "external",
        [
            "https://cdn.example.com/thumb/42.jpg",
            "/api/v3/assets/storage/thumbnails/deadbeef.jpg",
            "s3://bucket/thumbnails/deadbeef.jpg",
        ],
    )
    def test_external_urls_are_not_rewritten(self, external):
        """云存储 / CDN / 受控存储直链不归本契约管，不能覆盖。"""
        assert _thumbnail_url(_media(thumbnail_url=external)) == external


class TestToOut:
    def test_to_out_applies_fallback(self):
        out = to_out(_media(thumbnail_url="/api/v1/media/thumbnail/42"))
        assert out["thumbnail_url"] == "/api/v3/content/media/42/thumbnail"

    def test_to_out_keeps_contract_url(self):
        out = to_out(_media())
        assert out["thumbnail_url"] == "/api/v3/content/media/42/thumbnail"

    def test_to_out_returns_none_without_thumbnail(self):
        out = to_out(_media(thumbnail_path=None, thumbnail_url="/api/v1/media/thumbnail/42"))
        assert out["thumbnail_url"] is None, "没有缩略图文件时不应给出指向 404 的 URL"


class TestRouteContract:
    def test_thumbnail_route_registered(self):
        from fastapi import FastAPI

        from src.api.v3 import register_v3_routes

        app = FastAPI()
        register_v3_routes(app)
        paths = {getattr(r, "path", "") for r in app.routes}
        assert "/api/v3/content/media/{media_id}/thumbnail" in paths

    def test_thumbnail_route_is_not_shadowed_by_detail_route(self):
        """``/{media_id}`` 是动态段，``/{media_id}/thumbnail`` 必须自成一条静态后缀路由。"""
        from fastapi import FastAPI

        from src.api.v3 import register_v3_routes

        app = FastAPI()
        register_v3_routes(app)
        matched = [
            getattr(r, "path", "")
            for r in app.routes
            if getattr(r, "path", "").startswith("/api/v3/content/media/{media_id}/thumbnail")
        ]
        assert matched == ["/api/v3/content/media/{media_id}/thumbnail"]


class TestStreamThumbnailGuards:
    """端点内部守卫：不依赖数据库，直接替换 crud.get。"""

    @pytest.fixture
    def patch_media(self, monkeypatch):
        def _apply(media):
            async def fake_get(db, media_id):
                return media

            monkeypatch.setattr(media_svc.media_crud, "get", fake_get)
            return media

        return _apply

    @staticmethod
    def _request(range_header=None):
        return SimpleNamespace(headers={"range": range_header} if range_header else {})

    @pytest.mark.asyncio
    async def test_missing_media_raises_not_found(self, patch_media):
        patch_media(None)
        with pytest.raises(NotFoundError):
            await media_svc.media_service.stream_thumbnail(
                None, 1, current_user=None, request=self._request()
            )

    @pytest.mark.asyncio
    async def test_private_media_denied_for_anonymous(self, patch_media):
        patch_media(_media(is_public=False, user=99))
        with pytest.raises(ForbiddenError):
            await media_svc.media_service.stream_thumbnail(
                None, 42, current_user=None, request=self._request()
            )

    @pytest.mark.asyncio
    async def test_private_media_denied_for_other_user(self, patch_media):
        patch_media(_media(is_public=False, user=99))
        with pytest.raises(ForbiddenError):
            await media_svc.media_service.stream_thumbnail(
                None, 42, current_user=SimpleNamespace(id=1), request=self._request()
            )

    @pytest.mark.asyncio
    async def test_missing_thumbnail_path_raises_not_found(self, patch_media):
        patch_media(_media(thumbnail_path=None))
        with pytest.raises(NotFoundError):
            await media_svc.media_service.stream_thumbnail(
                None, 42, current_user=SimpleNamespace(id=1), request=self._request()
            )

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "evil",
        [
            "../etc/passwd",
            "../../requirements.txt",
            "thumbnails/../../src/app.py",
        ],
    )
    async def test_path_traversal_is_rejected(self, patch_media, evil):
        patch_media(_media(thumbnail_path=evil))
        with pytest.raises(NotFoundError):
            await media_svc.media_service.stream_thumbnail(
                None, 42, current_user=SimpleNamespace(id=1), request=self._request()
            )

    @pytest.mark.asyncio
    async def test_missing_file_raises_not_found(self, patch_media):
        patch_media(_media(thumbnail_path="thumbnails/not-there-xyz.jpg"))
        with pytest.raises(NotFoundError):
            await media_svc.media_service.stream_thumbnail(
                None, 42, current_user=SimpleNamespace(id=1), request=self._request()
            )
