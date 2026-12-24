# Design

**Idea:** a report is a deck, and the sources are the ground. A sentence stands on one leg for each source.

- The page has two halves. Above the line, light: what the report says. Below, earth: what it stands on.
- The deck between them is the whole report: one piece for each sentence, in order. The same sign follows each sentence,
  is in the counts, in the list of old reports and in the logo.
- Press a sentence: its piece turns yellow and the ground shows the exact words.
- A sentence that stands well has no decoration except its small sign. Only doubt is marked in the text.

- The first page works in the same way: the newest report (or the example) stands on its ground in the lower half, small and alive.
  Earlier reports are drawn as small decks below it.
- Try to prove a sentence wrong, and its piece shows the end: it stands on firm ground (a line under the legs), its legs cross, or it lies on
  the ground and its text is crossed out.
- Disagreements have their own part at the end of the report, with both values and who says them.
- The first quick answer stands in the place of the final one, with one line that says so.

**Color** (all in the first lines of `ui/app.css`): sky and ink above, earth and chalk below. Yellow is only for the exact words
of a source and the chosen sentence's piece. Rust is only for doubt, always with a shape and a word.

**Type:** Archivo, narrow and heavy, for questions and titles. Source Serif for the report and the quotes. Both are in the app.

**Motion:** new things fade in for 0.2 s. Nothing moves while a person reads. The deck keeps its places while the report grows.

**Words:** short and concrete. "Stands on nothing", not "low confidence". No percentages: the app does not know them.

Directions that were not chosen: a dark reading room with a lit quote (beautiful, says nothing about support), and type that gets
heavier with support (bold idea, tiring to read).
