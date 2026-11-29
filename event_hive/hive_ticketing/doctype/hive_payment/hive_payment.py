# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from event_hive.utils import accounting, payments


class HivePayment(Document):
	def validate(self):
		payments.validate_payment(self)

	def before_submit(self):
		if not self.received_by and frappe.session.user != "Guest":
			self.received_by = frappe.session.user

	def on_submit(self):
		payments.on_submit(self)

	def before_cancel(self):
		accounting.before_cancel(self)

	def on_cancel(self):
		payments.on_cancel(self)
