// Dragging a session in the calendar moves it through the same checks as the Agenda Builder.
frappe.views.calendar["Hive Session"] = {
	field_map: {
		start: "starts_at",
		end: "ends_at",
		id: "name",
		title: "title",
		allDay: "allDay",
		status: "session_type",
	},
	filters: [{ fieldtype: "Link", fieldname: "event", options: "Hive Event", label: __("Event") }],
	style_map: {
		Keynote: "danger",
		Workshop: "warning",
		Panel: "info",
		Break: "default",
		Lunch: "default",
	},
	get_events_method: "frappe.desk.calendar.get_events",
	update_event_method: "event_hive.api.move_session",
};
