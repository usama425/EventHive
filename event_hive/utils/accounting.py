"""Optional ERPNext accounting.

With ERPNext installed and "Post to ERPNext" ticked in EventHive Settings, every submitted Hive Payment
becomes a draft Journal Entry for the accountant to review:
- a ticket payment debits the payment mode's account and credits ticket income and tax, in the same
  proportions as the booking;
- a sponsorship payment does the same with sponsorship income;
- a refund reverses it.
Without ERPNext none of this runs: the fields do not exist and the hooks do nothing."""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_link_to_form

from event_hive.utils import calculations as calc
from event_hive.utils.settings import erpnext_installed, get_settings, settings_link


def _require(value, label, where=None):
	if not value:
		frappe.throw(
			_("Set {0} in {1}.").format(
				frappe.bold(_(label)), where or (settings_link() + " (" + _("Accounting tab") + ")")
			),
			title=_("Setup Required"),
		)
	return value


def posting_enabled() -> bool:
	return (
		erpnext_installed()
		and frappe.get_meta("Hive Payment").has_field("journal_entry")
		and bool(cint(get_settings().get("post_to_erpnext")))
	)


def income_split(payment) -> list[tuple[str, float]]:
	"""Share a payment between income and tax, as on the booking or sponsorship it pays."""
	settings = get_settings()
	if payment.against_doctype == "Hive Registration":
		total, tax = frappe.db.get_value("Hive Registration", payment.against, ["grand_total", "tax_amount"])
		income_account, income_label = settings.get("ticket_income_account"), "Ticket Income Account"
	else:
		total, tax = frappe.db.get_value("Hive Sponsorship", payment.against, ["total", "tax_amount"])
		income_account = settings.get("sponsorship_income_account") or settings.get("ticket_income_account")
		income_label = "Sponsorship Income Account"
	amount = flt(payment.amount)
	tax_share = calc.money(amount * flt(tax) / flt(total)) if flt(total) else 0
	rows = [(_require(income_account, income_label), calc.money(amount - tax_share))]
	if tax_share:
		rows.append((_require(settings.get("tax_account"), "Tax Account"), tax_share))
	return rows


def payment_journal_entry(payment) -> str | None:
	if not posting_enabled():
		return None
	settings = get_settings()
	company = _require(settings.get("company"), "Company")
	account = _require(
		frappe.db.get_value("Hive Payment Mode", payment.payment_mode, "account"),
		_("the account of payment mode {0}").format(payment.payment_mode),
		get_link_to_form("Hive Payment Mode", payment.payment_mode),
	)
	refund = payment.payment_type == "Refund"
	rows = [(account, 0, payment.amount) if refund else (account, payment.amount, 0)]
	for income, value in income_split(payment):
		rows.append((income, value, 0) if refund else (income, 0, value))
	cost_center = settings.get("cost_center") or frappe.get_cached_value("Company", company, "cost_center")
	je = frappe.new_doc("Journal Entry")
	je.update(
		{
			"voucher_type": "Journal Entry",
			"company": company,
			"posting_date": payment.payment_date,
			"user_remark": _("{0} {1}: {2} for {3}").format(
				_("Refund") if refund else _("Payment"), payment.name, payment.party_name, payment.against
			),
		}
	)
	for row_account, debit, credit in rows:
		if debit or credit:
			je.append(
				"accounts",
				{
					"account": row_account,
					"debit_in_account_currency": calc.money(debit),
					"credit_in_account_currency": calc.money(credit),
					"cost_center": cost_center,
				},
			)
	je.flags.ignore_permissions = True
	je.insert()
	payment.db_set("journal_entry", je.name)
	return je.name


def before_cancel(doc):
	"""A draft entry goes with the payment; a submitted one must be cancelled by the accountant first."""
	name = doc.get("journal_entry")
	if not name or not frappe.db.exists("Journal Entry", name):
		return
	if frappe.db.get_value("Journal Entry", name, "docstatus") == 1:
		frappe.throw(
			_("Cancel Journal Entry {0} in accounts first.").format(get_link_to_form("Journal Entry", name)),
			title=_("Booked in Accounts"),
		)
	doc.db_set("journal_entry", None)
	frappe.delete_doc("Journal Entry", name, ignore_permissions=True)


def on_journal_entry_cancel(doc, method=None):
	doc.ignore_linked_doctypes = (*tuple(doc.get("ignore_linked_doctypes") or ()), "Hive Payment")
	_unlink(doc)


def on_journal_entry_trash(doc, method=None):
	_unlink(doc)


def _unlink(doc):
	if frappe.db.has_column("Hive Payment", "journal_entry"):
		frappe.db.sql("update `tabHive Payment` set journal_entry = null where journal_entry = %s", doc.name)
