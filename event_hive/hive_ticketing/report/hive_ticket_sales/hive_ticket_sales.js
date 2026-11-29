frappe.query_reports["Hive Ticket Sales"] = {
	filters: [
		{ fieldname: "event", label: __("Event"), fieldtype: "Link", options: "Hive Event" },
	],
};
