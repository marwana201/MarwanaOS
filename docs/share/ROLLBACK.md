# MarwanaOS Share — Rollback & herstel

## Backend (Render)

### Code-rollback

1. Vorige immutable image-tag of commit in Render terugzetten en
   opnieuw deployen. De share-endpoints zijn backward compatible:
   `publish_mode` is optioneel; zonder de nieuwe code worden
   publicaties gewoon als voorheen geserveerd.

### Migratie-rollback (`0011_client_token` + `0010_publish_mode`)

- Beide upgrades voegen alleen **nullable** kolommen toe —
  niet-destructief. Bestaande tabellen en object storage blijven
  onaangeroerd.
- Rollbackvolgorde (omgekeerd): `alembic downgrade 0010_publish_mode`
  dropt index `uq_shared_doc_client_token` + kolom `client_token`;
  `alembic downgrade 0009_collaboration` dropt `publish_mode`.
  Gevolgen:
  - `client_token`-verlies: lopende idempotency-sleutels van de
    desktop-client werken niet meer; een retry na rollback kan een
    nieuwe publicatie aanmaken i.p.v. replay. Publicaties zelf
    (documenten, links, versies) blijven intact.
  - `publish_mode`-verlies: snapshot/live-vlaggen vallen terug op
    legacy-Gedrag (updates weer toegestaan). Publicatie-data blijft.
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
