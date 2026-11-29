# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from event_hive.utils import sponsors


class HiveSponsorshipPackage(Document):
	def validate(self):
		sponsors.validate_package(self)

	def on_trash(self):
		if frappe.db.exists("Hive Sponsorship", {"package": self.name}):
			frappe.throw(_("This package has been sold: switch it off instead of deleting it."))
