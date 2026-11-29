import frappe
from frappe import _
from frappe.utils import cint, flt

from event_hive.utils.calculations import parse_days

SETTINGS = "EventHive Settings"


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def setting(fieldname, default=None):
	value = get_settings().get(fieldname)
	return default if value in (None, "") else value


def settings_link() -> str:
	return '<a href="/desk/eventhive-settings">' + _("EventHive Settings") + "</a>"


def erpnext_installed() -> bool:
	return "erpnext" in frappe.get_installed_apps()


def payments_installed() -> bool:
	"""The Frappe Payments app provides the payment gateways (Stripe, Razorpay, PayPal, Braintree...)."""
	return "payments" in frappe.get_installed_apps()


def organiser_name(event=None) -> str:
	if event is not None and event.get("organiser"):
		return event.organiser
	return setting("organisation_name") or "EventHive"


def default_currency() -> str:
	return (
		setting("default_currency")
		or frappe.db.get_default("currency")
		or frappe.db.get_value("Currency", {"enabled": 1}, "name")
		or "USD"
	)


def tax_rules() -> tuple[float, bool, str]:
	"""(tax rate %, whether ticket prices already include it, what the tax is called)."""
	settings = get_settings()
	return flt(settings.tax_rate), bool(cint(settings.prices_include_tax)), settings.tax_label or _("Tax")


def online_payment_gateway() -> str | None:
	"""The Payment Gateway to send buyers to, when online payment is switched on and actually possible."""
	settings = get_settings()
	gateway = (settings.payment_gateway or "").strip()
	if not cint(settings.enable_online_payment) or not gateway or not payments_installed():
		return None
	if not frappe.db.exists("DocType", "Payment Gateway") or not frappe.db.exists("Payment Gateway", gateway):
		return None
	return gateway


def offline_payment_allowed() -> bool:
	return bool(cint(setting("allow_offline_payment", 1)))


def reminder_days() -> list[int]:
	return parse_days(setting("reminder_days", ""))


def max_per_order(event=None) -> int:
	if event is not None and cint(event.get("max_tickets_per_order")):
		return cint(event.max_tickets_per_order)
	return cint(setting("max_tickets_per_order", 10)) or 10
