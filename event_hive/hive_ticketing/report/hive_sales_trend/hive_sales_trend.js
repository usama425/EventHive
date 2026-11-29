frappe.query_reports["Hive Sales Trend"] = {
	filters: [
		{ fieldname: "event", label: __("Event"), fieldtype: "Link", options: "Hive Event" },
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -90) },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "group_by", label: __("By"), fieldtype: "Select", options: ["Day", "Week", "Month"], default: "Day" },
	],
};
