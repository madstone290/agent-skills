---
name: mad-illustrate
description: Explain something the user didn't get as a friendly illustrated HTML page, one simple drawing per idea.
disable-model-invocation: true
argument-hint: "What should I explain? (blank = the last thing I said)"
---

Turn a topic the user found confusing into one **picture-book explainer**: an HTML page where every idea gets a small, kind drawing beside a plain explanation. The reader is smart but new to the topic; the page should feel like a patient friend drawing on a napkin.

The topic is the argument, or, when blank, whatever in this conversation the user just asked about. Write the page in the language the user is chatting in.

## Steps

1. **Gather the real material.** Collect the actual facts from this conversation and the workspace: the exact commands, file names, output, numbers, and decisions. Run read-only commands to confirm anything you would otherwise guess. Done when every example on the page will be a real one from the user's own situation, never a made-up placeholder.

2. **Plan the story as the reader's questions.** List the questions a newcomer would ask, in the order they would ask them, and give each one section. The usual arc:
   - **Hero**: one drawing that tells the whole story at a glance, under a title and a one-sentence lead.
   - **Concepts**: the two or three words the rest depends on, each defined once, side by side.
   - **Steps**: one per command or action, each a pair: drawing on one side; on the other a small "Step N" tag, a heading that states what the step achieves, the command in a code box, and what each flag or part means.
   - **Gotcha**: the one surprising thing (why the obvious approach fails) as its own before/after drawing.
   - **Doing it**, **undoing it** if it is risky, and **what happened**: the real result, shown as simple bars.

   Done when every question has a section and no section answers two.

3. **Design a fresh look.** Read [`STYLE.md`](STYLE.md). From the topic, choose a font pairing, a palette with one meaning per colour, and a drawing vocabulary of one shape per recurring thing; write the choices down before drawing. Done when every noun that appears in two or more sections has a fixed shape and colour, and the look fits this topic rather than repeating the last page's.

4. **Write the page.** Write it from scratch in the look from step 3. [`template.html`](template.html) and [`example-git-cleanup.html`](example-git-cleanup.html) are references for the quality bar (how concise, how simple the drawings, how much each section explains); borrow their techniques freely and give the page its own fonts, colours and layout. Draw each picture as inline SVG with the vocabulary from step 3, labels written on the drawing itself. Write short sentences; explain every flag, option and symbol the reader will see; turn a warning into a `.note`. Done when every command has a Copy button, every section has a drawing, and every term is defined before it is used.

5. **Check and deliver.** Check every claim against what you ran or read, at 400px and 1200px widths and in dark mode if this session offers a browser. Then publish it as a private artifact if an artifacts tool is available, following that server's guide; otherwise save it as an HTML file and give the user its full path. Finish with one line on what the page covers and the link or path.
