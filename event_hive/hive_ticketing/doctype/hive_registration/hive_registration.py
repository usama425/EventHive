# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from event_hive.utils import payments, registrations


class HiveRegistration(Document):
	def validate(self):
		if not self.is_new():
			# what has been paid comes from the payments, never from a stale copy of the form
			self.paid_amount, self.refunded_amount = payments.totals(self.doctype, self.name)
		registrations.validate_registration(self)

	def on_trash(self):
		if self.status != "Draft":
			frappe.throw(_("Only draft bookings can be deleted. Cancel this one instead."))

	# ------------------------------------------------ Frappe Payments app
	def on_payment_authorized(self, status=None):
		"""Called by the payment gateway once the buyer has paid. Returns where the buyer goes next."""
		return payments.gateway_authorized(self, status)

	def get_payment_success_message(self):
		return _(
			"Thank you! Your booking {0} is confirmed and your tickets are on their way by email."
		).format(self.name)
