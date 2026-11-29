# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class HiveSessionBooking(Document):
	def validate(self):
		session_event = frappe.db.get_value("Hive Session", self.session, "event")
		ticket = frappe.db.get_value("Hive Ticket", self.ticket, ["event", "status"], as_dict=True)
		if not ticket or ticket.event != session_event:
			frappe.throw(_("The ticket and the session must be for the same event."))
		if self.is_new() and ticket.status != "Valid":
			frappe.throw(_("This ticket has been cancelled."))
		if self.status in ("Booked", "Waitlisted") and frappe.db.exists(
			"Hive Session Booking",
			{
				"session": self.session,
				"ticket": self.ticket,
				"status": ("in", ("Booked", "Waitlisted", "Attended")),
				"name": ("!=", self.name or ""),
			},
		):
			frappe.throw(_("This ticket already has a seat in the session."))

	def on_update(self):
		from event_hive.utils import stats

		stats.refresh_session(self.session)
