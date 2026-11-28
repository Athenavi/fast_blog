"""缓存管理：清空、统计。"""

import sys
from pathlib import Path




def cmd_cache(args):
    """缓存管理"""
    action = args.action

    if action == "clear":
        cache_clear(args)
    elif action == "stats":
        cache_stats(args)
    else:
        print(f"❌ Unknown cache action: {action}")
        sys.exit(1)




def cache_clear(args):
    """清除缓存"""
    print("🧹 Clearing cache...")

    try:
        # 清除各种缓存目录
        cache_dirs = [
            Path("storage/cache"),
            Path("__pycache__"),
        ]

        cleared_count = 0
        for cache_dir in cache_dirs:
            if cache_dir.exists():
                import shutil
                for item in cache_dir.glob("*"):
                    if item.is_dir():
                        shutil.rmtree(item)
                        cleared_count += 1
                    elif item.is_file():
                        item.unlink()
                        cleared_count += 1

        print(f"✅ Cache cleared ({cleared_count} items removed)")

    except Exception as e:
        print(f"❌ Error clearing cache: {e}")
        sys.exit(1)




def cache_stats(args):
    """显示缓存统计"""
    print("📊 Cache Statistics")
    print("=" * 50)

    try:
        cache_dir = Path("storage/cache")
        if cache_dir.exists():
            total_size = sum(f.stat().st_size for f in cache_dir.rglob('*') if f.is_file())
            file_count = len(list(cache_dir.rglob('*')))

            print(f"   Cache Directory: {cache_dir}")
            print(f"   Total Files: {file_count}")
            print(f"   Total Size: {total_size / 1024:.2f} KB")
        else:
            print("   Cache directory not found")

    except Exception as e:
        print(f"❌ Error getting cache stats: {e}")
