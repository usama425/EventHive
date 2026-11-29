"""QR codes as SVG. PyQRCode ships with Frappe (it draws the two-factor login codes) and its SVG output needs
no image library, so tickets, badges and the booking page work on a plain Frappe install."""

from base64 import b64encode
from io import BytesIO


def svg(text: str, scale: int = 6, dark: str = "#111827", light: str = "#ffffff", fixed_size=False) -> str:
	"""An SVG QR code. Without ``fixed_size`` it has only a viewBox, so CSS decides how big it is."""
	from pyqrcode import create

	code = create(str(text), error="M")
	stream = BytesIO()
	try:
		code.svg(
			stream,
			scale=scale,
			module_color=dark,
			background=light,
			quiet_zone=2,
			xmldecl=False,
			svgns=True,
			title=None,
			svgclass="hive-qr",
			lineclass=None,
			omithw=not fixed_size,
		)
		return stream.getvalue().decode()
	finally:
		stream.close()


def data_uri(text: str, scale: int = 6) -> str:
	"""For <img src> in print formats (PDF renderers want a size, so it has one)."""
	return "data:image/svg+xml;base64," + b64encode(svg(text, scale=scale, fixed_size=True).encode()).decode()
