# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, get_datetime, getdate


class HiveTicketType(Document):
	def validate(self):
		if self.ticket_class == "Paid" and flt(self.price) <= 0:
			frappe.throw(_("Enter the price of a paid ticket, or make it Free."))
		if self.ticket_class != "Paid":
			self.price = 0
		if self.ticket_class == "Complimentary":
			self.visibility = "Organisers Only"
		if cint(self.min_per_order) < 1:
			self.min_per_order = 1
		if cint(self.max_per_order) and cint(self.max_per_order) < cint(self.min_per_order):
			frappe.throw(_("The most per order can't be less than the least per order."))
		if (
			self.sales_start
			and self.sales_end
			and get_datetime(self.sales_end) <= get_datetime(self.sales_start)
		):
			frappe.throw(_("Sales must end after they start."))
		if cint(self.quantity) < 0:
			frappe.throw(_("Tickets available can't be negative."))
		if self.valid_days:
			from event_hive.utils.agenda import event_days

			days = event_days(self.event)
			for row in self.valid_days:
				if getdate(row.event_date) not in days:
					frappe.throw(
						_("{0} is not a day of the event.").format(frappe.format(row.event_date, "Date"))
					)
		if not self.is_new() and cint(self.quantity) and cint(self.quantity) < cint(self.sold):
			frappe.msgprint(
				_("{0} tickets are already sold, more than the {1} now available.").format(
					self.sold, self.quantity
				),
				indicator="orange",
			)

	def on_update(self):
		before = self.get_doc_before_save()
		if before and (
			cint(before.quantity) != cint(self.quantity) or cint(before.is_active) != cint(self.is_active)
		):
			from event_hive.utils import waitlist

			waitlist.process_later(self.event)

	def on_trash(self):
		if frappe.db.exists("Hive Registration Line", {"ticket_type": self.name}):
			frappe.throw(_("This ticket type has been booked: switch it off instead of deleting it."))
