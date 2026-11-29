frappe.views.calendar["Hive Event"] = {
	field_map: {
		start: "starts_on",
		end: "ends_on",
		id: "name",
		title: "event_name",
		allDay: "allDay",
		status: "status",
	},
	style_map: {
		Published: "success",
		"Sales Closed": "warning",
		Live: "info",
		Draft: "default",
		Completed: "default",
		Cancelled: "danger",
	},
	get_events_method: "frappe.desk.calendar.get_events",
};
