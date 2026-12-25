from netbox.plugins import PluginMenuItem

menu_items = (
    PluginMenuItem(
        link="plugins:netbox_annual_report:manage",
        link_text="年度报告管理",
        permissions=["netbox_annual_report.manage_edition"],
    ),
)
