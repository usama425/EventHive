# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Attendance by ticket type (who came, who didn't), with the arrivals by hour."""

import frappe
from frappe import _
from frappe.utils import cint

from event_hive.utils.permissions import require_event_access


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.event:
		return [], []
	require_event_access(filters.event)
	data = frappe.db.sql(
		"""select tt.ticket_name as ticket_type, count(*) as expected, sum(t.checked_in) as checked_in,
			sum(case when t.check_ins > 1 then 1 else 0 end) as came_back, sum(t.badge_printed) as badges
		from `tabHive Ticket` t left join `tabHive Ticket Type` tt on tt.name = t.ticket_type
		where t.event = %(event)s and t.status = 'Valid' group by t.ticket_type order by tt.sort_order""",
		filters,
		as_dict=True,
	)
	for row in data:
		row.checked_in = cint(row.checked_in)
		row.no_show = row.expected - row.checked_in
		row.attendance = round(100 * row.checked_in / row.expected, 1) if row.expected else 0
	refused = frappe.db.sql(
		"""select reason, count(*) as count from `tabHive Check In` where event = %(event)s and result = 'Rejected'
		group by reason order by count desc""",
		filters,
		as_dict=True,
	)
	hours = frappe.db.sql(
		"""select date_format(scanned_at, '%%a %%H:00') as hour, min(scanned_at) as first, count(*) as admitted
		from `tabHive Check In` where event = %(event)s and result = 'Admitted' and ifnull(session, '') = ''
		group by hour order by first""",
		filters,
		as_dict=True,
	)
	columns = [
		{"label": _("Ticket Type"), "fieldname": "ticket_type", "fieldtype": "Data", "width": 180},
		{"label": _("Tickets"), "fieldname": "expected", "fieldtype": "Int", "width": 90},
		{"label": _("Checked In"), "fieldname": "checked_in", "fieldtype": "Int", "width": 100},
		{"label": _("No-shows"), "fieldname": "no_show", "fieldtype": "Int", "width": 90},
		{"label": _("Attendance"), "fieldname": "attendance", "fieldtype": "Percent", "width": 100},
		{"label": _("Came Back In"), "fieldname": "came_back", "fieldtype": "Int", "width": 110},
		{"label": _("Badges Printed"), "fieldname": "badges", "fieldtype": "Int", "width": 110},
	]
	chart = (
		{
			"data": {
				"labels": [h.hour for h in hours],
				"datasets": [{"name": _("Arrivals"), "values": [h.admitted for h in hours]}],
			},
			"type": "bar",
			"colors": ["#0891b2"],
		}
		if hours
		else None
	)
	expected = sum(r.expected for r in data)
	came = sum(r.checked_in for r in data)
	summary = [
		{"label": _("Checked In"), "value": f"{came} / {expected}", "indicator": "Green"},
		{
			"label": _("Attendance"),
			"value": f"{round(100 * came / expected, 1) if expected else 0}%",
			"indicator": "Blue",
		},
		{"label": _("Refused at the Door"), "value": sum(r.count for r in refused), "indicator": "Red"},
	]
	message = ""
	if refused:
		message = (
			"<b>"
			+ _("Refused scans")
			+ "</b>: "
			+ ", ".join(f"{frappe.utils.escape_html(r.reason or '')} ({r.count})" for r in refused[:5])
		)
	return columns, data, message, chart, summary
