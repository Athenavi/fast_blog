#!/usr/bin/env python3
"""导出 API v3 的 OpenAPI 文档。

替代已删除的手工维护 Postman 集合：契约以代码为准，随时可重新导出。

用法::

    python scripts/export_openapi.py                      # 打印到标准输出
    python scripts/export_openapi.py -o docs/openapi.json # 写入文件
    python scripts/export_openapi.py --list               # 只列路由清单（METHOD /path）

说明：只挂载 ``src.api.v3`` 的路由注册器，不启动完整应用工厂，因此不需要数据库 / Redis。
因此导出结果不含 ``create_app`` 里额外挂载的少数非 v3 端点（如 nginx 健康检查）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI  # noqa: E402

from src.api.v3 import register_v3_routes  # noqa: E402


def build_app() -> FastAPI:
    app = FastAPI(
        title="FastBlog API",
        version="v3",
        description="由 scripts/export_openapi.py 从 DOMAIN_MODULES 注册结果生成。",
    )
    register_v3_routes(app)
    return app


def main() -> int:
    parser = argparse.ArgumentParser(description="导出 FastBlog API v3 的 OpenAPI 文档")
    parser.add_argument("-o", "--output", help="输出文件路径（默认打印到标准输出）")
    parser.add_argument("--list", action="store_true", help="只输出 METHOD /path 清单")
    parser.add_argument("--indent", type=int, default=2, help="JSON 缩进（默认 2）")
    args = parser.parse_args()

    app = build_app()

    if args.list:
        lines = sorted(
            f"{method.upper()} {path}"
            for path, item in app.openapi()["paths"].items()
            for method in item
        )
        text = "\n".join(lines) + "\n"
    else:
        text = json.dumps(app.openapi(), ensure_ascii=False, indent=args.indent) + "\n"

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"已写入 {out}（{len(text)} 字节）", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
