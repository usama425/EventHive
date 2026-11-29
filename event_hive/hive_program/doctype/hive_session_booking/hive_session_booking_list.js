frappe.listview_settings["Hive Session Booking"] = {
	add_fields: ["status"],
	get_indicator: (doc) => hive.indicator(doc.status),
};
