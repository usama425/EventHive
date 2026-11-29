# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class HiveTicket(Document):
	def validate(self):
		self.attendee_email = (self.attendee_email or "").strip().lower()
		if not self.is_new():
			before = self.get_doc_before_save()
			if before and before.status == "Cancelled" and self.status == "Valid":
				frappe.throw(_("A cancelled ticket can't be made valid again. Book a new one."))

	def on_trash(self):
		if self.status == "Valid" or frappe.db.exists("Hive Check In", {"ticket": self.name}):
			frappe.throw(_("Tickets can't be deleted: cancel the ticket instead."))
