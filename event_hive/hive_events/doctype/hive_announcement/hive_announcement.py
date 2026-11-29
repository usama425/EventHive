# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class HiveAnnouncement(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.status == "Sent":
			frappe.throw(_("This announcement has been sent and can't be changed. Make a new one instead."))
		if self.audience != "One Ticket Type":
			self.ticket_type = None
		elif frappe.db.get_value("Hive Ticket Type", self.ticket_type, "event") != self.event:
			frappe.throw(_("Choose a ticket type of this event."))
