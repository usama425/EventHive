# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class HiveSponsor(Document):
	def validate(self):
		users = [row.user for row in self.users]
		if len(users) != len(set(users)):
			frappe.throw(_("A booth staff member is listed twice."))

	def on_update(self):
		# booth staff log in to the website to scan badges: give them the Exhibitor role
		from event_hive.utils.permissions import grant_role

		for row in self.users:
			grant_role(row.user, "Hive Exhibitor")
