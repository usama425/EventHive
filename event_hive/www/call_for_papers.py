import frappe
from frappe import _
from frappe.utils import cint, get_datetime, now_datetime

from event_hive.utils import cfp
from event_hive.utils.jinja import hive_when

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.show_sidebar = frappe.session.user != "Guest"
	context.title = _("Call for Papers")
	event = frappe.form_dict.get("event")
	context.event = None
	if event and frappe.db.exists("Hive Event", {"name": event, "published": 1}):
		context.event = frappe.get_cached_doc("Hive Event", event)
		context.when = hive_when(context.event.starts_on, context.event.ends_on)
		context.closed_reason = cfp.closed_reason(context.event)
		context.title = _("Call for Papers: {0}").format(context.event.event_name)
		context.tracks = frappe.get_all(
			"Hive Track", filters={"is_active": 1}, pluck="name", order_by="track_name asc"
		)
	else:
		context.open_calls = [
			frappe._dict(e, when=hive_when(e.starts_on, e.ends_on))
			for e in frappe.get_all(
				"Hive Event",
				filters={
					"published": 1,
					"accepting_proposals": 1,
					"status": ("not in", ("Cancelled", "Completed")),
				},
				fields=["name", "event_name", "starts_on", "ends_on", "proposal_deadline", "route"],
				order_by="starts_on asc",
			)
			if not e.proposal_deadline or get_datetime(e.proposal_deadline) > now_datetime()
		]
	context.user_email = None
	context.my_proposals = []
	if frappe.session.user != "Guest":
		context.user_email = frappe.db.get_value("User", frappe.session.user, "email") or frappe.session.user
		context.user_name = frappe.utils.get_fullname(frappe.session.user)
		context.my_proposals = cfp.proposals_of(context.user_email)
		for p in context.my_proposals:
			p.event_name = frappe.get_cached_value("Hive Event", p.event, "event_name")
	context.page_data = {"event": context.event.name if context.event else None}
	return context
