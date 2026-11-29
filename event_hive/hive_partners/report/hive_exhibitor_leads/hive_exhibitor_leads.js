frappe.query_reports["Hive Exhibitor Leads"] = {
	filters: [
		{ fieldname: "event", label: __("Event"), fieldtype: "Link", options: "Hive Event" },
		{ fieldname: "sponsor", label: __("Sponsor"), fieldtype: "Link", options: "Hive Sponsor" },
	],
};
