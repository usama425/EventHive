# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.naming import set_name_by_naming_series
from frappe.utils import cint
from frappe.website.website_generator import WebsiteGenerator

from event_hive.utils import events, website


class HiveEvent(WebsiteGenerator):
	website = frappe._dict(condition_field="published", page_title_field="event_name")

	def autoname(self):
		# WebsiteGenerator would name the event after its title; keep the naming series (EV-26-001)
		set_name_by_naming_series(self)

	def validate(self):
		super().validate()
		events.validate_event(self)

	def on_update(self):
		super().on_update()
		before = self.get_doc_before_save()
		if before and cint(self.capacity) != cint(before.capacity):
			from event_hive.utils import inventory, waitlist

			inventory.refresh_counters(self.name)
			waitlist.process_later(self.name)

	def get_context(self, context):
		return website.event_page(self, context)

	def on_trash(self):
		if frappe.db.exists("Hive Registration", {"event": self.name, "status": ("!=", "Draft")}):
			frappe.throw(_("This event has bookings: cancel it instead of deleting it."))
		super().on_trash()
