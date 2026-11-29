from urllib.parse import quote

import frappe
from frappe import _

from event_hive.utils import sponsors
from event_hive.utils.jinja import hive_when

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=" + quote("/exhibitor")
		raise frappe.Redirect
	context.no_cache = 1
	context.show_sidebar = True
	context.title = _("Exhibitor Leads")
	context.pairs = sponsors.exhibitor_events()
	for p in context.pairs:
		p.when = hive_when(p.starts_on, p.ends_on)
	context.page_data = {
		"pairs": [
			{"sponsor": p.sponsor, "event": p.event, "label": f"{p.sponsor} · {p.event_name}"}
			for p in context.pairs
		]
	}
	return context
