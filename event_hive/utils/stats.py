"""Figures kept on records for lists, forms and dashboards: an event's results, an attendee's history,
session and speaker ratings, and what each sponsor has spent. Always recounted from the source records."""

import frappe
from frappe.utils import cint, flt

from event_hive.utils import calculations as calc


def refresh_event(event: str | None):
	if not event or not frappe.db.exists("Hive Event", event):
		return
	sums = dict(
		frappe.db.sql(
			"""select payment_type, sum(amount) from `tabHive Payment`
			where event = %s and against_doctype = 'Hive Registration' and docstatus = 1
			group by payment_type""",
			event,
		)
	)
	sponsorship = frappe.db.sql(
		"select sum(total) from `tabHive Sponsorship` where event = %s and status = 'Confirmed'", event
	)[0][0]
	feedback = frappe.get_all(
		"Hive Feedback", filters={"event": event}, fields=["overall_rating", "recommend_score"]
	)
	ratings = [cint(f.overall_rating) for f in feedback if cint(f.overall_rating)]
	frappe.db.set_value(
		"Hive Event",
		event,
		{
			"tickets_sold": frappe.db.count("Hive Ticket", {"event": event, "status": "Valid"}),
			"checked_in_count": frappe.db.count(
				"Hive Ticket", {"event": event, "status": "Valid", "checked_in": 1}
			),
			"ticket_revenue": calc.money(flt(sums.get("Receive")) - flt(sums.get("Refund"))),
			"sponsorship_revenue": calc.money(sponsorship),
			"average_rating": round(sum(ratings) / len(ratings), 2) if ratings else 0,
			"nps": calc.net_promoter_score([f.recommend_score for f in feedback]) or 0,
		},
		update_modified=False,
	)


def refresh_attendee(attendee: str | None):
	if not attendee or not frappe.db.exists("Hive Attendee", attendee):
		return
	rows = frappe.db.sql(
		"""select t.event, t.checked_in from `tabHive Ticket` t
		inner join `tabHive Event` e on e.name = t.event
		where t.attendee = %s and t.status = 'Valid' order by e.starts_on asc""",
		attendee,
		as_dict=True,
	)
	frappe.db.set_value(
		"Hive Attendee",
		attendee,
		{
			"tickets_count": len(rows),
			"events_attended": len({r.event for r in rows if cint(r.checked_in)}),
			"first_event": rows[0].event if rows else None,
			"last_event": rows[-1].event if rows else None,
		},
		update_modified=False,
	)


def refresh_session(session: str | None):
	if not session or not frappe.db.exists("Hive Session", session):
		return
	booked = frappe.db.count(
		"Hive Session Booking", {"session": session, "status": ("in", ("Booked", "Attended"))}
	)
	checked_in = frappe.db.sql(
		"""select count(distinct ticket) from `tabHive Check In`
		where session = %s and result = 'Admitted'""",
		session,
	)[0][0]
	ratings = [
		cint(r)
		for r in frappe.get_all(
			"Hive Feedback Session", filters={"session": session, "rating": (">", 0)}, pluck="rating"
		)
	]
	frappe.db.set_value(
		"Hive Session",
		session,
		{
			"booked": booked,
			"checked_in": cint(checked_in),
			"average_rating": round(sum(ratings) / len(ratings), 2) if ratings else 0,
			"ratings": len(ratings),
		},
		update_modified=False,
	)
	for speaker in frappe.get_all(
		"Hive Session Speaker", filters={"parent": session, "parenttype": "Hive Session"}, pluck="speaker"
	):
		refresh_speaker(speaker)


def refresh_speaker(speaker: str | None):
	if not speaker or not frappe.db.exists("Hive Speaker", speaker):
		return
	sessions = frappe.db.sql(
		"""select s.average_rating, s.ratings from `tabHive Session Speaker` sp
		inner join `tabHive Session` s on s.name = sp.parent and sp.parenttype = 'Hive Session'
		where sp.speaker = %s and s.status != 'Cancelled'""",
		speaker,
		as_dict=True,
	)
	weight = sum(cint(s.ratings) for s in sessions)
	average = sum(flt(s.average_rating) * cint(s.ratings) for s in sessions) / weight if weight else 0
	frappe.db.set_value(
		"Hive Speaker",
		speaker,
		{"sessions_count": len(sessions), "average_rating": round(average, 2)},
		update_modified=False,
	)


def refresh_sponsor(sponsor: str | None):
	if not sponsor or not frappe.db.exists("Hive Sponsor", sponsor):
		return
	rows = frappe.get_all(
		"Hive Sponsorship", filters={"sponsor": sponsor, "status": "Confirmed"}, fields=["event", "total"]
	)
	frappe.db.set_value(
		"Hive Sponsor",
		sponsor,
		{
			"total_sponsored": calc.money(sum(flt(r.total) for r in rows)),
			"events_count": len({r.event for r in rows}),
		},
		update_modified=False,
	)
