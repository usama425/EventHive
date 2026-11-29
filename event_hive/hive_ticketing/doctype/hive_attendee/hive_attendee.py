# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class HiveAttendee(Document):
	def validate(self):
		self.email = (self.email or "").strip().lower()
		if self.email and not self.user and frappe.db.exists("User", self.email):
			self.user = self.email

	def on_trash(self):
		if frappe.db.exists("Hive Ticket", {"attendee": self.name}):
			frappe.throw(_("This attendee has tickets and can't be deleted."))
