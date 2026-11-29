# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Leads each sponsor's booth staff scanned, by how interested the visitors were."""

import frappe
from frappe import _
from frappe.utils import cint

from event_hive.utils.permissions import event_condition


def execute(filters=None):
	filters = frappe._dict(filters or {})
	condition = "and l.event = %(event)s" if filters.event else ""
	if filters.sponsor:
		condition += " and l.sponsor = %(sponsor)s"
	data = frappe.db.sql(
		f"""select l.sponsor, l.event, count(*) as leads,
			sum(case when l.rating = 'Hot' then 1 else 0 end) as hot,
			sum(case when l.rating = 'Warm' then 1 else 0 end) as warm,
			sum(case when l.rating = 'Cold' then 1 else 0 end) as cold,
			sum(l.follow_up) as follow_up, count(distinct l.scanned_by) as staff, max(l.scanned_on) as last_scan
		from `tabHive Lead` l where 1=1 {condition}{event_condition("l.event")}
		group by l.sponsor, l.event order by leads desc""",
		filters,
		as_dict=True,
	)
	for row in data:
		row.follow_up = cint(row.follow_up)
	columns = [
		{
			"label": _("Sponsor"),
			"fieldname": "sponsor",
			"fieldtype": "Link",
			"options": "Hive Sponsor",
			"width": 180,
		},
		{
			"label": _("Event"),
			"fieldname": "event",
			"fieldtype": "Link",
			"options": "Hive Event",
			"width": 120,
		},
		{"label": _("Leads"), "fieldname": "leads", "fieldtype": "Int", "width": 80},
		{"label": _("Hot"), "fieldname": "hot", "fieldtype": "Int", "width": 70},
		{"label": _("Warm"), "fieldname": "warm", "fieldtype": "Int", "width": 70},
		{"label": _("Cold"), "fieldname": "cold", "fieldtype": "Int", "width": 70},
		{"label": _("To Follow Up"), "fieldname": "follow_up", "fieldtype": "Int", "width": 100},
		{"label": _("Booth Staff"), "fieldname": "staff", "fieldtype": "Int", "width": 100},
		{"label": _("Last Scan"), "fieldname": "last_scan", "fieldtype": "Datetime", "width": 150},
	]
	return columns, data
