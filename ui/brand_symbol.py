"""Reusable Canvas primitive for the MarwanaOS geometric core symbol."""


def draw_marwana_core(canvas, center_x, center_y, radius, *, accent="#C6B895", highlight="#D8D9D5"):
    """Draw the Scientific Minimalism core without owning canvas state or timing."""
    canvas.create_oval(center_x - radius, center_y - radius, center_x + radius, center_y + radius,
                       outline=accent, width=2)
    inset = radius * .62
    canvas.create_polygon(center_x, center_y - inset, center_x + inset, center_y,
                          center_x, center_y + inset, center_x - inset, center_y,
                          outline=highlight, fill="", width=2)
    canvas.create_oval(center_x - 3, center_y - 3, center_x + 3, center_y + 3,
                       fill=accent, outline="")
