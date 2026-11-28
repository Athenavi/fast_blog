"""代码生成：插件 / 主题 / API 端点（模型请手写 shared/models 并跑 alembic）。"""

import sys
from pathlib import Path


def cmd_generate(args):
    """生成代码"""
    gen_type = args.type

    if gen_type == "model":
        # 原 `generate_model` 是空壳：只打印"请在 apps/<app>/models.py 创建模型"，
        # 而 `apps/` 目录随 Django 残留清理早已删除，那个生成器（scripts/generate_routes.py）
        # 的输入 config/routes.yaml 也不存在。这里给出当前真实的建模流程。
        print("❌ 不再提供模型脚手架生成")
        print("   当前流程：手写 shared/models/<域>/<模型>.py → 在 config/models.yaml 登记")
        print("            → python -m alembic revision --autogenerate -m '<说明>'")
        sys.exit(1)
    elif gen_type == "plugin":
        generate_plugin(args)
    elif gen_type == "theme":
        generate_theme(args)
    elif gen_type == "api":
        generate_api_endpoint(args)
    else:
        print(f"❌ Unknown generation type: {gen_type}")
        sys.exit(1)




def generate_plugin(args):
    """生成插件"""
    plugin_name = args.name
    description = getattr(args, 'description', '') or ''
    author = getattr(args, 'author', '') or ''

    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))

    from scripts.scaffold_generator import generate_plugin as gen_plugin
    gen_plugin(plugin_name, description, author)




def generate_theme(args):
    """生成主题"""
    theme_name = args.name
    description = getattr(args, 'description', '') or ''
    author = getattr(args, 'author', '') or ''

    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))

    from scripts.scaffold_generator import generate_theme as gen_theme
    gen_theme(theme_name, description, author)




def generate_api_endpoint(args):
    """生成 API 端点"""
    endpoint_name = args.name
    description = getattr(args, 'description', '') or ''

    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))

    from scripts.scaffold_generator import generate_api as gen_api
    gen_api(endpoint_name, description)
