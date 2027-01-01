# Product 3D viewer: plan

Status: approved plan, not built. For PRD CAT-09 ("View in 3D" on the product page), phase S4.

## Decisions (23 December 2026)

| Subject | Decision |
|---|---|
| When | Built in S4, once Akhil sends two real compressed sample models: one cabinet and one sofa |
| Library | Google's model-viewer, hosted by us |
| AR ("view in your room") | Later |
| Model of another size or finish | Show it, with the note "Shown in a different size or finish" |
| Model size | A hard limit of 5 MB after compression (C13 in `INTEGRATION.md`) |
| gzip | On for static files |

The first "View in 3D" button is on `feature/view-in-3d`. It links straight to the `.glb` file, so that branch stays unmerged until the viewer is ready.

## Library

- **model-viewer 4.4.0** (9 October 2026, Apache 2.0), pinned, in `static/vendor/model-viewer-4.4.0/` with its licence and a checksum. No CDN.
- **Decoder.** The planner's pipeline compresses geometry with Meshopt, and textures are WebP (`EXT_texture_webp`, C13), which browsers read without a decoder. By default model-viewer leaves Meshopt off, so we host the Meshopt decoder and set `meshoptDecoderLocation` to our copy. There is no KTX2 decoder to host. model-viewer would load one from a Google CDN if a model had KTX2 textures, so models must not have them.
- The file ends with a source-map comment. `collectstatic` stops on the server when the map is missing, so remove that line and record the change beside the licence, or add the 4.7 MB map.

## Loading

- The button is a real `<button>`, shown only when JavaScript runs. It follows the rules already on `feature/view-in-3d`: planner on, a model for the variant or else the product, looked up on the server, and left out if the planner fails.
- Nothing 3D loads before the tap: no script tag, preload or model request. The tap opens the dialog, then loads the script, then the model.
- While loading: the model's thumbnail (`poster_url`, C13), or else the product's first photo, with "Loading 3D view" and a progress bar.
- If it fails: "The 3D view couldn't load. Please try again." with Try again and Close. This covers the script, the model, no WebGL and lost graphics.
- Closing removes the viewer, to free the phone's memory.

## Layout and access

- Full screen up to 900 px; a large centred dialog from 901 px.
- The X, Esc and the phone's Back button close it, with the picture viewer's history entry and scroll lock. Focus returns to the button.
- One finger rotates and a pinch zooms. Arrow keys rotate; Page Up and Page Down zoom.
- A text description for screen readers. No automatic rotation.

## Variants

The dialog opens the chosen variant's model, or else the product's. With the product's model it shows "Shown in a different size or finish".

## Files

- Models (`planner/models/<sha256>.glb`) and thumbnails (`planner/thumbs/<sha256>.webp`) are in the store's public media storage: `/media/` in development, the public bucket on servers. Not in `static/`.
- Content types: `model/gltf-binary` (`.glb`) and `model/vnd.usdz+zip` (`.usdz`).
- CORS: the public bucket's rule in `DEPLOYMENT.md` covers the viewer. Production's address must be added to it.
- CSP: the site has none. A future one needs `worker-src blob:`, `'wasm-unsafe-eval'` and the bucket in `connect-src`.

## Size

| | Size |
|---|---|
| The product page's own CSS and JavaScript now | About 30 KB compressed, and a 90 KB font |
| Added before the tap | A few KB |
| model-viewer, after the tap | 289 KB compressed (1,069 KB uncompressed) |
| Model, after the tap | Targets: 1.5 MB for cabinets, 3 MB for large furniture. Limit: 5 MB |
| Meshopt decoder, after the tap | To be measured |

## AR, later

- **Android (Scene Viewer):** needs an ARCore phone and an HTTPS `.glb`; Google recommends 10 MB or less. Its list of supported extensions doesn't include Meshopt, so we shouldn't rely on it. Check WebP textures when AR starts.
- **iPhone (Quick Look):** needs a `.usdz`. model-viewer can convert a `.glb` by itself; check that with WebP textures when AR starts.
- So AR needs an uncompressed `.glb` and a `.usdz` per product (the fields that are `None` in C13 until then), the scale fixed at 100%, and tests on real phones.

## From Akhil

1. Two real compressed sample models: one cabinet and one sofa.
2. `get_model_info` and the 5 MB limit (C13).
3. Later, for AR: the uncompressed `.glb` and the `.usdz`.

## Tests

- No script tag, preload or model request on the page before the tap.
- The button and dialog show only with a model, and not when the planner is off or fails.
- Variant and product fallback, with the note.
- The loading picture: `poster_url`, or else the product's first photo.
- The dialog's labels, close button, loading and error text; the script's handling of the X, Esc, Back, focus and clean-up.
- The vendored files match their checksums, the licence is there, and the decoder address is ours. The sample models have no KTX2 textures.
- Content types, and `collectstatic` with server settings.
- Both full suites, planner on and then off.

These can't prove that a model displays or that touch works. Check that by hand on an Android phone and an iPhone.
