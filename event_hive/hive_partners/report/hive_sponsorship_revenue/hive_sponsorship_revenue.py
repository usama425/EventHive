# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Sponsorships by package: what each sponsor owes and has paid, the benefits delivered and the passes issued."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from event_hive.utils.permissions import event_condition


def execute(filters=None):
	filters = frappe._dict(filters or {})
	condition = "and sp.event = %(event)s" if filters.event else ""
	if filters.status:
		condition += " and sp.status = %(status)s"
	else:
		condition += " and sp.status != 'Cancelled'"
	data = frappe.db.sql(
		f"""select sp.name as sponsorship, sp.event, sp.sponsor, p.package_name, p.level, sp.status, sp.amount,
			sp.discount_amount, sp.tax_amount, sp.total, sp.paid_amount, sp.outstanding_amount, sp.payment_status,
			sp.due_date, sp.passes_included, sp.passes_issued, b.booth_number, sp.currency
		from `tabHive Sponsorship` sp
		left join `tabHive Sponsorship Package` p on p.name = sp.package
		left join `tabHive Booth` b on b.name = sp.booth
		where 1=1 {condition}{event_condition("sp.event")}
		order by p.level asc, sp.total desc""",
		filters,
		as_dict=True,
	)
	for row in data:
		benefits = frappe.get_all(
			"Hive Sponsorship Benefit",
			filters={"parent": row.sponsorship, "parenttype": "Hive Sponsorship"},
			pluck="delivered",
		)
		row.benefits = f"{sum(cint(b) for b in benefits)} / {len(benefits)}" if benefits else ""
	columns = [
		{
			"label": _("Sponsorship"),
			"fieldname": "sponsorship",
			"fieldtype": "Link",
			"options": "Hive Sponsorship",
			"width": 130,
		},
		{
			"label": _("Event"),
			"fieldname": "event",
			"fieldtype": "Link",
			"options": "Hive Event",
			"width": 110,
		},
		{
			"label": _("Sponsor"),
			"fieldname": "sponsor",
			"fieldtype": "Link",
			"options": "Hive Sponsor",
			"width": 160,
		},
		{"label": _("Package"), "fieldname": "package_name", "fieldtype": "Data", "width": 110},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
		{
			"label": _("Price"),
			"fieldname": "amount",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{
			"label": _("Discount"),
			"fieldname": "discount_amount",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 100,
		},
		{
			"label": _("Tax"),
			"fieldname": "tax_amount",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 90,
		},
		{
			"label": _("Total"),
			"fieldname": "total",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 120,
		},
		{
			"label": _("Paid"),
			"fieldname": "paid_amount",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{
			"label": _("To Pay"),
			"fieldname": "outstanding_amount",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{"label": _("Due"), "fieldname": "due_date", "fieldtype": "Date", "width": 100},
		{"label": _("Benefits Delivered"), "fieldname": "benefits", "fieldtype": "Data", "width": 120},
		{"label": _("Passes"), "fieldname": "passes_issued", "fieldtype": "Int", "width": 70},
		{"label": _("Booth"), "fieldname": "booth_number", "fieldtype": "Data", "width": 70},
		{
			"label": _("Currency"),
			"fieldname": "currency",
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]
	by_package = {}
	for row in data:
		if row.status == "Confirmed":
			by_package[row.package_name] = by_package.get(row.package_name, 0) + flt(row.total)
	chart = (
		{
			"data": {
				"labels": list(by_package),
				"datasets": [{"name": _("Confirmed"), "values": list(by_package.values())}],
			},
			"type": "donut",
		}
		if by_package
		else None
	)
	confirmed = [r for r in data if r.status == "Confirmed"]
	currency = data[0].currency if data else None
	summary = [
		{
			"label": _("Confirmed"),
			"value": sum(flt(r.total) for r in confirmed),
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Blue",
		},
		{
			"label": _("Paid"),
			"value": sum(flt(r.paid_amount) for r in confirmed),
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Green",
		},
		{
			"label": _("Still to Come In"),
			"value": sum(flt(r.outstanding_amount) for r in confirmed),
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Orange",
		},
		{
			"label": _("In the Pipeline"),
			"value": sum(flt(r.total) for r in data if r.status in ("Prospect", "Proposal Sent")),
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Gray",
		},
	]
	return columns, data, None, chart, summary
