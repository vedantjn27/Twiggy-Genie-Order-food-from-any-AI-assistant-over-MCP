# Twiggy Genie asset manifest

## Dashboard mascot

`public/assets/brand/genie-chef.png` is an original transparent ImageGen illustration of an orange chef-genie carrying a lime serving dish. It is used in the brand, dashboard sidebar, chat avatars/empty state and tracking chat link. Existing restaurant illustrations are reused in chat suggestions, cart items and order receipts; they remain illustrative rather than exact dish photographs.

## Restaurant thumbnail update

The 18 open Bengaluru restaurants now have individually selected illustrations. R001, R025 and R043 reuse the existing dosa, Indian spread and paneer/rice imagery. Fifteen original ImageGen food photographs in `public/assets/food/restaurants/` cover the remaining menus: rasmalai, gulab jamun, fruit custard, a dessert platter, peanut chikki, Hakka noodles, chilli paneer, vegetable Manchurian, pav bhaji, dabeli, bhel puri, chole bhature, aloo paratha, dal makhani and idli/sambar. The editorial mapping is in `src/discovery/restaurant-photos.ts` and is used by both Explore cards and menu headers. Cuisine-only galleries retain the existing category images. Restaurant availability, dishes, prices and dietary eligibility still come from the backend; illustrations do not guarantee ingredients or allergen safety.

Phase 0, 27 December 2026. The four supplied HTML files are design references. The public site will use the local files listed below. The original HTML, source downloads, preview sheets and temporary Chrome profiles stay outside the public directory. The ignored review directory is `.tmp/media-check/`.

## Verification

- Downloaded 11 videos and 12 source images. All decoded with PyAV. The 11 clips have no audio tracks. Each video's decoded frame count matched its declared count.
- Checked six additional embedded WebP cards in the pasta reference. All six decoded.
- Verified the 32 prepared files in local Chrome over loopback HTTP. All 21 images loaded. All 11 videos played, paused and sought to their midpoint. Every asset drew to a canvas and allowed pixel reads. Mobile playback, scroll performance and reduced-motion behavior will be tested with the implemented page.
- The referenced CloudFront files and Higgs image endpoints responded to range requests. The local posters use the original PNG sources, converted to WebP at up to 1920 px wide. The eight landscape videos retain 1080p resolution. The three portrait clips retain 640 ? 1000 resolution. The pasta pour was converted from HEVC to H.264 with a one-second keyframe interval and fast start. Its duration is 8.04 seconds.
- Every source uses a URL supplied in the HTML or the original image URL inside the proxy parameter. The source links below identify the exact assets. No remote requests are needed at runtime.

## Local photographs and visual references

The five original PNGs were renamed in `frontend/assets/`. Three are available as WebP for the app. These photographs illustrate food categories. The catalog has no dish or restaurant image fields.

| Original screenshot suffix | Renamed PNG | Intended use |
|---|---|---|
| 010111.png | `assets/burger-assembly-orange.png` | Hero fallback and burger illustration |
| 010124.png | `assets/paneer-rice-bowl.png` | Paneer or rice illustration |
| 010138.png | `assets/indian-thali-spread.png` | Indian food discovery |
| 010155.png | `assets/mobile-food-assistant-reference.png` | Mobile layout reference only |
| 010212.png | `assets/tiffinstash-packaging-reference.png` | Packaging reference only, visible TiffinStash branding |

The supplied palette and dashboard concept screenshots guide the visual system and responsive layout. They are reference artwork. The mobile concept and the packaging screenshot stay outside the public assets. The catalog currently exposes Biryani, Chinese, Desserts, Healthy, North Indian, Seafood, South Indian and Street Food. Use the current list from `/api/meta` for links. Use a neutral food illustration for dishes without a reliable image match.

## Scene plan and source files

| Reference | Landing page use | Adaptation |
|---|---|---|
| Burger Stack | Hero assembly, ingredient reveal and close-up | Rebuild the pinned canvas and scroll timing with Twiggy copy, cream framing and an Ask Genie action. |
| Orchard Pie | Transition to preferences and dessert imagery | Apply editorial pacing and parallax. Limit the saturated blue to the image area and use cream for the surrounding text. |
| Peanut Pasta | Pouring transition into food discovery | Use the pour, ingredient images and unbranded pasta boxes to illustrate flavour. The current catalog contains no pasta dishes. |
| Seoul Street Menu | Cuisine panels and interactive food reveals | Use video-triggered transitions with Twiggy captions. The food imagery is illustrative. Only link to actual catalog cuisines. |

