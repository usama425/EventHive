frappe.query_reports["Hive Proposal Ranking"] = {
	filters: [
		{ fieldname: "event", label: __("Event"), fieldtype: "Link", options: "Hive Event" },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: ["", "Submitted", "Under Review", "Accepted", "Waitlisted", "Rejected"] },
		{ fieldname: "track", label: __("Track"), fieldtype: "Link", options: "Hive Track" },
	],
};
