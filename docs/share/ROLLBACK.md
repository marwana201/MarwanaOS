# MarwanaOS Share — Rollback & herstel

## Backend (Render)

### Code-rollback

1. Vorige immutable image-tag of commit in Render terugzetten en
   opnieuw deployen. De share-endpoints zijn backward compatible:
   `publish_mode` is optioneel; zonder de nieuwe code worden
   publicaties gewoon als voorheen geserveerd.

### Migratie-rollback (`0010_publish_mode`)

- Upgrade voegt alleen een **nullable** kolom toe — niet-destructief.
  Bestaande tabellen en opslag blijven onaangeroerd; precedentie:
  Supabase/object storage onaangeroerd.
- Rollback: `alembic downgrade 0009_collaboration` (dropt de kolom).
  Gevolg: publicaties die onder de nieuwe code als `snapshot` waren
  aangemaakt verliezen hun modevlag; ze gedragen zich daarna als
  legacy-docs (updates weer toegestaan). Live/publicatie-data
  zelf (documenten, versies, links) blijft intact.
- Voorzorg: draai `pg_dump`/snapshot van de share-tabellen vóór de
  eerste productie-migratie (standaard Render/Supabase-backup).

### Share-specifiek herstel

- Intrekken van één publicatie kan zonder deploy via de
  owner-API (`DELETE`/`revoke`-endpoint, admin of owner-JWT).
- Alle share-links direct doodmaken is **niet** supported zonder
  codewijziging; per-publicatie intrekken is de officially route.

## Website (Cloudflare Pages)

1. Pages → Deployments → vorige deployment "Rollback" (of
   `git revert` van de share-commit + push).
2. De drie `functions/`-routes verdwijnen mee; `/les/<token>` geeft
   daarna de standaard 404-pagina van de site. Bestaande pagina's
   en SEO blijven onaangeroerd.
3. Env-vars (`SHARE_BACKEND_URL`, `SHARE_PROXY_KEY`) mogen blijven
   staan — zonder de functions doen ze niets.

## Desktop

- De share-feature is additief: zonder `core.connected`-support of
  zonder login toont de Delen-dialoog een nette fout/status; er is
  geen destructief pad. Bij problemen: whiteboard-exe herbouwen
  van de laatste bekende-good spec.

## Credentials

- `MARWANA_SHARE_PROXY_KEY` / Pages `SHARE_PROXY_KEY` zijn
  onderling gekoppeld. Bij rotatie: **eerst** backend env updaten,
  **dan** Pages env — in omgekeerde volgorde valt XFF-trust weg
  (alleen effect: rate-limits worden grover, geen outage).
- De proxy-key is een gedeeld secret, geen gebruikerscredential;
  compromise ⇒ roteer beide zijden.