All paths below are relative to `frontend/public/assets/`. The three food files are derived from the local PNGs above.

| Local file | Source | Output | Size |
|---|---|---|---:|
| `posters/burger-ingredients.webp` | [burger-stack](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_185633_233ef90f-8e7e-4053-b048-5912caa9ab42.png) | 1920 ? 1086, WebP | 68,800 B |
| `posters/burger-plinth.webp` | [burger-stack](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_185641_f515eecd-aa12-4321-bd19-745355e006db.png) | 1920 ? 1086, WebP | 184,428 B |
| `videos/burger-assembly.mp4` | [burger-stack](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_185835_f1253cbc-996a-490c-905d-677c6da14425.mp4) | 1920 ? 1080, H.264, 106 frames | 2,795,974 B |
| `videos/burger-layers.mp4` | [burger-stack](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_185836_305ff7ff-0eaa-40a9-8ebd-80013923a8f3.mp4) | 1920 ? 1080, H.264, 106 frames | 2,766,278 B |
| `videos/burger-sauce.mp4` | [burger-stack](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_185838_789c527a-dfa7-4c0e-b4c7-0dfcd9f9d5cc.mp4) | 1920 ? 1080, H.264, 106 frames | 3,729,114 B |
| `videos/orchard-pie.mp4` | [orchard-pie-scroll](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261218_120245_5b94aaa4-af86-4b1f-a152-a309b563b1b3.mp4) | 1920 ? 1080, H.264, 178 frames | 8,790,047 B |
| `posters/orchard-apples.webp` | [orchard-pie-scroll](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261218_120109_18f5a787-4b33-4912-82c6-a4c0150fa056.png) | 1920 ? 1086, WebP | 107,098 B |
| `videos/fusilli-box.mp4` | [peanut-pasta](https://d2ol7oe51mr4n9.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/80d3d778-181d-47ea-ae73-447321c03700.mp4) | 640 ? 1000, H.264, 101 frames | 845,905 B |
| `videos/rigatoni-box.mp4` | [peanut-pasta](https://d2ol7oe51mr4n9.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/8473a97f-f435-44a4-b391-1ea3ca80027b.mp4) | 640 ? 1000, H.264, 101 frames | 750,521 B |
| `videos/spaghetti-box.mp4` | [peanut-pasta](https://d2ol7oe51mr4n9.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/b7964d5c-8321-4f4d-b439-3f36d1a3a441.mp4) | 640 ? 1000, H.264, 101 frames | 821,462 B |
| `videos/pasta-pour.mp4` | [peanut-pasta](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261219_092544_4e2e4cd2-4881-422d-baca-4092fef88295.mp4) | 1920 ? 1080, H.264, 193 frames | 4,404,569 B |
| `posters/pasta-sauce.webp` | [peanut-pasta](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261219_091847_dab2d687-6e8e-4ed5-b92b-5e5ebd219567.png) | 1920 ? 1086, WebP | 50,688 B |
| `posters/pasta-bowl.webp` | [peanut-pasta](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261219_091848_59932bdd-b3f6-478c-816e-0ace4d17340d.png) | 1920 ? 1086, WebP | 65,444 B |
| `posters/pasta-ingredients.webp` | [peanut-pasta](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261219_091850_ebd2b979-19da-4e77-9170-52d67ee7d696.png) | 1920 ? 1086, WebP | 111,386 B |
| `videos/seoul-rice.mp4` | [seoul-street-menu](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_184711_d059fa76-242b-4d56-897a-73776729d4f7.mp4) | 1920 ? 1080, H.264, 106 frames | 5,203,438 B |
| `videos/seoul-dumplings.mp4` | [seoul-street-menu](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_184714_1d925bed-7735-4b54-88fb-7e8dd1e6fd54.mp4) | 1920 ? 1080, H.264, 106 frames | 4,287,237 B |
| `videos/seoul-chicken.mp4` | [seoul-street-menu](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_184718_b4dc50b9-9931-46a3-929a-765435f3cb91.mp4) | 1920 ? 1080, H.264, 106 frames | 6,213,904 B |
| `posters/rice-bowl.webp` | [seoul-street-menu](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_184531_4c1d66bb-d81d-4b3f-a4df-5b0837613dc9.png) | 1920 ? 1086, WebP | 120,880 B |
| `posters/dumpling-basket.webp` | [seoul-street-menu](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_184537_8af92c4e-97aa-4845-a6ca-0ce8ff63b28f.png) | 1920 ? 1086, WebP | 190,536 B |
| `posters/chicken-pan.webp` | [seoul-street-menu](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_184544_ef140212-c090-4256-a78a-b814a7214469.png) | 1920 ? 1086, WebP | 146,494 B |
| `posters/empty-bowl.webp` | [seoul-street-menu](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_184622_013f0a17-3d41-49a1-882a-6078dee5193c.png) | 1920 ? 1086, WebP | 116,012 B |
| `posters/empty-basket.webp` | [seoul-street-menu](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_184624_3c9880c6-a7ed-4338-865e-1dee58fff0a8.png) | 1920 ? 1086, WebP | 231,722 B |
| `posters/chicken-flame.webp` | [seoul-street-menu](https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20261212_184626_0ba33727-a4ae-48c6-956b-b7b21f6a337d.png) | 1920 ? 1086, WebP | 171,410 B |
| `food/burger-assembly-orange.webp` | burger-assembly-orange.png | 1007 ? 762, WebP | 41,182 B |
| `food/paneer-rice-bowl.webp` | paneer-rice-bowl.png | 758 ? 761, WebP | 135,164 B |
| `food/indian-thali-spread.webp` | indian-thali-spread.png | 947 ? 756, WebP | 199,710 B |
| `posters/spaghetti-box.webp` | peanut-pasta.html, embedded card 1 | 700 ? 1094, WebP | 28,562 B |
| `posters/rigatoni-box.webp` | peanut-pasta.html, embedded card 2 | 700 ? 1094, WebP | 29,924 B |
| `posters/fusilli-box.webp` | peanut-pasta.html, embedded card 3 | 700 ? 1094, WebP | 31,578 B |
| `posters/spaghetti-detail.webp` | peanut-pasta.html, embedded card 4 | 700 ? 1207, WebP | 65,466 B |
| `posters/rigatoni-detail.webp` | peanut-pasta.html, embedded card 5 | 700 ? 1083, WebP | 61,610 B |
| `posters/fusilli-detail.webp` | peanut-pasta.html, embedded card 6 | 700 ? 1064, WebP | 55,978 B |

## Phase 1 additions

The Explore screen uses three original ImageGen photographs and a frame exported from the supplied Orchard Pie clip. The images illustrate cuisine categories.

| Local file | Source | Output |
|---|---|---|
| `food/biryani.webp` | Original biryani photograph | 900 × 600 |
| `food/masala-dosa.webp` | Original dosa photograph | 900 × 600 |
| `food/fish-curry.webp` | Original fish curry photograph | 900 × 600 |
| `food/apple-pie.webp` | Orchard Pie, frame 160 | 960 × 540 |

The four Fontsource variable fonts and their OFL license files are in `public/assets/fonts/`. The original Phase 0 inventory covers 32 media files. The four additional photos bring the total to 36.

## Pasta packaging and fonts

Phase 10 uses the prepared files directly from `/assets/`. All 11 MP4 files pass the installed MP4Box parser and expose H.264 decoder configuration, valid timed samples and sync frames. This is a non-browser compatibility check; playback and visual inspection of the implemented scenes remain deferred. The landing page adds no external media requests and requires no further asset downloads. Packaging retains its pasta names and the previously removed wordmark stays absent. Original source pages are not embedded or served.

The three portrait clips and six stills keep the pasta packaging and the names Fusilli, Rigatoni and Spaghetti. The Noccio wordmark was removed without a replacement name. The videos use a fixed repair over the lettering and H.264 encoding. Each retained 101 frames at 24 fps. The six stills were edited with ImageGen and exported as WebP at 700 px wide. The edits may vary slightly in texture and framing. The box and detail views are available for the landing page. Use them as food imagery, since the supplied catalog has no pasta dishes.

The reference files embed WOFF2 fonts. Burger Stack uses Castoro and Jost. Orchard Pie uses Fraunces and Outfit. Peanut Pasta uses Anton and Noto Serif Display. Seoul Street uses Gelasio, Montserrat and Inter. Phase 1 will source the requested Bricolage Grotesque, Fraunces, Plus Jakarta Sans and JetBrains Mono with their license files. The reference scripts use [Lenis](https://unpkg.com/lenis@1.1.13/dist/lenis.min.js) and [MP4Box](https://unpkg.com/mp4box@0.5.2/dist/mp4box.all.min.js). Both responded. Use compatible npm packages when implementing the motion.

The references were supplied for adaptation. Their URLs establish provenance. The HTML provides no explicit redistribution license for the external food media. Confirm publication rights before public release or substitute original Twiggy visuals. Generate original branding, mascot, tracking artwork and missing cuisine images during the design phases. Keep original source attribution and applicable font and package licenses with the project.
