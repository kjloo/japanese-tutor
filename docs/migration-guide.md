# Migrate saved voice profiles and the ignore list

Back up MongoDB, voice media, and the ignore-list files before starting the
upgraded app. Import the saved voices explicitly, then verify both features
before letting users write again.

## What changes

- **MongoDB** stores app data in the Compose project’s `mongo_data` named
  volume, mounted at `/data/db`. Replacing a container or image keeps the
  data when the replacement uses the same project and volume. Changing the
  project name can make the database look empty because it selects a different
  volume. `docker compose down -v` or explicitly removing the volume deletes
  its data; ordinary shutdown does not.
- **Saved clone profiles** move from `voices.json` to MongoDB’s
  `voice_profiles` collection, including profile IDs, moods, transcripts,
  audio-edit recipes, and media keys. The original and edited reference WAVs
  and clone avatars are files in *local S3*, the app’s filesystem-backed store,
  not a network S3 service. By default these live at `data/voices/` on the host
  and `/data/voices` in Docker. Keep this directory with the database backup.
  The learner avatar is not imported from `voices.json`; preserve it if you
  change media directories.
- **Known words** move from the checkout-root `.ignorelist.json` seed to
  `server/.ignorelist.json`; the tracked example is now
  `server/.ignorelist.example`. The upgraded API uses the new file to seed
  MongoDB’s `word_list` only if no document exists and the seed is nonempty.
  An existing document, even one with an empty `words` array, is authoritative.

## Prerequisites

- Use the checkout root and a Bash-compatible shell. Have Make, a running
  Docker Engine with Compose, and Python 3.13 on the host for the import, even
  if you run the app in Docker. Have the dictionary archives from Git LFS;
  for a local API also have FFmpeg. No MLX sidecar is needed for migration.
- The commands assume an in-place upgrade with the repo’s Compose MongoDB
  service, default `language` database, and default `data/voices/` host
  directory. Run each command in order and stop on errors. Keep the same Compose
  project and existing Mongo credentials and port across the upgrade. Check
  that the host-side importer points at the same database through its published
  port, not at Docker’s `mongodb` hostname. If you have custom DB or media
  paths, confirm the source and destination first and adapt all backup,
  verification, and restore paths before running the procedure.
- Stop the old app and all other writers. For attached processes use Ctrl-C
  in their terminals first. Tell users to stay off the app until verification
  is complete. Note the old release and keep its code and configuration
  available for rollback. Do not start the upgraded API until the backup and
  seed-file placement below are complete.

## Back up and verify

1. Stop any detached local/Compose app and start only MongoDB. Define a helper
   that uses the credentials available inside the Mongo container:

   ```sh
   make stop
   make infra/up
   mongo_tool() {
     docker compose exec -T mongodb sh -c '
       tool=$1; shift
       exec "$tool" --username "$MONGO_INITDB_ROOT_USERNAME" \
         --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin "$@"
     ' sh "$@"
   }
   ```

2. Create a private backup outside the checkout. Include the whole voice
   directory and both ignore-list paths if present. If your legacy voices
   are in a separate directory, back up that whole directory too.

   ```sh
   BACKUP=$(mktemp -d "$HOME/japanese-tutor-before.XXXXXXXX")
   printf 'Backup: %s\n' "$BACKUP"
   mongo_tool mongodump --db language --archive --gzip > "$BACKUP/mongo.archive.gz"
   tar -czf "$BACKUP/voices.tar.gz" -C data voices
   if [ -f .ignorelist.json ]; then cp -p .ignorelist.json "$BACKUP/root-ignorelist.json"; fi
   if [ -f server/.ignorelist.json ]; then cp -p server/.ignorelist.json "$BACKUP/server-ignorelist.json"; fi
   ```

   If no voice directory exists because this installation has never saved voices,
   skip archiving and restoring that directory. Do not treat a failed archive of
   an existing directory as a backup.

