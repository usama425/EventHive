# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Talk proposals ranked by their weighted score: the average, pulled towards the mean of all proposals when
there are few reviews, so a single enthusiastic review does not top the list."""

import frappe
from frappe import _

from event_hive.utils.permissions import event_condition


def execute(filters=None):
	filters = frappe._dict(filters or {})
	condition = "and p.event = %(event)s" if filters.event else ""
	if filters.status:
		condition += " and p.status = %(status)s"
	if filters.track:
		condition += " and p.track = %(track)s"
	data = frappe.db.sql(
		f"""select p.name as proposal, p.title, p.event, p.session_type, p.track, p.level, p.duration, p.status,
			p.review_count, p.average_score, p.weighted_score, p.submitted_on
		from `tabHive Talk Proposal` p where p.status != 'Withdrawn' {condition}{event_condition("p.event")}
		order by p.weighted_score desc, p.review_count desc, p.submitted_on asc""",
		filters,
		as_dict=True,
	)
	for rank, row in enumerate(data, start=1):
		row["rank"] = rank if row.review_count else None
	columns = [
		{"label": _("Rank"), "fieldname": "rank", "fieldtype": "Int", "width": 60},
		{
			"label": _("Proposal"),
			"fieldname": "proposal",
			"fieldtype": "Link",
			"options": "Hive Talk Proposal",
			"width": 130,
		},
		{"label": _("Title"), "fieldname": "title", "fieldtype": "Data", "width": 260},
		{"label": _("Format"), "fieldname": "session_type", "fieldtype": "Data", "width": 110},
		{
			"label": _("Track"),
			"fieldname": "track",
			"fieldtype": "Link",
			"options": "Hive Track",
			"width": 120,
		},
		{"label": _("Level"), "fieldname": "level", "fieldtype": "Data", "width": 100},
		{"label": _("Minutes"), "fieldname": "duration", "fieldtype": "Int", "width": 80},
		{"label": _("Reviews"), "fieldname": "review_count", "fieldtype": "Int", "width": 80},
		{
			"label": _("Average"),
			"fieldname": "average_score",
			"fieldtype": "Float",
			"precision": 2,
			"width": 80,
		},
		{
			"label": _("Weighted"),
			"fieldname": "weighted_score",
			"fieldtype": "Float",
			"precision": 2,
			"width": 90,
		},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
	]
	return columns, data
