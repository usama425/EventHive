frappe.listview_settings["Hive Announcement"] = {
	add_fields: ["status"],
	get_indicator: (doc) => hive.indicator(doc.status),
};
