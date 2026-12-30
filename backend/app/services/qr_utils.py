from __future__ import annotations

import io
from urllib.parse import quote


def make_qr_svg(url: str) -> str:
    """Return a scannable SVG QR code using qrcode if installed, else a clean downloadable placeholder badge."""
    try:
        import qrcode
        import qrcode.image.svg

        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
        buf = io.BytesIO()
        img.save(buf)
        return buf.getvalue().decode("utf-8")
    except ImportError:
        safe = quote(url, safe=":/?=&")
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 220" width="220" height="220">'
            f'<rect width="220" height="220" fill="#ffffff" stroke="#e2e6ed" stroke-width="2" rx="8"/>'
            f'<text x="110" y="96" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#172030">QR generator package</text>'
            f'<text x="110" y="116" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#4b5563">pip install qrcode</text>'
            f'<text x="110" y="142" text-anchor="middle" font-family="monospace" font-size="9" fill="#6b7280">{safe[:34]}</text>'
            f'</svg>'
        )
