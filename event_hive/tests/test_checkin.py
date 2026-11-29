# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import add_to_date, getdate, now_datetime

from event_hive.tests import factories as f
from event_hive.tests.base import EventHiveTestCase
from event_hive.utils import agenda, checkin, registrations


class TestCheckIn(EventHiveTestCase):
	def live_event(self, **values):
		"""An event that started an hour ago and ends in eight hours."""
		start = add_to_date(now_datetime(), hours=-1)
		return f.event(days_ahead=-1 / 24, ends_on=add_to_date(start, hours=9), **values)

	def setUp(self):
		super().setUp()
		self.ev = self.live_event()
		self.free = f.ticket_type(self.ev.name, "Free", kind="Free")
		self.booking = f.booking(self.ev.name, [self.free, self.free])
		self.codes = [t.ticket_code for t in f.tickets_of(self.booking.name)]

	def test_admitted_then_back_in(self):
		first = checkin.scan(self.codes[0], self.ev.name, gate="North")
		self.assertEqual(first["result"], "Admitted")
		self.assertEqual(
			frappe.db.get_value("Hive Ticket", first["ticket"]["name"], ["checked_in", "check_ins"]), (1, 1)
		)
		again = checkin.scan(self.codes[0].lower().replace("-", " "), self.ev.name)
		self.assertEqual(again["result"], "Re-entry")
		self.assertEqual(frappe.db.get_value("Hive Event", self.ev.name, "checked_in_count"), 1)

	def test_no_reentry_when_switched_off(self):
		f.settings(allow_reentry=0)
		checkin.scan(self.codes[0], self.ev.name)
		self.assertEqual(checkin.scan(self.codes[0], self.ev.name)["result"], "Rejected")

	def test_refusals_are_logged_with_the_reason(self):
		typo = self.codes[0][:-1] + ("0" if self.codes[0][-1] != "0" else "1")
		self.assertEqual(checkin.scan(typo, self.ev.name)["result"], "Rejected")
		self.assertEqual(checkin.scan("EH-0000-0000", self.ev.name)["result"], "Rejected")
		registrations.cancel_ticket(
			frappe.db.get_value("Hive Ticket", {"ticket_code": self.codes[1]}, "name"), "Lost"
		)
		self.assertIn("cancelled", checkin.scan(self.codes[1], self.ev.name)["message"])
		other = self.live_event()
		self.assertIn("another event", checkin.scan(self.codes[0], other.name)["message"])
		self.assertEqual(frappe.db.count("Hive Check In", {"event": self.ev.name, "result": "Rejected"}), 3)

	def test_day_passes_and_opening_time(self):
		two_days = f.event(days_ahead=-1 / 24, days=2, ends_on=add_to_date(now_datetime(), days=1, hours=8))
		tomorrow = getdate(add_to_date(now_datetime(), days=1))
		day_two = f.ticket_type(two_days.name, "Day Two", kind="Free", valid_days=[{"event_date": tomorrow}])
		code = f.tickets_of(f.booking(two_days.name, [day_two], buyer="Dee").name)[0].ticket_code
		self.assertIn("valid on", checkin.scan(code, two_days.name)["message"])
		later = f.event(days_ahead=2)
		ticket_type = f.ticket_type(later.name, "Free", kind="Free")
		code = f.tickets_of(f.booking(later.name, [ticket_type], buyer="Early").name)[0].ticket_code
		self.assertIn("opens", checkin.scan(code, later.name)["message"])

	def test_undo_a_mistaken_check_in(self):
		result = checkin.scan(self.codes[0], self.ev.name)
		checkin.undo(result["log"])
		ticket = frappe.db.get_value("Hive Ticket", result["ticket"]["name"], ["checked_in", "check_ins"])
		self.assertEqual(ticket, (0, 0))

	def test_workshop_door(self):
		room = f.rooms()["Lab"]
		start = add_to_date(now_datetime(), hours=1)
		session = (
			f.session(
				self.ev.name,
				"Workshop",
				start=start.strftime("%H:%M"),
				end=add_to_date(start, minutes=45).strftime("%H:%M"),
				room=room,
				session_type="Workshop",
				requires_booking=1,
				capacity=1,
			)
			if start.date() == add_to_date(start, minutes=45).date()
			else None
		)
		if not session:
			return  # too close to midnight to fit a session today
		ticket = frappe.db.get_value("Hive Ticket", {"ticket_code": self.codes[0]}, "name")
		self.assertEqual(
			checkin.scan(self.codes[0], self.ev.name, session=session.name)["result"], "Rejected"
		)
		agenda.book_seat(ticket, session.name)
		self.assertEqual(
			checkin.scan(self.codes[0], self.ev.name, session=session.name)["result"], "Admitted"
		)
		self.assertEqual(frappe.db.get_value("Hive Session", session.name, "checked_in"), 1)

	def test_walk_in_sale(self):
		from event_hive.api import walk_in

		paid = f.ticket_type(self.ev.name, "Door", price=50)
		result = walk_in(self.ev.name, paid, "Wally Walkin", payment_mode="Cash")
		self.assertEqual(result["result"], "Admitted")
		booking = frappe.db.get_value("Hive Ticket", result["ticket"]["name"], "registration")
		self.assertEqual(
			frappe.db.get_value("Hive Registration", booking, ["status", "payment_status"]),
			("Confirmed", "Paid"),
		)
