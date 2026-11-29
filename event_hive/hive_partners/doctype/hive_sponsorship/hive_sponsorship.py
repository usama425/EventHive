# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from event_hive.utils import sponsors


class HiveSponsorship(Document):
	def validate(self):
		sponsors.validate_sponsorship(self)

	def on_update(self):
		sponsors.after_save(self)

	def on_trash(self):
		if self.status == "Confirmed" or frappe.db.exists(
			"Hive Payment", {"against_doctype": self.doctype, "against": self.name, "docstatus": ("!=", 2)}
		):
			frappe.throw(_("This sponsorship is confirmed or has payments: cancel it instead."))
		if self.booth:
			self.db_set("booth", None)
			sponsors.refresh_booth(self.booth)
