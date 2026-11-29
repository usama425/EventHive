frappe.listview_settings["Hive Session"] = {
	add_fields: ["status", "session_date"],
	get_indicator: (doc) => hive.indicator(doc.status),
};
