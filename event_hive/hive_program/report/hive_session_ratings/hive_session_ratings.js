frappe.query_reports["Hive Session Ratings"] = {
	filters: [
		{ fieldname: "event", label: __("Event"), fieldtype: "Link", options: "Hive Event" },
		{ fieldname: "track", label: __("Track"), fieldtype: "Link", options: "Hive Track" },
	],
};
