# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Everyone with a ticket for an event, with one column per registration question."""

import frappe
from frappe import _
from frappe.utils import cint

from event_hive.utils.events import questions_of
from event_hive.utils.permissions import require_event_access
from event_hive.utils.registrations import answers_of


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.event:
		return [], []
	require_event_access(filters.event)
	questions = questions_of(filters.event, "Each Attendee")
	conditions = ["t.event = %(event)s"]
	if filters.ticket_type:
		conditions.append("t.ticket_type = %(ticket_type)s")
	if filters.status:
		conditions.append("t.status = %(status)s")
	if filters.checked_in in ("Yes", "No"):
		conditions.append("t.checked_in = %s" % (1 if filters.checked_in == "Yes" else 0))
	rows = frappe.db.sql(
		f"""select t.name as ticket, t.ticket_code, t.attendee_name, t.attendee_email, t.company, t.job_title,
			tt.ticket_name, t.status, t.checked_in, t.first_check_in, t.registration, r.buyer_name, t.answers,
			t.badge_printed
		from `tabHive Ticket` t
		left join `tabHive Ticket Type` tt on tt.name = t.ticket_type
		left join `tabHive Registration` r on r.name = t.registration
		where {" and ".join(conditions)}
		order by t.attendee_name""",
		filters,
		as_dict=True,
	)
	for row in rows:
		answers = answers_of(row.pop("answers"))
		for q in questions:
			value = answers.get(q.key)
			row[q.key] = (_("Yes") if cint(value) else "") if q.question_type == "Check" else value
	columns = [
		{
			"label": _("Ticket"),
			"fieldname": "ticket",
			"fieldtype": "Link",
			"options": "Hive Ticket",
			"width": 130,
		},
		{"label": _("Code"), "fieldname": "ticket_code", "fieldtype": "Data", "width": 120},
		{"label": _("Attendee"), "fieldname": "attendee_name", "fieldtype": "Data", "width": 170},
		{"label": _("Email"), "fieldname": "attendee_email", "fieldtype": "Data", "width": 190},
		{"label": _("Company"), "fieldname": "company", "fieldtype": "Data", "width": 140},
		{"label": _("Job Title"), "fieldname": "job_title", "fieldtype": "Data", "width": 130},
		{"label": _("Ticket Type"), "fieldname": "ticket_name", "fieldtype": "Data", "width": 120},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 80},
		{"label": _("Checked In"), "fieldname": "checked_in", "fieldtype": "Check", "width": 90},
		{"label": _("First Check-in"), "fieldname": "first_check_in", "fieldtype": "Datetime", "width": 150},
		{"label": _("Badge Printed"), "fieldname": "badge_printed", "fieldtype": "Check", "width": 90},
		{
			"label": _("Booking"),
			"fieldname": "registration",
			"fieldtype": "Link",
			"options": "Hive Registration",
			"width": 130,
		},
		{"label": _("Booked By"), "fieldname": "buyer_name", "fieldtype": "Data", "width": 150},
	]
	columns += [{"label": q.label, "fieldname": q.key, "fieldtype": "Data", "width": 140} for q in questions]
	return columns, rows
