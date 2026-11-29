# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class HiveWaitlistEntry(Document):
	def validate(self):
		self.email = (self.email or "").strip().lower()
		if cint(self.quantity) < 1:
			frappe.throw(_("Enter how many tickets are wanted."))
		if (
			self.ticket_type
			and frappe.db.get_value("Hive Ticket Type", self.ticket_type, "event") != self.event
		):
			frappe.throw(_("Choose a ticket type of this event."))
