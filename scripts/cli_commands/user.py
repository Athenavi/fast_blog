"""用户管理：创建、列举、删除。"""

import sys
from pathlib import Path




def cmd_user(args):
    """用户管理"""
    action = args.action

    if action == "create":
        user_create(args)
    elif action == "list":
        user_list(args)
    elif action == "delete":
        user_delete(args)
    else:
        print(f"❌ Unknown user action: {action}")
        sys.exit(1)




def user_create(args):
    """创建用户"""
    username = args.username
    email = getattr(args, 'email', None) or ''
    password = getattr(args, 'password', None) or ''
    is_admin = getattr(args, 'admin', False)

    print(f"👤 Creating user: {username}")

    try:
        from shared.models.user import User
        from shared.utils.database.main import get_async_session_context
        import asyncio
        from datetime import datetime

        async def create_user():
            async with get_async_session_context() as db:
                # 检查用户名是否已存在
                from sqlalchemy import select
                result = await db.execute(select(User).where(User.username == username))
                existing_user = result.scalar_one_or_none()

                if existing_user:
                    print(f"❌ Username '{username}' already exists")
                    return False

                # 创建新用户（使用 Argon2 哈希，与应用登录一致）
                sys.path.insert(0, str(Path(__file__).parent.parent))
                from src.utils.security.password_validator import hash_password
                hashed_password = hash_password(password)

                new_user = User(
                    username=username,
                    email=email,
                    password=hashed_password,
                    is_active=True,
                    is_superuser=is_admin,
                    is_staff=is_admin,
                    date_joined=datetime.now(),
                    locale='zh_CN'
                )

                db.add(new_user)
                await db.commit()

                print(f"✅ User '{username}' created successfully")
                if is_admin:
                    print("   User has administrator privileges")
                return True

        asyncio.run(create_user())

    except Exception as e:
        print(f"❌ Error creating user: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)




def user_list(args):
    """列出用户"""
    try:
        from shared.models.user import User
        from shared.utils.database.main import get_async_session_context
        from sqlalchemy import select
        import asyncio

        async def list_users():
            async with get_async_session_context() as db:
                result = await db.execute(select(User).order_by(User.date_joined.desc()))
                users = result.scalars().all()

                print(f"👥 Users ({len(users)}):")
                print("=" * 80)

                if not users:
                    print("   No users found")
                    return

                print(f"   {'ID':<6} {'Username':<20} {'Email':<30} {'Role':<15} {'Joined'}")
                print("   " + "-" * 76)

                for user in users:
                    role = "Admin" if user.is_superuser else "User"
                    joined = user.date_joined.strftime('%Y-%m-%d') if user.date_joined else 'N/A'
                    print(f"   {user.id:<6} {user.username:<20} {user.email or 'N/A':<30} {role:<15} {joined}")

        asyncio.run(list_users())

    except Exception as e:
        print(f"❌ Error listing users: {e}")
        sys.exit(1)




def user_delete(args):
    """删除用户"""
    username = args.username
    print(f"🗑️  Deleting user: {username}")

    try:
        from shared.models.user import User
        from shared.utils.database.main import get_async_session_context
        from sqlalchemy import select
        import asyncio

        async def delete_user():
            async with get_async_session_context() as db:
                result = await db.execute(select(User).where(User.username == username))
                user = result.scalar_one_or_none()

                if not user:
                    print(f"❌ User '{username}' not found")
                    return False

                await db.delete(user)
                await db.commit()

                print(f"✅ User '{username}' deleted successfully")
                return True

        asyncio.run(delete_user())

    except Exception as e:
        print(f"❌ Error deleting user: {e}")
        sys.exit(1)
