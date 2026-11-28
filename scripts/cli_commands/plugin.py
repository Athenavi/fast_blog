"""插件管理：安装、卸载、列举、启用、禁用。"""

import sys




def cmd_plugin(args):
    """插件管理"""
    action = args.action

    if action == "install":
        plugin_install(args)
    elif action == "uninstall":
        plugin_uninstall(args)
    elif action == "list":
        plugin_list(args)
    elif action == "enable":
        plugin_enable(args)
    elif action == "disable":
        plugin_disable(args)
    else:
        print(f"❌ Unknown plugin action: {action}")
        sys.exit(1)




def plugin_install(args):
    """安装插件"""
    slug = args.slug
    print(f"📦 Installing plugin: {slug}")

    try:
        from shared.services.plugin_manager import PluginManager
        manager = PluginManager()

        # 检查插件是否已存在
        if manager.is_plugin_installed(slug):
            print(f"⚠️  Plugin '{slug}' is already installed")
            return

        # 安装插件
        success = manager.install_plugin(slug)

        if success:
            print(f"✅ Plugin '{slug}' installed successfully")
            print(f"   Run 'python scripts/cli.py plugin enable {slug}' to activate it")
        else:
            print(f"❌ Failed to install plugin '{slug}'")
            sys.exit(1)

    except Exception as e:
        print(f"❌ Error installing plugin: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)




def plugin_uninstall(args):
    """卸载插件"""
    slug = args.slug
    print(f"🗑️  Uninstalling plugin: {slug}")

    try:
        from shared.services.plugin_manager import PluginManager
        manager = PluginManager()

        success = manager.uninstall_plugin(slug)

        if success:
            print(f"✅ Plugin '{slug}' uninstalled successfully")
        else:
            print(f"❌ Failed to uninstall plugin '{slug}'")
            sys.exit(1)

    except Exception as e:
        print(f"❌ Error uninstalling plugin: {e}")
        sys.exit(1)




def plugin_list(args):
    """列出插件"""
    show_active = getattr(args, 'active', False)

    try:
        from shared.services.plugin_manager import PluginManager
        manager = PluginManager()

        if show_active:
            plugins = manager.get_active_plugins()
            print(f"🔌 Active Plugins ({len(plugins)}):")
        else:
            plugins = manager.get_installed_plugins()
            print(f"🔌 Installed Plugins ({len(plugins)}):")

        print("=" * 60)

        if not plugins:
            print("   No plugins found")
            return

        for plugin in plugins:
            status = "✅" if plugin.get('is_active') else "⭕"
            version = plugin.get('version', 'N/A')
            description = plugin.get('description', '')[:50]
            print(f"   {status} {plugin['slug']} v{version}")
            if description:
                print(f"      {description}")

    except Exception as e:
        print(f"❌ Error listing plugins: {e}")
        sys.exit(1)




def plugin_enable(args):
    """启用插件"""
    slug = args.slug
    print(f"✅ Enabling plugin: {slug}")

    try:
        from shared.services.plugin_manager import PluginManager
        manager = PluginManager()

        success = manager.activate_plugin(slug)

        if success:
            print(f"✅ Plugin '{slug}' enabled successfully")
        else:
            print(f"❌ Failed to enable plugin '{slug}'")
            sys.exit(1)

    except Exception as e:
        print(f"❌ Error enabling plugin: {e}")
        sys.exit(1)




def plugin_disable(args):
    """禁用插件"""
    slug = args.slug
    print(f"⭕ Disabling plugin: {slug}")

    try:
        from shared.services.plugin_manager import PluginManager
        manager = PluginManager()

        success = manager.deactivate_plugin(slug)

        if success:
            print(f"✅ Plugin '{slug}' disabled successfully")
        else:
            print(f"❌ Failed to disable plugin '{slug}'")
            sys.exit(1)

    except Exception as e:
        print(f"❌ Error disabling plugin: {e}")
        sys.exit(1)
