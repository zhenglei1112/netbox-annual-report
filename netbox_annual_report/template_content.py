from netbox.plugins import PluginTemplateExtension


class Entry(PluginTemplateExtension):
    def head(self):
        req = self.context["request"]
        if not req.user.is_authenticated or "netbox_annual_report" in getattr(
            req.resolver_match, "namespaces", []
        ):
            return ""
        return self.render("netbox_annual_report/entry.html")


template_extensions = [Entry]
