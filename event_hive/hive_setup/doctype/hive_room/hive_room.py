# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class HiveRoom(Document):
	def autoname(self):
		# "Main Hall (Lakeside Centre)": readable in links, unique across venues
		self.name = f"{self.room_name.strip()} ({self.venue})"
