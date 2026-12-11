# Generated notebook paper

One static image derived from the 2026-10-11 imagegen notebook sheet; used by the native Python/Tk client, not remote-loaded at runtime.

- `texture.png`: 512 × 512 seamless 64-color palette tile of ordinary school notebook paper, restrained fine grain, even overhead light (~193 KB on disk, 0.75 MB decoded). Tiled at native 1:1 grain for any window size without upscaling. No text, borders, or ruling.
- The earlier unused `torn-strip.png` reference (1.38 MB) was removed from runtime/release assets because buttons and sheets use `texture.png` with cached torn silhouettes and neutral edge shadows.

The first warm handmade-paper generation was replaced following the user's clarification that this should be normal exercise-book paper. Final original imagegen results: `exec-fc35ebf7-e5db-44e6-b28f-8537cee2d433.png` and `exec-ffc0d4d0-87a3-4de3-9709-16f12c32b376.png` in the session's generated_images directory; originals retained. Prompts specified smooth thin 70 gsm paper, nearly white color, subtle grain, no parchment texture, no text/grid; the strip explicitly requested true transparency and delicate torn edges.

Notebook grid and binding holes are native static Canvas geometry. Button paper has no grid, colored wash, hatching or underlines. Normal, three raised variants and pressed paper images are cached by size. Hover loops the three raised variants every 140 ms, keeping the lettering still; playback only swaps a cached image. All buttons share the same soft neutral shadow at rest, with a small depth change on hover/press. Selected tabs and keyboard focus use the raised paper pose; ordinary primary actions keep the resting pose.

The hover timer stops on leave, press, disable, unmap/minimize or destruction. The existing Animation → Off setting also keeps button hover static. No image processing runs during playback.

Menu and Play cards opt into `PaperPanel(torn=True)`: a cached `strip-sheet`
silhouette with a wider soft shadow. The existing canvas continues the parent
notebook grid around its transparent edges, aligned to the card's position.
Only size changes generate bitmaps; moving the card updates grid phase. Button
shadows use the same silhouette/blur composition, with slightly stronger opacity.

Input fields use a cached `strip-entry` variant through `PaperEntry`, with a native Tk editor inset from every edge. A soft neutral inner shadow follows the torn silhouette, slightly deeper at the top and left; it is clipped to the paper mask and baked once per size. Text/caret use red pen ink; selection is pale rose and disabled text is muted. There is no bottom line or focus underline. The editor background matches the texture's average color, computed once when assets load. Input fields have no animation timer or per-keystroke image processing.
