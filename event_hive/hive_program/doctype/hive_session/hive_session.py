# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from event_hive.utils import agenda, notify


class HiveSession(Document):
	def validate(self):
		speakers = [row.speaker for row in self.speakers]
		if len(speakers) != len(set(speakers)):
			frappe.throw(_("A speaker is listed twice."))
		agenda.validate_session(self)

	def on_update(self):
		notify.agenda_changed(self.event, session=self.name)
		from event_hive.utils import stats

		for row in self.speakers:
			stats.refresh_speaker(row.speaker)

	def on_trash(self):
		if frappe.db.exists("Hive Session Booking", {"session": self.name, "status": ("!=", "Cancelled")}):
			frappe.throw(_("Seats are booked in this session: cancel it instead of deleting it."))
