# Style

How to design a `mad-illustrate` page. Every page gets its own look, drawn from its topic; what stays constant is the quality bar below. [`template.html`](template.html) and [`example-git-cleanup.html`](example-git-cleanup.html) show that bar met once, in one look (Nunito, green and orange): match their clarity and restraint, and give the new topic a look of its own.

## Mood

Friendly, calm, confident. Generous space, few elements, soft fields of colour. Kind, never childish: no emoji, no mascots, no jokes in headings.

## Type

Pick a pairing that suits the topic from Google Fonts, with system fallbacks: a characterful heading face (rounded for friendly tooling, a slab for hardware, a humanist serif for history or language) and a highly readable body face. Body 16–17px with lines under 66 characters; headings 32–52px. A system monospace for code. Headings state the point ("A branch is a label; a worktree is a folder"), not a category ("Concepts").

## Colour

Take the palette from the topic's own world: a tool's brand colours, the colours of the physical thing, a mood the subject suggests. Choose three roles and keep each to one meaning across the page and every drawing:

- **Main**: the central thing, safe, correct.
- **Accent**: attention: the user's own work, a warning, the thing to look at.
- **Muted**: finished, gone, safe to ignore.

Add a pale tint of the main colour for backgrounds behind drawings and notes. Define everything as CSS variables with `light-dark()` so the page reads well in light and dark themes.

## Drawings

Inline SVG only, written by hand: `viewBox` sized to the content, no libraries, no images, no `<style>` or `<script>` inside.

- **Vocabulary first.** One shape per recurring thing, reused in every drawing so the reader learns it once. Example from the git page: thick line = main; circle = commit; curved line = branch; pill = branch label; folder = worktree; dashed outline = gone; tick badge = safe.
- **Few shapes, big.** Three to eight shapes per drawing, thick rounded strokes, rounded corners. Let the topic set the drawing's character (flowing curves for data moving, crisp boxes for machines), with the same simplicity.
- **Label in place.** Short labels (one to four words), 13–15px, on or beside the shape. No legends.
- **One claim per drawing.** A drawing shows one thing happening: a before and after, a match, a path. Put it in `<figure>` with a `<figcaption>` stating the claim, and give the `<svg>` `role="img"` and an `aria-label` with the same claim.
- **Show the mechanism.** Draw what moves or changes (the arrow that copies, the label that gets crossed out), not a box with the concept's name in it.
- **Theme-safe colour.** Use `fill="var(--main)"`-style attributes so dark mode follows.
- **Gotcha drawings** go side by side: the expected case and the surprising one, split by a dashed line.

## Layout

Vary the layout with the content: steps as picture-and-text pairs, a timeline, a single large diagram with numbered callouts, cards in a grid. Constant across every page:

- Works at 400px wide with no sideways scroll; long code scrolls inside its own box.
- A Copy button on every command or code block.
- A row of section links near the top when there are more than three sections.

## Words

- One idea per sentence; one term defined once, where it first appears.
- Name every flag, symbol and output marker the reader will meet (`--prune`, `-`, `+`, `[gone]`, `??`).
- Use the user's real names and numbers as examples.
- A warning or exception goes in a visually distinct note, right beside what it warns about.
