"""项目级命令：创建、开发服务器、构建、部署、信息、环境自检。"""

import subprocess
import sys
from pathlib import Path




def cmd_create(args):
    """创建新项目"""
    project_name = args.name
    template = args.template or "default"

    print(f"🚀 Creating new FastBlog project: {project_name}")
    print(f"   Template: {template}")

    # 创建项目目录
    project_dir = Path(project_name)
    if project_dir.exists():
        print(f"❌ Error: Directory '{project_name}' already exists")
        sys.exit(1)

    project_dir.mkdir(parents=True)

    # 复制模板文件 (简化版:创建基本结构)
    print("📁 Creating project structure...")

    # 创建基本目录
    (project_dir / "apps").mkdir()
    (project_dir / "config").mkdir()
    (project_dir / "plugins").mkdir()
    (project_dir / "themes").mkdir()

    # 创建基本文件
    env_example = project_dir / ".env.example"
    env_example.write_text("""# FastBlog Environment Configuration
SECRET_KEY=your-secret-key-here
DATABASE_URL=postgresql://user:password@localhost:5432/fastblog
REDIS_URL=redis://localhost:6379/0
CORS_ORIGINS=http://localhost:3000
""")

    readme = project_dir / "README.md"
    readme.write_text(f"""# {project_name}

A FastBlog powered blog site.

## Quick Start

1. Copy `.env.example` to `.env` and configure
2. Install dependencies: `pip install -r requirements.txt`
3. Run migrations: `python manage.py migrate`
4. Start server: `python main.py`

## Development

```bash
# Start development server
fastblog dev

# Generate code
fastblog generate model Article
fastblog generate plugin my-plugin
```
""")

    print(f"✅ Project '{project_name}' created successfully!")
    print("\n📝 Next steps:")
    print(f"   cd {project_name}")
    print("   cp .env.example .env")
    print("   # Edit .env with your configuration")
    print("   fastblog dev")




def cmd_dev(args):
    """启动开发服务器"""
    print("🚀 Starting FastBlog development server...")

    # 启动主应用
    try:
        import uvicorn
        uvicorn.run(
            "main:app",
            host=args.host or "0.0.0.0",
            port=int(args.port) or 9421,
            reload=True,
            log_level="info"
        )
    except ImportError:
        print("❌ uvicorn not installed. Install with: pip install uvicorn")
        sys.exit(1)




def cmd_build(args):
    """构建项目"""
    print("🔨 Building FastBlog...")

    # 前端构建
    frontend_dir = Path("frontend/web")
    if frontend_dir.exists():
        print("   Building frontend...")
        try:
            subprocess.run(["npm", "run", "build"], cwd=frontend_dir, check=True)
            print("   ✅ Frontend built successfully")
        except subprocess.CalledProcessError:
            print("   ❌ Frontend build failed")
            sys.exit(1)
    else:
        print("   ⚠️  Frontend directory not found")

    print("✅ Build complete!")




def cmd_deploy(args):
    """部署项目"""
    print("🚀 Deploying FastBlog...")
    print("⚠️  Deployment not fully implemented yet")
    print("   Please use Docker or manual deployment for now")
    print("\n📚 Docker deployment:")
    print("   docker-compose up -d")




def cmd_info(args):
    """显示项目信息"""
    print("📊 FastBlog Project Information")
    print("=" * 50)

    # 版本信息
    version_file = Path("version.txt")
    if version_file.exists():
        version = version_file.read_text().strip()
        print(f"Version: {version}")

    # Python 版本
    print(f"Python: {sys.version.split()[0]}")

    # 项目路径
    print(f"Project Root: {Path.cwd()}")

    # 插件数量
    plugins_dir = Path("plugins")
    if plugins_dir.exists():
        plugin_count = len([p for p in plugins_dir.iterdir() if p.is_dir()])
        print(f"Plugins: {plugin_count}")

    # 主题数量（主题作为 category=theme 的插件）
    themes_dir = Path("plugins")
    if themes_dir.exists():
        theme_count = len([
            p for p in themes_dir.iterdir()
            if p.is_dir() and (p / "metadata.json").exists()
        ])
        # 更精确的统计需要加载插件系统，这里只做简单估算
        print(f"Potential Themes: {theme_count} (in plugins/)")




def cmd_doctor(args):
    """检查环境配置"""
    print("🔍 Checking environment...")
    print("=" * 50)

    issues = []

    # 检查 Python 版本
    if sys.version_info < (3, 8):
        issues.append("Python version should be >= 3.8")
    else:
        print(f"✅ Python {sys.version_info.major}.{sys.version_info.minor}")

    # 检查 .env 文件
    env_file = Path(".env")
    if not env_file.exists():
        issues.append(".env file not found. Copy from .env.example")
        issues.append("OR ：open 前端地址/install to setup init sys")
    else:
        print("✅ .env file exists")

    # 检查依赖
    try:
        import fastapi
        print(f"✅ FastAPI {fastapi.__version__}")
    except ImportError:
        issues.append("FastAPI not installed")

    # 检查数据库连接
    print("\n" + "=" * 50)
    if issues:
        print(f"❌ Found {len(issues)} issue(s):")
        for issue in issues:
            print(f"   - {issue}")
        sys.exit(1)
    else:
        print("✅ All checks passed!")
