import frappe
from frappe import _

from event_hive.utils.website import checkout_context

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.update(checkout_context(frappe.form_dict))
	context.title = _("Book: {0}").format(context.event.event_name)
	context.page_data = {
		"event": context.event.name,
		"selection": [{"name": s["name"], "quantity": s["quantity"]} for s in context.selection],
		"code": context.code,
		"offer": {"name": context.offer.name, "key": frappe.form_dict.get("key")} if context.offer else None,
		"each_ticket": bool(context.each_ticket),
		"pay_online": context.pay_online,
		"pay_offline": context.pay_offline,
	}
	return context
