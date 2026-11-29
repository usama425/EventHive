"""Shared base class: the installer's roles, masters and settings, rolled back after every test."""

import frappe

try:
	from frappe.tests import IntegrationTestCase
except ImportError:  # Frappe 15 before the test classes were split out
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase

from event_hive.tests import factories


class EventHiveTestCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		factories.setup()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		factories.reset_caches()
