#!/usr/bin/env python3
"""FastBlog CLI - 命令行工具

提供便捷的项目管理、代码生成、部署等功能

用法:
    python scripts/cli.py <command> [options]

命令:
    create          创建新项目
    generate        生成代码(plugin, theme, api)
    dev             启动开发服务器
    build           构建项目
    deploy          部署项目
    info            显示项目信息
    doctor          检查环境配置
    plugin          插件管理 (install, uninstall, list, enable, disable)
    theme           主题管理 (list, activate, deactivate)
    user            用户管理 (create, list, delete)
    db              数据库管理 (backup, restore, migrate)
    cache           缓存管理 (clear, stats)"""


import argparse
import sys
from pathlib import Path

# 以 `python scripts/cli.py` 运行时 sys.path[0] 是 scripts/ 而不是项目根，
# 于是 `import scripts.cli_commands.*` 解析不到（scripts 没有 __init__.py，是 namespace package，
# 只有项目根在 sys.path 上时才可发现）。这里显式补上，两种调用方式都能工作：
# `python scripts/cli.py <cmd>`（Makefile 用这个）与 `python -m scripts.cli <cmd>`。
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.cli_commands.project import (cmd_create, cmd_dev, cmd_build, cmd_deploy, cmd_info, cmd_doctor)
from scripts.cli_commands.generate import (cmd_generate)
from scripts.cli_commands.plugin import (cmd_plugin)
from scripts.cli_commands.theme import (cmd_theme)
from scripts.cli_commands.user import (cmd_user)
from scripts.cli_commands.db import (cmd_db)
from scripts.cli_commands.cache import (cmd_cache)




def main():
    """主入口"""
    parser = argparse.ArgumentParser(
        prog='fastblog',
        description='FastBlog CLI - Command Line Tool',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/cli.py create my-blog
  python scripts/cli.py generate plugin "SEO Optimizer"
  python scripts/cli.py dev --port 8000
  python scripts/cli.py doctor
  python scripts/cli.py plugin list
  python scripts/cli.py theme activate modern-minimal
  python scripts/cli.py user create admin --admin
  python scripts/cli.py db backup
  python scripts/cli.py cache clear
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Command to run')

    # create 命令
    create_parser = subparsers.add_parser('create', help='Create new project')
    create_parser.add_argument('name', help='Project name')
    create_parser.add_argument('--template', '-t', default='default', help='Template to use')

    # generate 命令
    gen_parser = subparsers.add_parser('generate', aliases=['gen'], help='Generate code')
    gen_parser.add_argument('type', choices=['model', 'plugin', 'theme', 'api'], help='Type to generate')
    gen_parser.add_argument('name', help='Name')
    gen_parser.add_argument('--app', '-a', help='App name (for models)')
    gen_parser.add_argument('--description', '-d', default='', help='Description')
    gen_parser.add_argument('--author', default='', help='Author name')

    # dev 命令
    dev_parser = subparsers.add_parser('dev', help='Start development server')
    dev_parser.add_argument('--host', default='0.0.0.0', help='Host')
    dev_parser.add_argument('--port', '-p', default='9421', help='Port')

    # build 命令
    subparsers.add_parser('build', help='Build project')

    # deploy 命令
    subparsers.add_parser('deploy', help='Deploy project')

    # info 命令
    subparsers.add_parser('info', help='Show project information')

    # doctor 命令
    subparsers.add_parser('doctor', help='Check environment')

    # plugin 命令
    plugin_parser = subparsers.add_parser('plugin', help='Plugin management')
    plugin_subparsers = plugin_parser.add_subparsers(dest='action', help='Plugin action')

    plugin_install_parser = plugin_subparsers.add_parser('install', help='Install plugin')
    plugin_install_parser.add_argument('slug', help='Plugin slug')

    plugin_uninstall_parser = plugin_subparsers.add_parser('uninstall', help='Uninstall plugin')
    plugin_uninstall_parser.add_argument('slug', help='Plugin slug')

    plugin_list_parser = plugin_subparsers.add_parser('list', help='List plugins')
    plugin_list_parser.add_argument('--active', '-a', action='store_true', help='Show only active plugins')

    plugin_enable_parser = plugin_subparsers.add_parser('enable', help='Enable plugin')
    plugin_enable_parser.add_argument('slug', help='Plugin slug')

    plugin_disable_parser = plugin_subparsers.add_parser('disable', help='Disable plugin')
    plugin_disable_parser.add_argument('slug', help='Plugin slug')

    # theme 命令
    theme_parser = subparsers.add_parser('theme', help='Theme management')
    theme_subparsers = theme_parser.add_subparsers(dest='action', help='Theme action')

    theme_list_parser = theme_subparsers.add_parser('list', help='List themes')

    theme_activate_parser = theme_subparsers.add_parser('activate', help='Activate theme')
    theme_activate_parser.add_argument('slug', help='Theme slug')

    theme_deactivate_parser = theme_subparsers.add_parser('deactivate', help='Deactivate theme')

    # user 命令
    user_parser = subparsers.add_parser('user', help='User management')
    user_subparsers = user_parser.add_subparsers(dest='action', help='User action')

    user_create_parser = user_subparsers.add_parser('create', help='Create user')
    user_create_parser.add_argument('username', help='Username')
    user_create_parser.add_argument('--email', '-e', default='', help='Email')
    user_create_parser.add_argument('--password', '-p', default='', help='Password')
    user_create_parser.add_argument('--admin', '-a', action='store_true', help='Create as admin')

    user_list_parser = user_subparsers.add_parser('list', help='List users')

    user_delete_parser = user_subparsers.add_parser('delete', help='Delete user')
    user_delete_parser.add_argument('username', help='Username')

    # db 命令
    db_parser = subparsers.add_parser('db', help='Database management')
    db_subparsers = db_parser.add_subparsers(dest='action', help='Database action')

    db_backup_parser = db_subparsers.add_parser('backup', help='Backup database')

    db_restore_parser = db_subparsers.add_parser('restore', help='Restore database')
    db_restore_parser.add_argument('file', help='Backup file path')

    db_migrate_parser = db_subparsers.add_parser('migrate', help='Run migrations')

    # cache 命令
    cache_parser = subparsers.add_parser('cache', help='Cache management')
    cache_subparsers = cache_parser.add_subparsers(dest='action', help='Cache action')

    cache_clear_parser = cache_subparsers.add_parser('clear', help='Clear cache')

    cache_stats_parser = cache_subparsers.add_parser('stats', help='Show cache stats')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # 路由到对应的命令处理函数
    commands = {
        'create': cmd_create,
        'generate': cmd_generate,
        'gen': cmd_generate,
        'dev': cmd_dev,
        'build': cmd_build,
        'deploy': cmd_deploy,
        'info': cmd_info,
        'doctor': cmd_doctor,
        'plugin': cmd_plugin,
        'theme': cmd_theme,
        'user': cmd_user,
        'db': cmd_db,
        'cache': cmd_cache,
    }

    handler = commands.get(args.command)
    if handler:
        handler(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
