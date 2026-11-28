"""主题管理：列举、激活、停用。"""

import sys




def cmd_theme(args):
    """主题管理"""
    action = args.action

    if action == "list":
        theme_list(args)
    elif action == "activate":
        theme_activate(args)
    elif action == "deactivate":
        theme_deactivate(args)
    else:
        print(f"❌ Unknown theme action: {action}")
        sys.exit(1)




def theme_list(args):
    """列出主题"""
    try:
        from shared.services.plugins.plugin_manager.core import plugin_manager

        # 加载所有插件
        plugin_manager.load_all_plugins()

        themes = [p for p in plugin_manager.plugins.values() if hasattr(p, 'manifest') and p.manifest and p.manifest.category == 'theme']

        print(f"🎨 Installed Themes ({len(themes)}):")
        print("=" * 60)

        if not themes:
            print("   No themes found")
            return

        for theme in themes:
            is_active = theme.active
            status = "✅" if is_active else "⭕"
            version = theme.version
            description = theme.description[:50] if theme.description else ''
            print(f"   {status} {theme.slug} v{version}")
            if description:
                print(f"      {description}")

    except Exception as e:
        print(f"❌ Error listing themes: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)




def theme_activate(args):
    """激活主题"""
    slug = args.slug
    print(f"🎨 Activating theme: {slug}")

    try:
        from shared.services.plugins.plugin_manager.core import plugin_manager

        # 确保插件已加载
        plugin_manager.load_all_plugins()
        plugin_manager.load_plugin(slug)

        success = plugin_manager.activate_plugin(slug)

        if success:
            print(f"✅ Theme '{slug}' activated successfully")
        else:
            print(f"❌ Failed to activate theme '{slug}'")
            sys.exit(1)

    except Exception as e:
        print(f"❌ Error activating theme: {e}")
        sys.exit(1)




def theme_deactivate(args):
    """停用当前主题（切换到 default 主题）"""
    print("⭕ Switching to default theme")

    try:
        from shared.services.plugins.plugin_manager.core import plugin_manager

        # 确保插件已加载
        plugin_manager.load_all_plugins()

        success = plugin_manager.activate_plugin('fastblog-default')

        if success:
            print("✅ Switched to default theme")
        else:
            print("❌ Failed to switch theme")
            sys.exit(1)

    except Exception as e:
        print(f"❌ Error deactivating theme: {e}")
        sys.exit(1)
