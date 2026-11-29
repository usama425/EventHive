from urllib.parse import quote

import frappe
from frappe import _

from event_hive.utils.website import my_tickets

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=" + quote("/my-tickets")
		raise frappe.Redirect
	context.no_cache = 1
	context.show_sidebar = True
	context.title = _("My Tickets")
	context.update(my_tickets(frappe.session.user))
	return context
