"""Scheduled jobs (see hooks.py). Each item is handled on its own: one bad record is logged and skipped,
it does not stop the others."""

import frappe
from frappe.utils import add_days, add_to_date, cint, getdate, now_datetime, nowdate

from event_hive.utils import events, inventory, registrations, waitlist
from event_hive.utils.settings import get_settings, reminder_days


def _each(items, action, title: str):
	"""Run ``action`` for each item in its own savepoint: a failure is logged and undone without losing the
	work done for the other items. Outside tests each item is committed as it is done."""
	done = 0
	for item in items:
		frappe.db.savepoint("hive_task")
		try:
			action(item)
			done += 1
		except Exception:
			frappe.db.rollback(save_point="hive_task")
			frappe.log_error(title=f"EventHive: {title}", message=frappe.get_traceback())
			continue
		if not frappe.flags.in_test:
			frappe.db.commit()
	return done


# ---------------------------------------------------------------- every five minutes


def every_five_minutes():
	expire_holds()
	_each([None], lambda _x: waitlist.expire_offers(), "waitlist offers")
	_each([None], lambda _x: events.due_announcements(), "announcements")


def expire_holds():
	"""Unpaid bookings whose hold ran out go back on sale (and their tickets to the waitlist)."""
	names = frappe.get_all(
		"Hive Registration",
		filters={"status": "Pending Payment", "hold_until": ("<", now_datetime()), "paid_amount": 0},
		pluck="name",
	)
	return _each(
		names, lambda name: registrations.expire(frappe.get_doc("Hive Registration", name)), "expire booking"
	)


# ---------------------------------------------------------------- hourly


def hourly():
	_each([None], lambda _x: events.refresh_statuses(), "event statuses")
	feedback_requests()
	certificates()
	session_no_shows()


def feedback_requests():
	from event_hive.utils import emails

	def request(event):
		for ticket in frappe.get_all(
			"Hive Ticket",
			filters={
				"event": event,
				"status": "Valid",
				"checked_in": 1,
				"feedback_given": 0,
				"attendee_email": ("is", "set"),
			},
			fields=["name", "event", "attendee_name", "attendee_email", "access_key"],
		):
			emails.feedback_request(ticket)
		frappe.db.set_value(
			"Hive Event", event, "feedback_requested_on", now_datetime(), update_modified=False
		)

	return _each(events.feedback_due(), request, "feedback requests")


def certificates():
	"""Certificates of attendance for checked-in attendees of events that ended in the last week."""
	from event_hive.utils import emails

	if not cint(get_settings().send_certificates):
		return 0
	recent = frappe.get_all(
		"Hive Event",
		filters={"status": "Completed", "ends_on": (">", add_days(now_datetime(), -7))},
		pluck="name",
	)
	if not recent:
		return 0
	tickets = frappe.get_all(
		"Hive Ticket",
		filters={
			"event": ("in", recent),
			"status": "Valid",
			"checked_in": 1,
			"certificate_sent": 0,
			"attendee_email": ("is", "set"),
		},
		pluck="name",
		limit=500,
	)
	return _each(tickets, emails.certificate, "certificates")


def session_no_shows():
	"""Seats booked in sessions that are over, where the door was scanned, become No Show."""
	ended = frappe.db.sql_list(
		"""select s.name from `tabHive Session` s
		where s.requires_booking = 1 and s.status = 'Scheduled' and s.ends_at < %s and s.ends_at > %s
			and exists (select 1 from `tabHive Check In` c where c.session = s.name)""",
		(now_datetime(), add_days(now_datetime(), -3)),
	)

	def close(session):
		from event_hive.utils import stats

		for name in frappe.get_all(
			"Hive Session Booking", filters={"session": session, "status": "Booked"}, pluck="name"
		):
			frappe.db.set_value("Hive Session Booking", name, "status", "No Show")
		stats.refresh_session(session)

	return _each(ended, close, "session no-shows")


# ---------------------------------------------------------------- daily


def daily():
	reminders()
	recount()


def reminders():
	from event_hive.utils import emails

	def remind(pair):
		event, days = pair
		for ticket in frappe.get_all(
			"Hive Ticket",
			filters={"event": event, "status": "Valid", "attendee_email": ("is", "set")},
			fields=["name", "event", "attendee_name", "attendee_email", "access_key", "ticket_type"],
		):
			emails.event_reminder(ticket, days)

	pairs = []
	for days in reminder_days():
		day = getdate(add_days(nowdate(), days))
		pairs.extend(
			(event, days)
			for event in frappe.get_all(
				"Hive Event",
				filters={
					"status": ("in", ("Published", "Sales Closed")),
					"starts_on": ("between", (f"{day} 00:00:00", f"{day} 23:59:59")),
				},
				pluck="name",
			)
		)
	return _each(pairs, remind, "event reminders")


def recount():
	"""Re-count the sold / held figures shown on ticket types, for events that are still ahead."""
	upcoming = frappe.get_all(
		"Hive Event",
		filters={
			"status": ("not in", ("Cancelled", "Completed")),
			"ends_on": (">", add_to_date(now_datetime(), days=-1)),
		},
		pluck="name",
	)
	return _each(upcoming, inventory.refresh_counters, "recount tickets")
