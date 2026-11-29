import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from event_hive.utils.settings import erpnext_installed

ROLES = (
	# role, desk access
	("Hive Manager", 1),
	("Hive Organizer", 1),
	("Hive Check-in Staff", 1),
	("Hive Reviewer", 1),
	("Hive Finance", 1),
	("Hive Attendee", 0),
	("Hive Speaker", 0),
	("Hive Exhibitor", 0),
)
PAYMENT_MODES = [
	# name, type, needs a reference, order
	("Cash", "Cash", 0, 1),
	("Card", "Card", 1, 2),
	("Bank Transfer", "Bank Transfer", 1, 3),
	("Online", "Online", 1, 4),
	("Cheque", "Cheque", 1, 5),
]
TRACKS = [
	("Keynotes", "#4f46e5", "The big stage: opening, closing and invited keynotes."),
	("Engineering", "#0891b2", "Building and running software."),
	("Product and Design", "#db2777", "Product thinking, UX and design systems."),
	("Data and AI", "#7c3aed", "Analytics, machine learning and AI in practice."),
	("Business", "#16a34a", "Strategy, growth and case studies."),
	("Community", "#ea580c", "Open source, careers and the people side."),
]


def get_custom_fields() -> dict:
	"""Accounting fields added to EventHive's own DocTypes when ERPNext is installed."""

	def account(fieldname, label, after, description=None):
		field = {
			"fieldname": fieldname,
			"fieldtype": "Link",
			"label": label,
			"options": "Account",
			"insert_after": after,
		}
		if description:
			field["description"] = description
		return field

	return {
		"EventHive Settings": [
			{
				"fieldname": "accounting_tab",
				"fieldtype": "Tab Break",
				"label": "Accounting",
				"insert_after": "marketing_opt_in_label",
			},
			{
				"fieldname": "accounting_section",
				"fieldtype": "Section Break",
				"label": "ERPNext",
				"insert_after": "accounting_tab",
				"description": "Ticket and sponsorship payments become draft Journal Entries for your accountant to review.",
			},
			{
				"fieldname": "post_to_erpnext",
				"fieldtype": "Check",
				"label": "Post to ERPNext",
				"insert_after": "accounting_section",
			},
			{
				"fieldname": "company",
				"fieldtype": "Link",
				"label": "Company",
				"options": "Company",
				"insert_after": "post_to_erpnext",
			},
			{
				"fieldname": "cost_center",
				"fieldtype": "Link",
				"label": "Cost Center",
				"options": "Cost Center",
				"insert_after": "company",
			},
			{"fieldname": "accounting_column", "fieldtype": "Column Break", "insert_after": "cost_center"},
			account("ticket_income_account", "Ticket Income Account", "accounting_column"),
			account(
				"sponsorship_income_account",
				"Sponsorship Income Account",
				"ticket_income_account",
				"Empty = the ticket income account.",
			),
			account("tax_account", "Tax Account", "sponsorship_income_account"),
		],
		"Hive Payment Mode": [
			account("account", "Account", "requires_reference", "Debited with payments taken this way.")
		],
		"Hive Payment": [
			{
				"fieldname": "journal_entry",
				"fieldtype": "Link",
				"label": "Journal Entry",
				"options": "Journal Entry",
				"insert_after": "remarks",
				"read_only": 1,
				"no_copy": 1,
				"allow_on_submit": 1,
			}
		],
	}


def sync_custom_fields():
	if erpnext_installed():
		create_custom_fields(get_custom_fields(), update=True)


def after_install():
	create_roles()
	create_masters()
	setup_settings()
	sync_custom_fields()
	frappe.db.commit()
	print(_("EventHive installed. Open /desk/eventhive to get started."))


def after_migrate():
	# ERPNext may be installed after EventHive, so (re)apply the accounting fields on every migrate
	create_roles()
	sync_custom_fields()


def before_tests():
	frappe.clear_cache()
	after_install()


def before_uninstall():
	for doctype, fields in get_custom_fields().items():
		for field in fields:
			frappe.db.delete("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]})


def create_roles():
	for role, desk_access in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": desk_access}).insert(
				ignore_permissions=True
			)


def _insert(doctype: str, name: str, values: dict):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)


def create_masters():
	for name, mode_type, reference, order in PAYMENT_MODES:
		_insert(
			"Hive Payment Mode",
			name,
			{"mode_name": name, "mode_type": mode_type, "requires_reference": reference, "sort_order": order},
		)
	for name, color, description in TRACKS:
		_insert("Hive Track", name, {"track_name": name, "color": color, "description": description})


def setup_settings():
	settings = frappe.get_single("EventHive Settings")
	for df in settings.meta.fields:
		if (
			df.default
			and df.fieldtype not in ("Section Break", "Column Break", "Tab Break", "Check")
			and settings.get(df.fieldname) in (None, "", 0)
		):
			settings.set(df.fieldname, df.default)
	if not settings.default_currency:
		settings.default_currency = frappe.db.get_default("currency") or None
	settings.flags.ignore_mandatory = True
	settings.flags.ignore_permissions = True
	settings.save()
