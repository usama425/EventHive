# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Sessions with their seats, attendance and the ratings attendees gave them."""

import frappe
from frappe import _
from frappe.utils import flt

from event_hive.utils.agenda import speakers_by_session
from event_hive.utils.jinja import hive_time
from event_hive.utils.permissions import event_condition


def execute(filters=None):
	filters = frappe._dict(filters or {})
	condition = "and s.event = %(event)s" if filters.event else ""
	if filters.track:
		condition += " and s.track = %(track)s"
	data = frappe.db.sql(
		f"""select s.name as session, s.title, s.event, s.session_type, s.track, s.session_date, s.start_time, s.end_time,
			s.room, s.requires_booking, s.capacity, s.booked, s.checked_in, s.average_rating, s.ratings
		from `tabHive Session` s where s.status = 'Scheduled' {condition}{event_condition("s.event")}
		order by s.average_rating desc, s.ratings desc, s.starts_at asc""",
		filters,
		as_dict=True,
	)
	speakers = speakers_by_session([d.session for d in data])
	for d in data:
		d.speakers = ", ".join(sp.speaker_name for sp in speakers.get(d.session, []))
		d.time = f"{hive_time(d.pop('start_time'))}–{hive_time(d.pop('end_time'))}"
		d.room = frappe.get_cached_value("Hive Room", d.room, "room_name") if d.room else ""
		d.fill = round(100 * d.booked / d.capacity, 1) if d.requires_booking and d.capacity else None
	columns = [
		{
			"label": _("Session"),
			"fieldname": "session",
			"fieldtype": "Link",
			"options": "Hive Session",
			"width": 130,
		},
		{"label": _("Title"), "fieldname": "title", "fieldtype": "Data", "width": 240},
		{"label": _("Speakers"), "fieldname": "speakers", "fieldtype": "Data", "width": 180},
		{"label": _("Type"), "fieldname": "session_type", "fieldtype": "Data", "width": 100},
		{
			"label": _("Track"),
			"fieldname": "track",
			"fieldtype": "Link",
			"options": "Hive Track",
			"width": 120,
		},
		{"label": _("Date"), "fieldname": "session_date", "fieldtype": "Date", "width": 100},
		{"label": _("Time"), "fieldname": "time", "fieldtype": "Data", "width": 100},
		{"label": _("Room"), "fieldname": "room", "fieldtype": "Data", "width": 110},
		{"label": _("Seats Booked"), "fieldname": "booked", "fieldtype": "Int", "width": 100},
		{"label": _("Seats Filled"), "fieldname": "fill", "fieldtype": "Percent", "width": 100},
		{"label": _("Checked In"), "fieldname": "checked_in", "fieldtype": "Int", "width": 100},
		{
			"label": _("Rating"),
			"fieldname": "average_rating",
			"fieldtype": "Float",
			"precision": 2,
			"width": 80,
		},
		{"label": _("Ratings"), "fieldname": "ratings", "fieldtype": "Int", "width": 80},
	]
	rated = [d for d in data if flt(d.average_rating)][:10]
	chart = (
		{
			"data": {
				"labels": [d.title[:30] for d in rated],
				"datasets": [{"name": _("Rating"), "values": [flt(d.average_rating) for d in rated]}],
			},
			"type": "bar",
			"colors": ["#7c3aed"],
		}
		if rated
		else None
	)
	return columns, data, None, chart
