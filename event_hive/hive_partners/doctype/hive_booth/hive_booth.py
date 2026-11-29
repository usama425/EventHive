# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from event_hive.utils import sponsors


class HiveBooth(Document):
	def validate(self):
		sponsors.validate_booth(self)

	def on_trash(self):
		if frappe.db.exists("Hive Sponsorship", {"booth": self.name, "status": ("!=", "Cancelled")}):
			frappe.throw(_("This booth is assigned to a sponsorship."))
