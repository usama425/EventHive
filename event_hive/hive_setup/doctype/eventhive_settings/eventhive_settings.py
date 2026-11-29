# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class EventHiveSettings(Document):
	def validate(self):
		self.ticket_prefix = re.sub(r"[^A-Z0-9]", "", (self.ticket_prefix or "").upper())[:6] or "EH"
		if cint(self.hold_minutes) < 5:
			self.hold_minutes = 5
		if cint(self.max_tickets_per_order) < 1:
			self.max_tickets_per_order = 1
		if cint(self.default_partial_refund_days) > cint(self.default_full_refund_days):
			frappe.throw(_("The partial refund period must end after the full refund period."))
		if cint(self.enable_online_payment) and self.payment_gateway:
			from event_hive.utils.settings import payments_installed

			if not payments_installed() or not frappe.db.exists("Payment Gateway", self.payment_gateway):
				frappe.msgprint(
					_(
						"Payment Gateway {0} was not found. Online payment stays off until the Payments app and the gateway are set up."
					).format(frappe.bold(self.payment_gateway)),
					indicator="orange",
				)
