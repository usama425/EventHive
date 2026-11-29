frappe.query_reports["Hive Check In Summary"] = {
	filters: [
		{ fieldname: "event", label: __("Event"), fieldtype: "Link", options: "Hive Event", reqd: 1, default: localStorage.getItem("hive_hub_event") || "" },
	],
};
