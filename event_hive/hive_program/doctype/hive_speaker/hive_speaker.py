# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class HiveSpeaker(Document):
	def validate(self):
		self.email = (self.email or "").strip().lower() or None
		if self.email and frappe.db.exists(
			"Hive Speaker", {"email": self.email, "name": ("!=", self.name or "")}
		):
			frappe.throw(_("Another speaker has the email {0}.").format(self.email))

	def on_trash(self):
		if frappe.db.exists("Hive Session Speaker", {"speaker": self.name}):
			frappe.throw(_("This speaker is on sessions: take them off first."))
