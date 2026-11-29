# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from event_hive.utils import cfp


class HiveTalkProposal(Document):
	def validate(self):
		cfp.validate_proposal(self)
