# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_datetime


def normalize(code: str | None) -> str:
	return re.sub(r"\s+", "", (code or "").upper())


class HiveDiscountCode(Document):
	def autoname(self):
		# naming runs before validate, so normalise here too: the name is always the upper-case code
		self.code = normalize(self.code)
		self.name = self.code

	def validate(self):
		self.code = normalize(self.code)
		if not self.code:
			frappe.throw(_("Enter the code."))
		if self.discount_type == "Percentage" and not 0 < flt(self.percentage) <= 100:
			frappe.throw(_("The discount must be between 0 and 100%."))
		if self.discount_type == "Amount per Ticket" and flt(self.amount) <= 0:
			frappe.throw(_("Enter the discount per ticket."))
		if (
			self.valid_from
			and self.valid_until
			and get_datetime(self.valid_until) <= get_datetime(self.valid_from)
		):
			frappe.throw(_("The code must expire after it becomes valid."))
		for row in self.ticket_types:
			event = frappe.db.get_value("Hive Ticket Type", row.ticket_type, "event")
			if self.event and event != self.event:
				frappe.throw(_("Ticket type {0} belongs to another event.").format(row.ticket_type))
		if self.discount_type == "Unlock Only" and not self.ticket_types:
			frappe.throw(_("An unlock-only code needs the hidden ticket types it reveals."))
