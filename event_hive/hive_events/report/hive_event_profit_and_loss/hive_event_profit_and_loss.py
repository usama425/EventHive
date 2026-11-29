# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""What each event brought in (tickets less refunds, and sponsorships) against its costs and budget. For
one event, "By Category" compares each budget line with the costs recorded against it."""

import frappe
from frappe import _
from frappe.utils import flt

from event_hive.utils.permissions import event_condition, require_event_access


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if filters.view == "By Category":
		if not filters.event:
			frappe.throw(_("Choose an event to see it by category."))
		return by_category(filters)
	return by_event(filters)


def by_event(filters):
	condition = "and e.name = %(event)s" if filters.event else ""
	if filters.from_date:
		condition += " and date(e.starts_on) >= %(from_date)s"
	if filters.to_date:
		condition += " and date(e.starts_on) <= %(to_date)s"
	events = frappe.db.sql(
		f"""select e.name, e.event_name, e.starts_on, e.status, e.currency, e.total_budget, e.tickets_sold
		from `tabHive Event` e where e.status != 'Draft' {condition}{event_condition("e.name")}
		order by e.starts_on desc""",
		filters,
		as_dict=True,
	)
	data = []
	for e in events:
		tickets = frappe.db.sql(
			"""select sum(case when payment_type = 'Receive' then amount else -amount end) from `tabHive Payment`
			where event = %s and against_doctype = 'Hive Registration' and docstatus = 1""",
			e.name,
		)[0][0]
		sponsorship = frappe.db.sql(
			"select sum(total - tax_amount) from `tabHive Sponsorship` where event = %s and status = 'Confirmed'",
			e.name,
		)[0][0]
		costs = frappe.db.sql("select sum(amount) from `tabHive Event Expense` where event = %s", e.name)[0][
			0
		]
		income = flt(tickets) + flt(sponsorship)
		profit = income - flt(costs)
		data.append(
			{
				"event": e.name,
				"event_name": e.event_name,
				"starts_on": e.starts_on,
				"status": e.status,
				"tickets_sold": e.tickets_sold,
				"ticket_income": flt(tickets),
				"sponsorship_income": flt(sponsorship),
				"income": income,
				"budget": flt(e.total_budget),
				"costs": flt(costs),
				"profit": profit,
				"margin": round(100 * profit / income, 1) if income else None,
				"currency": e.currency,
			}
		)
	columns = [
		{
			"label": _("Event"),
			"fieldname": "event",
			"fieldtype": "Link",
			"options": "Hive Event",
			"width": 110,
		},
		{"label": _("Event Name"), "fieldname": "event_name", "fieldtype": "Data", "width": 220},
		{"label": _("Starts"), "fieldname": "starts_on", "fieldtype": "Datetime", "width": 150},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
		{"label": _("Tickets Sold"), "fieldname": "tickets_sold", "fieldtype": "Int", "width": 100},
		{
			"label": _("Ticket Income"),
			"fieldname": "ticket_income",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 130,
		},
		{
			"label": _("Sponsorship"),
			"fieldname": "sponsorship_income",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 130,
		},
		{
			"label": _("Total Income"),
			"fieldname": "income",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 130,
		},
		{
			"label": _("Budget (Costs)"),
			"fieldname": "budget",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 130,
		},
		{
			"label": _("Costs"),
			"fieldname": "costs",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 120,
		},
		{
			"label": _("Profit"),
			"fieldname": "profit",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 120,
		},
		{"label": _("Margin"), "fieldname": "margin", "fieldtype": "Percent", "width": 90},
		{
			"label": _("Currency"),
			"fieldname": "currency",
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]
	chart = (
		{
			"data": {
				"labels": [d["event_name"] for d in data[:8]],
				"datasets": [
					{"name": _("Income"), "values": [d["income"] for d in data[:8]]},
					{"name": _("Costs"), "values": [d["costs"] for d in data[:8]]},
				],
			},
			"type": "bar",
			"colors": ["#16a34a", "#dc2626"],
		}
		if data
		else None
	)
	return columns, data, None, chart


def by_category(filters):
	require_event_access(filters.event)
	currency = frappe.db.get_value("Hive Event", filters.event, "currency")
	budget = {}
	for row in frappe.get_all(
		"Hive Event Budget Line",
		filters={"parent": filters.event, "parenttype": "Hive Event"},
		fields=["category", "budget_amount"],
	):
		budget[row.category] = budget.get(row.category, 0) + flt(row.budget_amount)
	spent = {}
	for row in frappe.db.sql(
		"""select category, status, sum(amount) as amount from `tabHive Event Expense` where event = %s group by category, status""",
		filters.event,
		as_dict=True,
	):
		spent.setdefault(row.category, {})[row.status] = flt(row.amount)
	data = []
	for category in sorted(set(budget) | set(spent)):
		actual = spent.get(category, {})
		total = sum(actual.values())
		planned = budget.get(category, 0)
		data.append(
			{
				"category": category,
				"budget": planned,
				"planned": actual.get("Planned", 0),
				"committed": actual.get("Committed", 0),
				"paid": actual.get("Paid", 0),
				"total": total,
				"variance": planned - total,
				"used": round(100 * total / planned, 1) if planned else None,
				"currency": currency,
			}
		)
	columns = [
		{"label": _("Category"), "fieldname": "category", "fieldtype": "Data", "width": 180},
		{
			"label": _("Budget"),
			"fieldname": "budget",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 120,
		},
		{
			"label": _("Planned"),
			"fieldname": "planned",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{
			"label": _("Committed"),
			"fieldname": "committed",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{
			"label": _("Paid"),
			"fieldname": "paid",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{
			"label": _("Total Costs"),
			"fieldname": "total",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 120,
		},
		{
			"label": _("Left in Budget"),
			"fieldname": "variance",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 120,
		},
		{"label": _("Used"), "fieldname": "used", "fieldtype": "Percent", "width": 90},
		{
			"label": _("Currency"),
			"fieldname": "currency",
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]
	return columns, data
