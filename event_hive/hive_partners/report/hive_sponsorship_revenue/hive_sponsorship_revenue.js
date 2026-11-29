frappe.query_reports["Hive Sponsorship Revenue"] = {
	filters: [
		{ fieldname: "event", label: __("Event"), fieldtype: "Link", options: "Hive Event" },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: ["", "Prospect", "Proposal Sent", "Confirmed", "Cancelled"] },
	],
};
