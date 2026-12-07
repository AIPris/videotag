# Project diagrams

These diagrams describe the current implementation. Each folder contains an editable draw.io layout, a Mermaid version with the same content, a PNG used by the documentation, and a short scope description.

| Diagram | Preview | Editable source | Mermaid | Scope |
|---|---|---|---|---|
| How it works | [PNG](how-it-works/how-it-works.png) | [draw.io](how-it-works/how-it-works.drawio) | [Mermaid](how-it-works/how-it-works.mmd) | [User workflow](how-it-works/description.md) |
| System overview | [PNG](system-overview/system-overview.png) | [draw.io](system-overview/system-overview.drawio) | [Mermaid](system-overview/system-overview.mmd) | [Runtime components](system-overview/description.md) |
| One run | [PNG](run-pipeline/run-pipeline.png) | [draw.io](run-pipeline/run-pipeline.drawio) | [Mermaid](run-pipeline/run-pipeline.mmd) | [Run sequence](run-pipeline/description.md) |
| Video analysis | [PNG](video-analysis/video-analysis.png) | [draw.io](video-analysis/video-analysis.drawio) | [Mermaid](video-analysis/video-analysis.mmd) | [Caches and parallel work](video-analysis/description.md) |
| Feedback from edits | [PNG](feedback-states/feedback-states.png) | [draw.io](feedback-states/feedback-states.drawio) | [Mermaid](feedback-states/feedback-states.mmd) | [Edits and ownership](feedback-states/description.md) |
| Module map | [PNG](modules/modules.png) | [draw.io](modules/modules.drawio) | [Mermaid](modules/modules.mmd) | [Code responsibilities](modules/description.md) |
| Credential lookup | [PNG](credentials/credentials.png) | [draw.io](credentials/credentials.drawio) | [Mermaid](credentials/credentials.mmd) | [Login and account guard](credentials/description.md) |

## Updating a diagram

Use the code paths in its `description.md` to check the content. Edit the `.drawio` file for the published layout, and update the `.mmd` version when labels, relationships or notes change. Mermaid chooses its own layout; the PNG is exported from draw.io.

Keep text readable at documentation width, place nodes on a consistent grid, and attach arrows to deliberate sides of shapes. Route any bypass through clear space. Avoid sending connectors through unrelated boxes or adding lines for every dependency in the module map. Colors and special line styles need a legend.

Export with a white background, a 20 px border and 2× scale using draw.io Desktop. Its command-line export options are:

```text
draw.io --export --format png --border 20 --scale 2 --output <new-render.png> <source.drawio>
```

Save each export as the next unused `renders/iteration-NN.png`, inspect the image for clipping and connector collisions, then copy the accepted render to `<diagram-name>.png`. Existing documentation links use that stable filename. `iteration-01.png` preserves the image from before this refresh; later files record the revisions. Keep existing renders when making future changes.
