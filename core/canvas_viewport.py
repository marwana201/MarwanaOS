"""Document-to-screen transform for whiteboard views; independent of Tk."""
from dataclasses import dataclass

@dataclass
class Viewport:
    zoom: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    minimum: float = 0.2
    maximum: float = 4.0
    def screen_to_document(self, x, y): return ((x-self.offset_x)/self.zoom, (y-self.offset_y)/self.zoom)
    def document_to_screen(self, x, y): return (x*self.zoom+self.offset_x, y*self.zoom+self.offset_y)
    def pan(self, dx, dy): self.offset_x += dx; self.offset_y += dy
    def zoom_at(self, factor, x, y):
        before=self.screen_to_document(x,y)
        self.zoom=max(self.minimum,min(self.maximum,self.zoom*factor))
        self.offset_x=x-before[0]*self.zoom; self.offset_y=y-before[1]*self.zoom
