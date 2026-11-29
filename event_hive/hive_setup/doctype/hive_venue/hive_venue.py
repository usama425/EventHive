# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class HiveVenue(Document):
	def validate(self):
		if not -90 <= flt(self.latitude) <= 90 or not -180 <= flt(self.longitude) <= 180:
			frappe.throw(_("Latitude must be between -90 and 90, and longitude between -180 and 180."))
