import frappe
from frappe import _

from event_hive.utils.website import booking_context

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.show_sidebar = frappe.session.user != "Guest"
	context.update(booking_context(frappe.form_dict))
	if context.mode == "verify":
		context.title = _("Verify a Certificate")
	elif context.mode == "ticket":
		context.title = _("Your Ticket: {0}").format(context.event.event_name)
	else:
		context.title = _("Booking {0}").format(context.doc.name)
	context.page_data = {
		"mode": context.mode,
		"ref": context.doc.name if context.get("doc") else None,
		"ticket": context.ticket.name if context.get("ticket") else None,
		"key": context.get("key"),
	}
	return context