3. Verify Mongo’s archive is readable and covers the expected collections.
   Extract the voice archive into the backup directory and compare it with the
   source, including `voices.json` and its WAV and avatar files where present.
   Compare each ignore-list copy. Stop if any check fails; keep the verified
   backup somewhere safe before proceeding.

   ```sh
   test -s "$BACKUP/mongo.archive.gz"
   mongo_tool mongorestore --archive --gzip --dryRun --nsInclude='language.*' < "$BACKUP/mongo.archive.gz"
   mkdir "$BACKUP/check"
   tar -xzf "$BACKUP/voices.tar.gz" -C "$BACKUP/check"
   diff -qr data/voices "$BACKUP/check/voices"
   if [ -f .ignorelist.json ]; then cmp .ignorelist.json "$BACKUP/root-ignorelist.json"; fi
   if [ -f server/.ignorelist.json ]; then cmp server/.ignorelist.json "$BACKUP/server-ignorelist.json"; fi
   ```

## Cut over

1. Install the upgraded release without starting the API. In the upgraded
   checkout, copy the backed-up root ignore list to its new path if that path
   is unused. If both files already exist, compare them and resolve differences
   before startup; do not overwrite a newer file. Keep the root copy for
   rollback. With no existing seed, normal setup creates an empty seed file;
   `server/.ignorelist.example` is an optional starting point, not user data.

   ```sh
   if [ -f "$BACKUP/root-ignorelist.json" ] && [ ! -e server/.ignorelist.json ] && [ ! -L server/.ignorelist.json ]; then
     cp -p "$BACKUP/root-ignorelist.json" server/.ignorelist.json
   fi
   ```

2. Dry-run the voice import. If the manifest and its matching media are in a
   separate directory, use the `SOURCE_DIR` form instead; it changes only the
   source. For example, use the verified extraction from the backup:

   ```sh
   make voices/migrate DRY_RUN=1
   ```

   ```sh
   make voices/migrate DRY_RUN=1 SOURCE_DIR="$BACKUP/check/voices"
   ```

   Write only if `errors=0` and the number of profiles to create or skip
   matches the source. A missing manifest produces an all-zero summary;
   verify the path if you expected profiles. `uploaded` is a prediction on
   dry run. The importer reuses destination media keys and does not overwrite
   their files. A missing required file or name conflict with a different
   profile ID is an error; diagnose it before retrying. Use the same source
   that you checked:

   ```sh
   make voices/migrate
   ```

   ```sh
   make voices/migrate SOURCE_DIR="$BACKUP/check/voices"
   ```

3. Start the upgraded API once to load the known words. Use `make docker/run`
   for the full Docker stack or `make server/run` for a local API (leave it
   running and verify in a second terminal). Do not start both on the same
   port. If MongoDB already has a `word_list` document, the server does not
   merge the seed into it. Compare the existing list with the backup and
   reconcile any differences deliberately via Word Check; do not drop the
   document just to trigger seeding.

## Verify before reopening for writes

- Repeat the import dry run with the same source. Expect `created=0`,
  `uploaded=0`, and `errors=0`, with imported IDs counted under `skipped`.
  An existing ID is skipped before checking media, so this is not a media
  integrity check. Do the following checks separately.
- Check the database after startup, using the helper in the backup shell:

  ```sh
  mongo_tool mongosh --quiet --eval '
    const app = db.getSiblingDB("language");
    printjson(app.voice_profiles.find({}, {_id: 1, name: 1}).toArray());
    printjson(app.word_list.find({}, {_id: 0, words: 1}).toArray());
  '
  ```

  Check that the expected profile IDs and names are present. If this was the
  first seed, compare the stored words with the seed (duplicates collapse and
  order may differ). If a list already existed, verify it was preserved. An
  empty seed on an uninitialized database creates no `word_list` document.
