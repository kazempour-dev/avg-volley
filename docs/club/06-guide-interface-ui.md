# UI / UX guide for avgvolley.ch

## Site map (main menu)
1. **Accueil / Home** – hero with team photo and tagline, next match with countdown, last 3 results, standings with AVG highlighted, sponsor strip.
2. **Équipe / Team** – roster (only players who consented), coach, staff.
3. **Matchs** – full schedule and results for the season, link to the ICS calendar ("Add to my calendar").
4. **Classement / Standings** – live table from Swiss Volley, with a link to the official Game Center.
5. **Galerie / Gallery** – albums by season and event; Match Day posters in their own album.
6. **Le Club** – history, palmarès (trophies), values, committee, documents (statuts, règlement).
7. **Partenaires / Sponsors** – logos, thank-you text, "Become a sponsor" button.
8. **Rejoindre / Join** – training times, hall map, membership form.
9. **Contact** – form, phone, social links, hall address with map.

**Footer (every page):** mentions légales · politique de confidentialité · conditions d'utilisation · statuts · Facebook / Instagram · © Afghan Volleyball Genève.

## Language switcher
- Four languages: FR (default in Geneva), FA, EN, DE. Always visible in the header, showing the language names (Français, فارسی, English, Deutsch), not flags.
- Persian pages use `dir="rtl"` and a Persian font (e.g. Vazirmatn). Mirror the layout; keep numbers and scores left-to-right.
- The French versions of the legal texts are binding; translations carry a note saying so.

## Visual identity (from the logo and kits)
| Role | Colour |
|---|---|
| Primary (kit) | Black `#111111` |
| Accent (kit, posters) | Gold `#F5B700` |
| Logo blue | `#2F3BD9` |
| Logo red (flames) | `#D81E2C` |
| Background | Off-white `#FAFAF7` |

Use gold for buttons and highlights, black for header/footer, and keep blue and red for the logo and small accents. Check contrast with a WCAG checker (gold text on white fails; use gold on black instead).

## Animations
- Fade and slide content in on scroll; count the score and points up when the standings come into view.
- Matchday countdown in the hero.
- Light hover effects on cards and gallery images (zoom 1.03).
- Respect `prefers-reduced-motion`: turn all motion off for users who ask for it.
- No autoplaying sound. Keep animations under 400 ms.

## Accessibility and quality
- Every image has an `alt` text (e.g. "AVG team photo, December 2026").
- Minimum font size 16 px. All forms usable by keyboard. Visible focus outlines.
- Images served as WebP with width/height set; lazy-load gallery images.
- Target Lighthouse score above 90 on mobile.
- Mobile first: most visitors come from Facebook and Instagram on their phones.

## Forms
- Contact form: name, e-mail, subject (Join the team / Sponsorship / Match / Other), message, consent checkbox linking to the privacy policy, honeypot field + rate limiting against spam.
- After sending: confirmation message on screen and an automatic confirmation e-mail.

## Admin panel
- Simple: Matches, Players, Gallery, Sponsors, Messages, Pages.
- A "Sync Swiss Volley" button that pulls the latest results from the ICS feed.
- Photo upload resizes automatically (max 1600 px) and strips GPS location data from the files.
