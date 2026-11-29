frappe.query_reports["Hive Attendee List"] = {
	filters: [
		{ fieldname: "event", label: __("Event"), fieldtype: "Link", options: "Hive Event", reqd: 1, default: localStorage.getItem("hive_hub_event") || "" },
		{ fieldname: "ticket_type", label: __("Ticket Type"), fieldtype: "Link", options: "Hive Ticket Type", get_query: () => ({ filters: { event: frappe.query_report.get_filter_value("event") } }) },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: ["", "Valid", "Cancelled"], default: "Valid" },
		{ fieldname: "checked_in", label: __("Checked In"), fieldtype: "Select", options: ["", "Yes", "No"] },
	],
};