- In the upgraded app, open representative TTS profiles and check moods,
  transcripts, both original and reference WAVs, and clone avatars against
  the backup. Use a launch configuration with TTS enabled for this check;
  `LLM_PROVIDER=none` hides those features. Confirm that words on the list are
  still excluded with Word Check enabled. Restart the app and check again
  before reopening for writes.

## Roll back

There is no automatic downgrade or transaction spanning MongoDB and local
files. A failed import can leave partial writes. Keep the app stopped while
investigating. To return to the old release, stop all app processes and
repeat the backup and verification steps to preserve the current state in a
**different** backup directory. Keep the pre-cutover backup path as `BACKUP`
and the new backup path as `AFTER` for the commands below.

1. With only MongoDB running, confirm the project, backup, and database name
   again. The next command deletes **all** current `language` data, including
   collections created during cutover, and then restores the pre-cutover
   snapshot. Do not run this against a shared database, or without both
   verified backups. `mongorestore --drop` alone would not remove a collection
   absent from the old dump.

   ```sh
   mongo_tool mongosh --quiet --eval 'db.getSiblingDB("language").dropDatabase()' &&
     mongo_tool mongorestore --archive --gzip --stopOnError --nsInclude='language.*' < "$BACKUP/mongo.archive.gz"
   ```

2. Move the post-cutover files aside and restore the old files together. The
   files being moved are already backed up in `AFTER`. If no old voice
   directory or seed file was present, skip extracting or copying that file.

   ```sh
   if [ -d data/voices ]; then mv data/voices "$AFTER/post-cutover-voices"; fi
   tar -xzf "$BACKUP/voices.tar.gz" -C data
   if [ -f .ignorelist.json ]; then mv .ignorelist.json "$AFTER/post-cutover-root-ignorelist.json"; fi
   if [ -f server/.ignorelist.json ]; then mv server/.ignorelist.json "$AFTER/post-cutover-server-ignorelist.json"; fi
   if [ -f "$BACKUP/root-ignorelist.json" ]; then cp -p "$BACKUP/root-ignorelist.json" .ignorelist.json; fi
   if [ -f "$BACKUP/server-ignorelist.json" ]; then cp -p "$BACKUP/server-ignorelist.json" server/.ignorelist.json; fi
   ```

3. Restore the old release and its configuration, keeping the same Compose
   project and restored data paths. Launch it the same way as before; verify
   old profiles and known words before reopening for writes. Reconcile
   post-cutover changes separately: the importer does not export them to
   `voices.json`, and the old app cannot recover them from the moved files alone.

## Retire legacy files and migration support

- **After verification and the rollback window:** retire active legacy
  files only once every checkout/deployment that shared them is upgraded,
  expected data and media survived a restart, and a restore rehearsal from
  the backup succeeded. Archive `voices.json` with the matching voice snapshot
  and archive the root `.ignorelist.json`; remove those active copies only
  after rollback to the old release is no longer needed. Keep snapshots per
  your backup retention policy.
- **Keep:** the MongoDB volume and recurring dumps, `data/voices/` including
  media and the learner avatar, `server/.ignorelist.json` as the canonical
  seed/export file, and `server/.ignorelist.example`. Do not delete profile
  subdirectories just because the manifest is retired. The root example was
  moved in the upgrade; do not restore it to the root except when rolling
  back the old release.
- **In a later cleanup release:** once every supported installation has
  finished migrating or has a documented upgrade path via this release,
  remove `voices/migrate` from `Makefile`, `server/app/cli/migrate_voice_profiles.py`,
  `voice_profile_migration_service.py` and `voice_profile_migration_result.py`
  from `server/app/service/speech/`, and the corresponding migration tests.
  Remove the root-path fallback in
  `server/app/module/dictionary_module.py` and its path constant in
  `server/app/module/paths_module.py`, the legacy copy in
  `scripts/setup_data.sh`, and the corresponding fallback/copy tests. Keep
  MongoDB, the local media store, and canonical ignore-list seeding. Retire
  the one-time instructions and their README/spec pointers; keep the ongoing
  backup and storage guidance.
