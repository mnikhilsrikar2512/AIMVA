"""Which picture files AIMVA opens. Pillow reads dozens of old formats, and most of its security fixes are in those, so
anything that comes from outside is opened with this list: another kind of file is refused before its decoder runs."""
OPENABLE = ("PNG", "JPEG", "WEBP", "GIF")
