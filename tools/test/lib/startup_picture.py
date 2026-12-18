"""Recognize the two graphical unlock fields in an RGB screenshot, without OCR."""


def unlock_field(rgb, width, height):
    # The size in physical pixels varies with Plymouth's device scale. Look
    # for two long, aligned edges around the dark field. The background art
    # alone, a boot logo, or the text-only password prompt must not pass.
    def pixel(x, y):
        pos = (width * y + x) * 3
        return rgb[pos:pos + 3]

    for lake in (False, True):
        centre = width // 2 if lake else round(width * .0765 + min(width * .20, height * .35))
        gap = round(min(width, height) * .10)
        columns = (centre - gap, centre, centre + gap)

        def edge(x, y):
            r, g, b = pixel(x, y)
            if lake:
                return min(r, g, b) > 133 and max(r, g, b) - min(r, g, b) < 40
            return r > 135 and 65 < g < 170 and 40 < b < 119 and r > g + 48

        top = None
        for y in range(height // 2, height * 3 // 4):
            if not all(edge(x, y) for x in columns):
                continue
            if top is not None and y - top >= 30:
                # Just below the top edge, clear of text, cursor and icons.
                inside = top + (y - top) // 8
                if all(max(pixel(x, inside)) < 85 for x in columns):
                    return True
            top = y
    return False
